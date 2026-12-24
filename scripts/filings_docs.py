"""Filings reader 7b: open the filing document for held and called names and label it (swing desk step 7b).

REPORT-ONLY. It never changes a call, an exit, a stop, a size, the risk scan's level or the RED issue. It writes only
results/filings_docs.json and results/filings_docs_seen.json. Method and pass marks, frozen before the build:
diagnostics/research/2026-12_filings_docs_7b_METHOD.md.

Source: BSE's announcements feed (announcements.xml), which passed the step-1 marks on three days and inside the
10:00-13:00 UTC window on 2026-12-22 (#318). Names are matched by identifier only: NSE ticker -> ISIN (NSE bhavcopy)
-> BSE scrip code (BSE bhavcopy). Each matched filing PDF is downloaded into memory (capped), its text is pulled by
pypdf in an isolated child process, and 7a's own rules (filings_reader.label_keywords) label it. The feed's headline
is labelled by the same rules, so each document records headline label vs document label.

Stored per document: links and labels only (owner, 2026-12-24). No company text, no snippet, no headline: the repo is
public and the filings are the companies' copyright. No model call.

pypdf is installed only in the 7b workflow step, never in the engine's base install. Without it every document reads
AMBER "document_unread" (status unread_no_parser).

    python scripts/filings_docs.py [--date YYYY-MM-DD] [--no-write]
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import filings_reader as FR  # noqa: E402  the closed list and its rules, unchanged

OUT = ROOT / "results" / "filings_docs.json"
SEEN = ROOT / "results" / "filings_docs_seen.json"
SCHEMA = 1
KEEP_DAYS = 60
SEEN_DAYS = 30

FEED_URL = "https://www.bseindia.com/data/xml/announcements.xml"
NSE_UDIFF = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{ymd}_F_0000.csv.zip"
BSE_UDIFF = "https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{ymd}_F_0000.CSV"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"

# ---- caps, fixed in the METHOD file ---------------------------------------------------------------------------------
MAX_DOCS = 15
MAX_PDF_BYTES = 5 * 1024 * 1024
DOWNLOAD_TIMEOUT_S = 20
STEP_BUDGET_S = 180
MAX_PAGES = 10
EXTRACT_TIMEOUT_S = 30
MAX_FEED_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 500_000          # text handed to the rules, per document (10 pages is far less)
ID_BUDGET_S = 60                  # the identifier files may use at most this much of the step budget
ALLOWED_HOST = "bseindia.com"

ORDER = {None: 0, "OTHER": 1, "AMBER": 2, "RED": 3}      # a label the rules leave open (None) sits below OTHER


# ---- feed --------------------------------------------------------------------------------------------------------------
def parse_feed(content: bytes) -> list[dict]:
    """[{scripcode, title, description, link, time}] from the feed. Raises ValueError on an unsafe or unreadable feed."""
    if len(content) > MAX_FEED_BYTES:
        raise ValueError("feed larger than the cap")
    if content[:2] in (b"\xff\xfe", b"\xfe\xff") or content[:4] in (b"<\x00?\x00", b"\x00<\x00?"):
        raise ValueError("feed is not ASCII-compatible (UTF-16); not parsed")   # the DTD check below reads bytes
    content = content.removeprefix(b"\xef\xbb\xbf")
    if b"<!DOCTYPE" in content[:4096].upper() or b"<!ENTITY" in content.upper():
        raise ValueError("feed declares a DTD or entities; not parsed")
    root = ET.fromstring(content)
    out = []
    for it in root.findall(".//item"):
        kids = {c.tag.split("}")[-1].lower(): (c.text or "").strip() for c in it}
        out.append({"scripcode": kids.get("scripcode", ""), "title": kids.get("title", ""),
                    "description": kids.get("description", ""), "link": kids.get("link", ""),
                    "time": kids.get("pubdate", "")})
    return out


def allowed_link(url: str) -> bool:
    try:
        u = urlparse(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and (host == ALLOWED_HOST or host.endswith("." + ALLOWED_HOST))


def link_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


# ---- identifiers: NSE ticker -> ISIN -> BSE scrip code -----------------------------------------------------------------
def nse_isins(csv_bytes: bytes) -> dict[str, str]:
    """{ticker: ISIN} from the NSE UDiFF bhavcopy (equity series)."""
    import pandas as pd
    df = pd.read_csv(io.BytesIO(csv_bytes), dtype=str)
    df = df[df["SctySrs"].str.strip().isin(["EQ", "BE", "BZ", "SM", "ST"])]
    return {r.TckrSymb.strip(): r.ISIN.strip() for r in df.itertuples() if isinstance(r.ISIN, str)}


def bse_codes(csv_bytes: bytes) -> dict[str, str]:
    """{ISIN: BSE scrip code} from the BSE UDiFF bhavcopy."""
    import pandas as pd
    df = pd.read_csv(io.BytesIO(csv_bytes), dtype=str)
    return {r.ISIN.strip(): r.FinInstrmId.strip() for r in df.itertuples()
            if isinstance(r.ISIN, str) and isinstance(r.FinInstrmId, str)}


def build_id_map(names: set[str], isin: dict[str, str], codes: dict[str, str]) -> dict[str, dict]:
    """{ticker: {isin, scripcode}} for the names both files can place. Identifiers only, never a company name."""
    out = {}
    for t in sorted(names):
        i = isin.get(t)
        if i and codes.get(i):
            out[t] = {"isin": i, "scripcode": codes[i]}
    return out


def fetch_id_files(session, today: str, lookback: int = 6, *, deadline: float | None = None,
                   clock=time.monotonic) -> tuple[bytes | None, bytes | None, str]:
    """The newest NSE and BSE UDiFF bhavcopies on or before `today` (each tried back `lookback` days), giving up at
    `deadline` (a clock() value) so the identifier files cannot eat the step's budget."""
    d0 = date.fromisoformat(today)
    nse = bse = None
    note = []
    for k in range(lookback):
        if deadline is not None and clock() > deadline:
            note.append("identifier files: budget used, stored map kept")
            break
        ymd = (d0 - timedelta(days=k)).strftime("%Y%m%d")
        if nse is None:
            try:
                r = session.get(NSE_UDIFF.format(ymd=ymd), timeout=30)
                if r.status_code == 200 and r.content[:2] == b"PK":
                    z = zipfile.ZipFile(io.BytesIO(r.content))
                    nse = z.read(z.namelist()[0])
                    note.append(f"nse {ymd}")
            except Exception as exc:  # noqa: BLE001 - fail-open
                note.append(f"nse {ymd} {type(exc).__name__}")
        if bse is None:
            try:
                r = session.get(BSE_UDIFF.format(ymd=ymd), timeout=30,
                                headers={"Referer": "https://www.bseindia.com/"})
                body = r.content.removeprefix(b"\xef\xbb\xbf")
                if r.status_code == 200 and body[:12].lstrip().startswith(b"TradDt"):
                    bse = body
                    note.append(f"bse {ymd}")
            except Exception as exc:  # noqa: BLE001
                note.append(f"bse {ymd} {type(exc).__name__}")
        if nse is not None and bse is not None:
            break
    return nse, bse, "; ".join(note)


