"""Feed reachability probe, run FROM GitHub Actions on dispatch only (owner request 2026-12-03, item A3).

Answers one question: which of the scan's external sources can an Actions runner reach, and which archive-host or
BSE files could stand in for the www.nseindia.com APIs that the 2026-12-03 run could not use.

Politeness: one request per URL, at least 1.1 s apart (<= 1 request a second on every host); the first HTTP 403 from
a host stops every later request to that host. Logged per URL: HTTP status and content-type, plus a STRUCTURAL note
that carries no market data (a row count, whether a header names a total-return column, the file-name prefixes
inside a zip). Nothing is written except the job summary: no commit, no artifact, no cache.

    python scripts/diag_feed_probe.py [--date YYYY-MM-DD]   (default: the previous weekday, UTC)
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

    def get(self, group, name, url, *, method="GET", headers=None, data=None, note=lambda r: "", record=True):
        host = urlparse(url).netloc
        row = {"group": group, "name": name, "host": host, "status": None, "content_type": "", "note": ""}
        if host in self.blocked:
            row["status"] = "skipped (host returned 403 earlier)"
        else:
            try:
                r = self.s.request(method, url, headers=headers or {}, data=data, timeout=30)
                row["status"] = r.status_code
                row["content_type"] = (r.headers.get("Content-Type") or "").split(";")[0]
                if r.status_code == 403:
                    self.blocked.add(host)
                elif r.status_code == 200:
                    try:
                        row["note"] = note(r)
                    except Exception as exc:  # noqa: BLE001 - a note is a nicety
                        row["note"] = f"unparsed ({type(exc).__name__})"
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
_SYM = re.compile(r"^[A-Z0-9&][A-Z0-9&.\-]{1,19}\b")
_MAX_XML = 5_000_000


def _when(text):
    if not text:
        return None
    for parse in (parsedate_to_datetime,
                  lambda t: datetime.strptime(t.strip(), "%d-%b-%Y %H:%M:%S"),
                  lambda t: datetime.fromisoformat(t.strip())):
        try:
            dt = parse(text)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
        except (TypeError, ValueError, IndexError):
            continue
    return None


def rss_structure(content: bytes, now: datetime) -> dict:
    """Structural summary of an RSS/XML feed. Raises ValueError when it is not parseable XML."""
    if len(content) > _MAX_XML:
        raise ValueError("feed larger than 5 MB")
    root = ET.fromstring(content)
    items = root.findall(".//item") or root.findall(".//{*}entry") or list(root)
    tags, linked, pdf, timed, symbolish, first_link, stamps = set(), 0, 0, 0, 0, None, []
    for it in items:
        kids = {c.tag.split("}")[-1].lower(): (c.text or c.attrib.get("href") or "").strip() for c in it}
        tags |= set(kids)
        link = kids.get("link", "")
        if link.startswith("http"):
            linked += 1
            first_link = first_link or link
            pdf += link.lower().endswith(".pdf")
        when = _when(kids.get("pubdate") or kids.get("updated") or kids.get("date"))
        if when:
            timed += 1
            stamps.append(when)
        title = kids.get("title", "")
        has_id = any(k in kids for k in ("symbol", "isin", "scripcode", "scrip_cd"))
        symbolish += bool(has_id or _SYM.match(title))
    n = len(items)
    newest = max(stamps) if stamps else None
    return {
        "items": n, "fields": sorted(tags), "with_link": linked, "pdf_links": pdf, "with_time": timed,
        "with_stock_id": symbolish,
        "newest_age_h": round((now - newest).total_seconds() / 3600, 1) if newest else None,
        "oldest": min(stamps).date().isoformat() if stamps else None,
        "span_h": round((newest - min(stamps)).total_seconds() / 3600, 1) if stamps else None,
        "first_link": first_link,
    }


def verdict(st: dict) -> str:
    """Single-day reading of the pre-stated pass marks (the two-day condition is judged across runs)."""
    fails = []
    n = st["items"]
    if n < 5:
        fails.append("items<5")
    for key, label in (("with_stock_id", "stock id"), ("with_time", "timestamp"), ("with_link", "link")):
        if n and st[key] < n:
            fails.append(f"{label} {st[key]}/{n}")
    if "title" not in st["fields"]:
        fails.append("no subject field")
    if st["newest_age_h"] is None or st["newest_age_h"] >= 6:
        fails.append(f"newest {st['newest_age_h']}h")
    return "PASS (day)" if not fails else "FAIL: " + "; ".join(fails)


def _rss_note_factory(now, carry):
    def note(r):
        st = rss_structure(r.content, now)
        carry["first_link"] = st.pop("first_link")
        return verdict(st) + " | " + json.dumps(st, separators=(",", ":"))
    return note


def run_announcements(p, now: datetime | None = None) -> None:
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
    for group, name, url in feeds:
        carry: dict = {}
        row = p.get(group, name, url, note=_rss_note_factory(now, carry))
        link = carry.get("first_link")
        if row["status"] == 200 and link:
            p.get(group, f"{name}: first item link (HEAD only)", link, method="HEAD")
    p.rows.append({"group": "Fly #269", "name": "throwaway-machine fetcher", "host": "-",
                   "status": "not testable", "content_type": "", "note": "no FLY_API_TOKEN (OWN-03); no request sent"})

def run(d: date, p: Prober | None = None) -> list[dict]:
    p = p or Prober()
    # Announcements FIRST (2026-12-17): the first 403 from a host stops that host, and on 2026-12-17 the archive
    # host answered 403 to the daily index file, so the RSS feeds after it were never tried.
    run_announcements(p)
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
