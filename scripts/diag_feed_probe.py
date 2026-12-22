"""Feed reachability probe, run FROM GitHub Actions on dispatch only (owner request 2026-12-03, item A3).

Answers one question: which of the scan's external sources can an Actions runner reach, and which archive-host or
BSE files could stand in for the www.nseindia.com APIs that the 2026-12-03 run could not use.

Politeness: one request per URL, at least 1.1 s apart (<= 1 request a second on every host); the first HTTP 403 from
a host stops every later request to that host. Logged per URL: HTTP status and content-type, plus a STRUCTURAL note
that carries no market data (a row count, whether a header names a total-return column, the file-name prefixes
inside a zip). Nothing is written except the job summary: no commit, no artifact, no cache.

    python scripts/diag_feed_probe.py [--date YYYY-MM-DD]   (default: the previous weekday, UTC)

Day-2 run for the announcements marks (swing desk step 1): 2026-12-18, inside 10:00-13:00 UTC.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import time
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import requests

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
GAP = 1.1


class Prober:
    def __init__(self, session=None, sleep=time.sleep):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "*/*"})
        self.blocked: set[str] = set()
        self.rows: list[dict] = []
        self._sleep = sleep

    def get(self, group, name, url, *, method="GET", headers=None, data=None, note=lambda r: "", record=True,
            stream=False):
        host = urlparse(url).netloc
        row = {"group": group, "name": name, "host": host, "status": None, "content_type": "", "note": ""}
        if host in self.blocked:
            row["status"] = "skipped (host returned 403 earlier)"
        else:
            try:
                kw = {"stream": True} if stream else {}       # stream: the note reads a few bytes, never the body
                r = self.s.request(method, url, headers=headers or {}, data=data, timeout=30, **kw)
                row["status"] = r.status_code
                row["content_type"] = (r.headers.get("Content-Type") or "").split(";")[0]
                if r.status_code == 403:
                    self.blocked.add(host)
                elif r.status_code == 200:
                    try:
                        row["note"] = note(r)
                    except Exception as exc:  # noqa: BLE001 - a note is a nicety
                        row["note"] = f"unparsed ({type(exc).__name__})"
                if stream and hasattr(r, "close"):
                    r.close()
            except Exception as exc:  # noqa: BLE001 - unreachable is the answer, not a crash
                row["status"] = type(exc).__name__
            self._sleep(GAP)
        if record:
            self.rows.append(row)
        return row


def _csv_note(r):
    head = r.content.split(b"\n", 1)[0].decode("utf-8", "replace").lower()
    return f"rows={max(r.content.count(b'\n') - 1, 0)} total_return_column={'total return' in head or 'tri' in head.split(',')}"


def _zip_note(r):
    if r.content[:2] != b"PK":
        return "not a zip"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    return "members=" + ",".join(sorted({n.split("/")[-1][:2].lower() for n in names}))


def _json_note(r):
    j = r.json()
    if isinstance(j, dict) and "d" in j:                      # niftyindices wraps its JSON in a string
        j = json.loads(j["d"])
    if isinstance(j, dict):
        j = j.get("data", j.get("Table", j))
    return f"json rows={len(j)}" if isinstance(j, list) else f"json {type(j).__name__}"



# ---- announcements (swing-desk build step 1, 2026-12-17) -----------------------------------------------------------
# Pass marks fixed BEFORE the first run (lead-quant plan, PR description): a source passes only if, on two separate
# dispatch days, it answers HTTP 200 from Actions; each item carries a stock identifier, a timestamp, a subject and a
# link to the filing; it holds >= 5 items; the newest item is < 6 h old when probed after the close; and an item's link
# resolves (one HEAD request, no download). The note below is STRUCTURE ONLY: counts, field names, ages, no company
# names or announcement text.
# Checker tightened after the day-1 review (2026-12-17, lead-quant defects 1-5; the marks themselves are unchanged):
# a stock id counts only when an id field holds a value (a symbol-like title is reported, never counted); every item
# needs a non-empty subject; the newest age must lie in [0, 6) h, so a future stamp (time-zone error) fails.
# "span_h" (newest minus oldest stamp) and "title_symbolish" were ADDED AFTER FIRST LOOK; they are context, not marks.
_SYM = re.compile(r"^[A-Z0-9&][A-Z0-9&.\-]{1,19}\b")
_MAX_XML = 5_000_000
_ID_FIELDS = ("symbol", "isin", "scripcode", "scrip_cd", "sm_isin")
_TIME_FIELDS = ("pubdate", "updated", "date", "an_dt", "sort_date", "dt")
_DATE_FORMATS = ("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S")
_IST = timezone(timedelta(hours=5, minutes=30))


def _when(text):
    if not text:
        return None
    t = str(text).strip()
    parsers = [parsedate_to_datetime, datetime.fromisoformat]
    parsers += [(lambda x, f=f: datetime.strptime(x, f)) for f in _DATE_FORMATS]
    for parse in parsers:
        try:
            dt = parse(t)
            return dt if dt.tzinfo else dt.replace(tzinfo=_IST)
        except (TypeError, ValueError, IndexError):
            continue
    return None


def items_structure(items: list[dict], now: datetime) -> dict:
    """Structural summary of announcement items given as {lower-case field: text}. Counts only, no content."""
    tags, linked, pdf, timed, has_time_field, ids, titled, symbolish, first_link, stamps = set(), 0, 0, 0, 0, 0, 0, 0, None, []
    sample_links: list[str] = []
    for kids in items:
        kids = {k: ("" if v is None else str(v).strip()) for k, v in kids.items()}
        tags |= set(kids)
        link = kids.get("link") or kids.get("attchmntfile") or ""
        if link.startswith("http"):
            linked += 1
            first_link = first_link or link
            if len(sample_links) < GET_SAMPLE:
                sample_links.append(link)
            pdf += link.lower().endswith(".pdf")
        raw = next((kids[k] for k in _TIME_FIELDS if kids.get(k)), "")
        has_time_field += bool(raw)
        when = _when(raw)
        if when:
            timed += 1
            stamps.append(when)
        title = kids.get("title") or kids.get("desc") or kids.get("subject") or ""
        titled += bool(title)
        ids += any(kids.get(k) for k in _ID_FIELDS)
        symbolish += bool(_SYM.match(title))
    newest = max(stamps) if stamps else None
    return {
        "items": len(items), "fields": sorted(tags), "with_link": linked, "pdf_links": pdf,
        "with_time": timed, "with_time_field": has_time_field, "with_stock_id": ids, "with_subject": titled,
        "title_symbolish": symbolish,
        "newest_age_h": round((now - newest).total_seconds() / 3600, 1) if newest else None,
        "oldest": min(stamps).date().isoformat() if stamps else None,
        "span_h": round((newest - min(stamps)).total_seconds() / 3600, 1) if stamps else None,
        "first_link": first_link, "sample_links": sample_links,
    }


def rss_structure(content: bytes, now: datetime) -> dict:
    """Structural summary of an RSS/XML feed. Raises ValueError when it is not parseable XML."""
    if len(content) > _MAX_XML:
        raise ValueError("feed larger than 5 MB")
    if b"<!DOCTYPE" in content[:4096].upper() or b"<!ENTITY" in content.upper():
        raise ValueError("feed declares a DTD or entities; not parsed")     # stdlib-only hardening (no defusedxml)
    root = ET.fromstring(content)
    items = root.findall(".//item") or root.findall(".//{*}entry") or list(root)
    rows = [{c.tag.split("}")[-1].lower(): (c.text or c.attrib.get("href") or "") for c in it} for it in items]
    return items_structure(rows, now)


def json_structure(payload, now: datetime) -> dict:
    """Structural summary of a JSON announcements list (NSE corporate-announcements). Raises on another shape."""
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("Table"))
    if not isinstance(payload, list):
        raise ValueError("not a list")
    return items_structure([{str(k).lower(): v for k, v in x.items()} for x in payload if isinstance(x, dict)], now)


def verdict(st: dict) -> str:
    """Single-day reading of the pre-stated pass marks (the two-day condition is judged across runs)."""
    fails = []
    n = st["items"]
    if n < 5:
        fails.append("items<5")
    for key, label in (("with_stock_id", "stock id"), ("with_time", "timestamp"), ("with_subject", "subject"),
                       ("with_link", "link")):
        if n and st[key] < n:
            fails.append(f"{label} {st[key]}/{n}")
    if n and st["with_time"] < st.get("with_time_field", 0):
        fails.append("some timestamps not parsed by the probe")
    age = st["newest_age_h"]
    if age is None or not 0 <= age < 6:
        fails.append(f"newest {age}h")
    return "PASS (day)" if not fails else "FAIL: " + "; ".join(fails)


def _note_factory(now, carry, structure):
    def note(r):
        st = structure(r)
        carry["first_link"] = st.pop("first_link")
        carry["sample_links"] = st.pop("sample_links", [])
        return verdict(st) + " | " + json.dumps(st, separators=(",", ":"))
    return note


def _rss_note_factory(now, carry):
    return _note_factory(now, carry, lambda r: rss_structure(r.content, now))


# ADDED AFTER FIRST LOOK (owner, 2026-12-21; measurement only): on day 2 BSE's first announcement link answered HTTP
# 406 to the HEAD check, which shows a refused request form, not a dead link. The BSE announcements feed's first
# (In-window run, 10:00-13:00 UTC, triggered 2026-12-22 for the owner's day-3 check.)
# GET_SAMPLE links are therefore also fetched with a normal GET, streamed: only the first 5 bytes are read, to see
# whether the reply is a PDF ("%PDF"), and the connection is closed. Nothing is saved; no company text is shown.
GET_SAMPLE = 3
GET_CHECK_FEEDS = ("announcements xml (candidate)",)


def _pdf_magic_note(r):
    head = r.raw.read(5) if getattr(r, "raw", None) is not None else r.content[:5]
    return "pdf_magic=yes" if bytes(head).startswith(b"%PDF") else "pdf_magic=no"


def _get_links(p, name, links):
    for i, link in enumerate(links[:GET_SAMPLE], 1):
        p.get("announcement links (GET, added after first look)", f"{name}: item {i} link (GET, first 5 bytes)", link,
              stream=True, note=_pdf_magic_note)


def _check_links(p, todo):
    for name, link in todo:
        p.get("announcement links", f"{name}: first item link (HEAD only)", link, method="HEAD")


def run_announcements(p, now: datetime | None = None) -> list[tuple[str, str]]:
    """Probe the feeds. HEAD-checks links on other hosts at once; returns the www.nseindia.com links, which must
    wait for that host's cookie warm-up (a cold 403 there would stop the whole host for the run)."""
    now = now or datetime.now(timezone.utc)
    ARC = "https://nsearchives.nseindia.com/content/RSS"
    feeds = [
        ("NSE RSS", "online announcements", f"{ARC}/Online_announcements.xml"),
        ("NSE RSS", "board meetings", f"{ARC}/Board_Meetings.xml"),
        ("NSE RSS", "corporate actions", f"{ARC}/Corporate_action.xml"),
        ("NSE RSS", "financial results", f"{ARC}/Financial_Results.xml"),
        ("NSE RSS", "insider trading / SAST", f"{ARC}/Insider_Trading.xml"),
        ("BSE www", "notices xml", "https://www.bseindia.com/data/xml/notices.xml"),
        ("BSE www", "announcements xml (candidate)", "https://www.bseindia.com/data/xml/announcements.xml"),
    ]
    now_links, later, get_todo = [], [], []
    for group, name, url in feeds:
        carry: dict = {}
        row = p.get(group, name, url, note=_rss_note_factory(now, carry))
        link = carry.get("first_link")
        if row["status"] == 200 and link:
            (later if urlparse(link).netloc == "www.nseindia.com" else now_links).append((name, link))
        if row["status"] == 200 and name in GET_CHECK_FEEDS:
            get_todo.append((name, carry.get("sample_links") or []))
    _check_links(p, now_links)
    for name, links in get_todo:
        _get_links(p, name, links)
    p.rows.append({"group": "Fly #269", "name": "throwaway-machine fetcher", "host": "-",
                   "status": "not testable", "content_type": "", "note": "no FLY_API_TOKEN (OWN-03); no request sent"})
    return later