# ---- document download and text ----------------------------------------------------------------------------------------
MAX_REDIRECTS = 3


def fetch_pdf(session, url: str) -> tuple[str, bytes | None]:
    """(status, bytes). Redirects are followed by hand and every hop must pass allowed_link (https on bseindia.com),
    so a link can never lead the job off the exchange's host. Streamed; stops at MAX_PDF_BYTES. Accepted only if the
    reply starts with %PDF."""
    t0 = time.monotonic()
    try:
        for _hop in range(MAX_REDIRECTS + 1):
            if not allowed_link(url):
                return "unread_offhost_redirect", None
            r = session.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT_S, allow_redirects=False,
                            headers={"Referer": "https://www.bseindia.com/"})
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                from urllib.parse import urljoin
                url = urljoin(url, r.headers["Location"])
                r.close()
                continue
            break
        else:
            return "unread_too_many_redirects", None
        with r:
            if r.status_code != 200:
                return f"unread_http_{r.status_code}", None
            buf = bytearray()
            for chunk in r.iter_content(64 * 1024):
                buf += chunk
                if len(buf) > MAX_PDF_BYTES:
                    return "unread_too_large", None
                if time.monotonic() - t0 > DOWNLOAD_TIMEOUT_S:
                    return "unread_timeout", None
    except Exception as exc:  # noqa: BLE001 - fail-open
        return f"unread_{type(exc).__name__}", None
    if not bytes(buf[:5]) == b"%PDF-":
        return "unread_not_pdf", None
    return "fetched", bytes(buf)


_CHILD = r"""
import io, json, sys
try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (1 << 30, 1 << 30))
except Exception:
    pass
try:
    from pypdf import PdfReader
except Exception:
    print(json.dumps({"error": "no_parser"})); sys.exit(0)
data = sys.stdin.buffer.read()
try:
    rd = PdfReader(io.BytesIO(data))
    pages = len(rd.pages)
    parts = []
    for p in rd.pages[:int(sys.argv[1])]:
        try:
            parts.append(p.extract_text() or "")
        except Exception:
            parts.append("")
    print(json.dumps({"pages": pages, "text": "\n".join(parts)[:int(sys.argv[2])]}))
except Exception as exc:
    print(json.dumps({"error": "parse_" + type(exc).__name__}))
"""


def extract_text(pdf: bytes) -> dict:
    """{pages, text} or {error}. Runs pypdf in an isolated child (python -I) with a time and memory limit, so an
    untrusted file cannot hang or crash the reader. The text is returned in memory and never stored."""
    try:
        p = subprocess.run([sys.executable, "-I", "-c", _CHILD, str(MAX_PAGES), str(MAX_TEXT_CHARS)], input=pdf, capture_output=True,
                           timeout=EXTRACT_TIMEOUT_S)
        return json.loads(p.stdout.decode("utf-8", "replace") or "{}") or {"error": "parse_empty"}
    except subprocess.TimeoutExpired:
        return {"error": "parse_timeout"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"parse_{type(exc).__name__}"}


def label_document(text: str) -> tuple[str | None, str | None]:
    """7a's rules on the document text. Line breaks inside a PDF are layout, not sentences: whitespace is collapsed so a
    phrase split across lines still matches. A text with no letters reads AMBER document_unread."""
    flat = re.sub(r"\s+", " ", text or "").strip()
    if not re.search(r"[A-Za-z]{3}", flat):
        return "AMBER", "document_unread"
    return FR.label_keywords("", flat)


def compare(head: str | None, doc: str | None, doc_kind: str | None) -> str:
    if doc_kind == "document_unread":
        return "unread"
    a, b = ORDER[head], ORDER[doc]
    return "raised" if b > a else "lowered" if b < a else "unchanged"