def run_nse_announcements_api(p, d: date, hdr: dict, now: datetime | None = None) -> list[tuple[str, str]]:
    """NSE's own corporate-announcements API, ADDED AFTER FIRST LOOK (day-1 review, 2026-12-17): never probed on day 1,
    and the most likely full-day source. Same pass marks; called after the www cookie warm-up."""
    now = now or datetime.now(timezone.utc)
    W = "https://www.nseindia.com"
    a, b = d.strftime("%d-%m-%Y"), now.astimezone(_IST).strftime("%d-%m-%Y")   # files' day to today, IST
    carry: dict = {}
    row = p.get("www announcements API (added after first look)", "corporate-announcements",
                f"{W}/api/corporate-announcements?index=equities&from_date={a}&to_date={b}", headers=hdr,
                note=_note_factory(now, carry, lambda r: json_structure(r.json(), now)))
    link = carry.get("first_link")
    return [("corporate-announcements", link)] if row["status"] == 200 and link else []


def run(d: date, p: Prober | None = None) -> list[dict]:
    p = p or Prober()
    # Announcements FIRST (2026-12-17): the first 403 from a host stops that host, and on 2026-12-17 the archive
    # host answered 403 to the daily index file, so the RSS feeds after it were never tried.
    nse_links = run_announcements(p)
    ddmmyyyy, ddmmyy = d.strftime("%d%m%Y"), d.strftime("%d%m%y")
    a, b = (d - timedelta(days=14)).strftime("%d-%m-%Y"), (d + timedelta(days=30)).strftime("%d-%m-%Y")
    ARC = "https://nsearchives.nseindia.com"
    # ---- (i) NSE archive host: the host Actions already reaches for the bhavcopy
    p.get("archives index/TRI", "daily index close file", f"{ARC}/content/indices/ind_close_all_{ddmmyyyy}.csv", note=_csv_note)
    p.get("archives CA", "PR zip (bc = corporate actions)", f"{ARC}/archives/equities/bhavcopy/pr/PR{ddmmyy}.zip", note=_zip_note)
    p.get("archives board meetings", "board meetings file (candidate)", f"{ARC}/content/equities/bm{ddmmyyyy}.csv", note=_csv_note)
    p.get("archives board meetings", "financial results file (candidate)", f"{ARC}/content/equities/fin_results_{ddmmyyyy}.csv", note=_csv_note)
    # ---- the www.nseindia.com APIs the scan uses today, WITH the cookie warm-up (12-03 failure diagnosis)
    W = "https://www.nseindia.com"
    p.get("www (warm-up)", "corporate filings page", f"{W}/companies-listing/corporate-filings-actions", record=True)
    hdr = {"Referer": f"{W}/companies-listing/corporate-filings-actions", "Accept": "application/json, text/plain, */*"}
    p.get("www CA API", "corporates-corporateActions", f"{W}/api/corporates-corporateActions?index=equities&from_date={a}&to_date={b}", headers=hdr, note=_json_note)
    p.get("www board meetings API", "corporate-board-meetings", f"{W}/api/corporate-board-meetings?index=equities&from_date={a}&to_date={b}", headers=hdr, note=_json_note)
    p.get("www board meetings API", "event-calendar", f"{W}/api/event-calendar", headers=hdr, note=_json_note)
    nse_links += run_nse_announcements_api(p, d, hdr)
    _check_links(p, nse_links)                                    # www links only after the warm-up
    # ---- niftyindices TRI with the existing session flow (pipelines/build/fetch_benchmark_tri.py)
    N = "https://www.niftyindices.com"
    p.get("niftyindices", "historical-data page (cookie)", f"{N}/reports/historical-data")
    name = "NIFTY MIDCAP150 MOMENTUM 50"
    s0, s1 = (d - timedelta(days=10)).strftime("%d-%b-%Y"), d.strftime("%d-%b-%Y")
    p.get("niftyindices", "getTotalReturnIndexString", f"{N}/Backpage.aspx/getTotalReturnIndexString", method="POST",
          headers={"Referer": f"{N}/reports/historical-data", "X-Requested-With": "XMLHttpRequest",
                   "Content-Type": "application/json; charset=UTF-8"},
          data=json.dumps({"cinfo": f"{{'name':'{name}','startDate':'{s0}','endDate':'{s1}','indexName':'{name}'}}"}),
          note=_json_note)
    # the endpoint pipelines/lifecycle/update_records.update_tri uses (it topped up the Momentum 50 TRI from Actions on
    # 2026-11-28); it returns the JSON list directly, not wrapped in "d"
    for nm in ("NIFTY MIDCAP150 MOMENTUM 50", "NIFTY MIDCAP 150"):
        p.get("niftyindices", f"BackPage/getTotalReturnIndexString ({nm})", f"{N}/BackPage/getTotalReturnIndexString",
              method="POST", headers={"Referer": f"{N}/reports/historical-data", "X-Requested-With": "XMLHttpRequest",
                                      "Origin": N, "Content-Type": "application/json; charset=utf-8",
                                      "Accept": "application/json, text/javascript, */*; q=0.01"},
              data=json.dumps({"cinfo": f"{{'name':'{nm}','startDate':'{s0}','endDate':'{s1}','indexName':'{nm}'}}"}),
              note=_json_note)
    # ---- (ii) BSE public equivalents (corporate actions; board meetings / results). Not for Nifty TRI.
    B = "https://api.bseindia.com/BseIndiaAPI/api"
    bh = {"Referer": "https://www.bseindia.com/", "Origin": "https://www.bseindia.com", "Accept": "application/json, text/plain, */*"}
    f0, f1 = (d - timedelta(days=14)).strftime("%Y%m%d"), (d + timedelta(days=30)).strftime("%Y%m%d")
    p.get("BSE CA", "DefaultData (corporate actions)", f"{B}/DefaultData/w?Fdate={f0}&Purposecode=&TDate={f1}&ddlcategorys=E&ddlindustrys=&scripcode=&segment=0&strSearch=S", headers=bh, note=_json_note)
    p.get("BSE results", "Corpforthresults (forthcoming results)", f"{B}/Corpforthresults/w", headers=bh, note=_json_note)
    p.get("BSE results", "BoardMeeting", f"{B}/BoardMeeting/w?scripcode=&fromdt={f0}&todt={f1}", headers=bh, note=_json_note)
    return p.rows


def summary_md(d: date, rows: list[dict]) -> str:
    out = [f"## Feed probe from Actions, files dated {d}", "",
           "| group | source | host | HTTP | content-type | structure (no data) |", "|---|---|---|---|---|---|"]
    out += [f"| {r['group']} | {r['name']} | {r['host']} | {r['status']} | {r['content_type']} | {r['note']} |" for r in rows]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    a = ap.parse_args(argv)
    d = date.fromisoformat(a.date) if a.date else date.today() - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    md = summary_md(d, run(d))
    print(md, flush=True)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