# ---- one run (pure apart from the injected fetch / extract) -------------------------------------------------------------
def run(today: str, items: list[dict] | None, id_map: dict[str, dict], names: set[str], seen: dict, *,
        fetch=None, extract=extract_text, clock=time.monotonic, t0: float | None = None) -> tuple[dict, dict]:
    """t0 is when the whole step started (main passes it), so the 3-minute budget covers the identifier files and
    the feed too, not only the downloads."""
    t0 = clock() if t0 is None else t0
    entry = {"date": today, "source": "bse_announcements_xml", "docs": [], "data_missing": [],
             "counts": {"feed_items": None, "matched": 0, "read": 0, "unread": 0, "skipped_seen": 0,
                        "skipped_link": 0, "left_at_cap": 0, "RED": 0, "AMBER": 0, "OTHER": 0, "OPEN": 0},
             "cross": {"raised": 0, "lowered": 0, "unchanged": 0, "unread": 0},
             "caps_hit": {"docs": False, "budget": False},
             # link ids (sha1 of the link, no text) of documents not read this run, so P1 counts each one exactly once
             "not_read_ids": {"left_at_cap": [], "skipped_link": []}}
    for t in sorted(names - set(id_map)):
        entry["data_missing"].append(f"{t}: no BSE id")
    entry["names"] = {"watched": len(names), "with_bse_id": len(names & set(id_map))}   # reported beside P1
    if items is None:
        entry["data_missing"].append("announcements feed unreachable: nothing read")
        return entry, seen
    entry["counts"]["feed_items"] = len(items)
    by_code = {v["scripcode"]: t for t, v in id_map.items() if t in names}
    matched = [(by_code[it["scripcode"]], it) for it in items if it.get("scripcode") in by_code]
    entry["counts"]["matched"] = len(matched)
    stop = None                                   # set when a cap stops the run; the rest are left for the next run
    for ticker, it in matched:
        if stop is None and len(entry["docs"]) >= MAX_DOCS:
            entry["caps_hit"]["docs"], stop = True, "docs"
        if stop is None and clock() - t0 > STEP_BUDGET_S:
            entry["caps_hit"]["budget"], stop = True, "budget"
        lid = link_id(it["link"])
        if not allowed_link(it["link"]):
            entry["counts"]["skipped_link"] += 1
            entry["not_read_ids"]["skipped_link"].append(lid)
            continue
        if lid in seen:
            entry["counts"]["skipped_seen"] += 1
            continue
        if stop is not None:
            entry["counts"]["left_at_cap"] += 1   # not yet seen: tried again next run (P1 counts a document once)
            entry["not_read_ids"]["left_at_cap"].append(lid)
            continue
        head, head_kind = FR.label_keywords(it["title"], it["description"])
        doc = {"ticker": ticker, "scripcode": it["scripcode"], "link": it["link"], "time": it["time"],
               "headline_label": head, "headline_kind": head_kind, "sha256": None, "pages": None, "chars": None}
        status, pdf = fetch(it["link"])
        if pdf is not None:
            doc["sha256"] = hashlib.sha256(pdf).hexdigest()
            got = extract(pdf)
            if "error" in got:
                status, text = ("unread_no_parser" if got["error"] == "no_parser" else f"unread_{got['error']}"), ""
            else:
                status, text = "read", got.get("text") or ""
                doc["pages"], doc["chars"] = got.get("pages"), len(text)
        else:
            text = ""
        if status == "read":
            lab, kind = label_document(text)
            if kind == "document_unread":
                status = "unread_no_text"
        else:
            lab, kind = "AMBER", "document_unread"
        del text                                  # never stored, never logged
        doc.update({"doc_label": lab, "doc_kind": kind, "status": status})
        entry["docs"].append(doc)
        seen[lid] = today
        entry["counts"]["read" if status == "read" else "unread"] += 1
        entry["counts"][lab or "OPEN"] += 1
        entry["cross"][compare(head, lab, kind)] += 1
    entry["docs"].sort(key=lambda d: (-ORDER[d["doc_label"]], d["ticker"], d["time"]))
    entry["elapsed_s"] = round(clock() - t0, 1)
    lo = str(date.fromisoformat(today) - timedelta(days=SEEN_DAYS))
    seen = {k: v for k, v in seen.items() if v >= lo}
    return entry, seen


# ---- persistence ---------------------------------------------------------------------------------------------------------
def write(entry: dict, seen: dict, id_map: dict, id_note: str, out: Path = OUT, seen_path: Path = SEEN) -> None:
    try:
        doc = json.loads(out.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        doc = {}
    days = doc.get("days") or {}
    prev = days.get(entry["date"])
    if prev:      # a second run the same day adds documents, never drops them
        have = {d["link"] for d in entry["docs"]}
        entry["docs"] = [d for d in prev.get("docs", []) if d["link"] not in have] + entry["docs"]
        entry["docs"].sort(key=lambda d: (-ORDER[d["doc_label"]], d["ticker"], d["time"]))
        c = entry["counts"]
        for k in ("read", "unread", "RED", "AMBER", "OTHER", "OPEN"):
            c[k] = 0
        entry["cross"] = {k: 0 for k in entry["cross"]}
        for d in entry["docs"]:              # counts describe the day's documents, so they are rebuilt from them
            c["read" if d["status"] == "read" else "unread"] += 1
            c[d["doc_label"] or "OPEN"] += 1
            entry["cross"][compare(d["headline_label"], d["doc_label"], d["doc_kind"])] += 1
    days[entry["date"]] = entry
    keep = sorted(days)[-KEEP_DAYS:]
    doc.update({"_doc": "Filings reader 7b, report-only (scripts/filings_docs.py; method "
                        "diagnostics/research/2026-12_filings_docs_7b_METHOD.md). Labels the filing documents of held "
                        "and called names with 7a's closed list. Links and labels only: no company text. Never drives a "
                        "trade, the risk scan's level or the RED issue.",
                "schema_version": SCHEMA,
                "id_map": {"built": entry["date"], "note": id_note, "map": id_map},
                "days": {d: days[d] for d in keep}})
    out.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    seen_path.write_text(json.dumps({"_doc": "filing links already read (sha1 of the link), pruned after 30 days",
                                     "seen": seen}, indent=0) + "\n", encoding="utf-8")


def stored_id_map(path: Path = OUT) -> dict:
    try:
        return (json.loads(path.read_text(encoding="utf-8")).get("id_map") or {}).get("map") or {}
    except Exception:  # noqa: BLE001
        return {}


def main(argv=None) -> int:
    import requests
    t0 = time.monotonic()                     # the step budget starts here, before any download
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args(argv)
    today = a.date or str(datetime.now(timezone(timedelta(hours=5, minutes=30))).date())
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Accept": "*/*"})
    names = FR.watched_names()

    nse, bse, id_note = fetch_id_files(s, today, deadline=t0 + ID_BUDGET_S)
    id_map = dict(stored_id_map())
    if nse is not None and bse is not None:
        try:
            id_map.update(build_id_map(names, nse_isins(nse), bse_codes(bse)))
        except Exception as exc:  # noqa: BLE001 - keep the stored map
            id_note += f"; map build failed ({type(exc).__name__})"
    else:
        id_note += "; bhavcopy not reachable: stored map used"
    id_map = {t: v for t, v in id_map.items() if t in names}

    try:
        r = s.get(FEED_URL, timeout=30, headers={"Referer": "https://www.bseindia.com/"})
        items = parse_feed(r.content) if r.status_code == 200 else None
        feed_note = f"HTTP {r.status_code}"
    except Exception as exc:  # noqa: BLE001 - fail-open
        items, feed_note = None, type(exc).__name__
    try:
        seen = json.loads(SEEN.read_text(encoding="utf-8")).get("seen") or {}
    except Exception:  # noqa: BLE001
        seen = {}
    entry, seen = run(today, items, id_map, names, seen, fetch=lambda u: fetch_pdf(s, u), t0=t0)
    entry["feed_note"], entry["id_note"] = feed_note, id_note
    entry["step_elapsed_s"] = round(time.monotonic() - t0, 1)      # the whole step, identifier files and feed included
    print(json.dumps({"date": today, "counts": entry["counts"], "cross": entry["cross"], "caps_hit": entry["caps_hit"],
                      "data_missing": entry["data_missing"], "feed": feed_note, "ids": id_note,
                      "red": [(d["ticker"], d["doc_kind"]) for d in entry["docs"] if d["doc_label"] == "RED"]},
                     indent=1))
    if not a.no_write:
        write(entry, seen, id_map, id_note)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - fail-open: a report-only step never fails its job
        print(f"::warning::filings reader 7b failed open ({type(exc).__name__})", flush=True)
        sys.exit(0)
