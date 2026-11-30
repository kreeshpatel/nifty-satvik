"""DATA ENGINEERING (roadmap System 1, P1 "PIT membership rebuild"): rebuild point-in-time NIFTY 500 membership
2017-01 .. present from NSE Indices press releases, anchored on the official constituent list of 2025-07-20.

Nothing in the engine, any study, any config or any test reads the output of this script. It is a candidate data
file for an owner decision, not a switch.

STAGES (each re-runnable; the network is touched only by `fetch`):
  fetch  - parse the cached listing .cache/index_press_releases/press-release.html, select every equity release dated
           2016-12-01 .. today whose title contains "change in indices" / "changes in indices" / "replacement"
           (case-insensitive; fixed-income / G-Sec / SDL / bond titles excluded), download missing PDFs politely
           (<= 2 req/s, browser User-Agent) into .cache/index_press_releases/ (gitignored, untrusted, text only), and
           write the manifest diagnostics/research/explore/2026-11-30_index_change_releases.csv.
  parse  - extract each release's NIFTY 500 section: exclusion list, inclusion list and effective date. Writes
           diagnostics/research/explore/2026-11-30_membership_rebuild_events.csv (one row per symbol event).
  build  - roll membership backward and forward from the 2025-07-20 official list and write
           data/nifty500_membership_rebuilt.parquet.

    python pipelines/build/build_nifty500_membership_rebuilt.py fetch parse build
"""
from __future__ import annotations

import datetime as dt
import html as htmlmod
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".cache" / "index_press_releases"
LISTING = CACHE / "press-release.html"
EXPLORE = ROOT / "diagnostics" / "research" / "explore"
MANIFEST = EXPLORE / "2026-11-30_index_change_releases.csv"
EVENTS = EXPLORE / "2026-11-30_membership_rebuild_events.csv"
PARSE_LOG = EXPLORE / "2026-11-30_membership_rebuild_parse.json"
ANCHOR = ROOT / "data" / "nifty500_official_20250720.csv"
ANCHOR_DATE = pd.Timestamp("2025-07-20")
OUT = ROOT / "data" / "nifty500_membership_rebuilt.parquet"
ALIASES = Path(__file__).with_name("nifty500_symbol_aliases.csv")  # renames missing from NSE's symbolchange.csv
ALIAS_MAP = ROOT / "data" / "delisted_alias_map.json"  # identity-checked pure renames (committed carried file)
MANUAL = Path(__file__).with_name("nifty500_manual_events.csv")  # narrative events the table parser cannot see
SYMCHG = [ROOT / ".cache" / "symchg" / "symbolchange.csv", Path(r"C:/ns-ca/.cache/symchg/symbolchange.csv")]
BASE = "https://www.niftyindices.com"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"}
START = dt.date(2016, 12, 1)
OPEN_END = pd.Timestamp("2030-12-31")  # same open-ended sentinel as data/nifty500_membership.csv

TITLE_SEL = re.compile(r"change[s]? in indices|replacement"
                       # added after first look (2026-11-30): stand-alone exclusions such as Yes Bank (2020-03-19)
                       # carry neither word in their title
                       r"|^exclusion of .*nifty indices"
                       # added after first look (2026-11-30): the March 2020 review was deferred to June 2020
                       r"|deferment of index rebalancing|index reconstitution", re.I)
TITLE_NON_EQUITY = re.compile(r"fixed income|g-?sec|sdl|bond|debt|t-bill|money market", re.I)


# ----------------------------------------------------------------------------------------------------------- fetch
def listing_items() -> list[dict]:
    h = LISTING.read_text(encoding="utf-8", errors="ignore")
    pat = re.compile(r'<div class="pressItem" data-date="([^"]+)"[^>]*>\s*<p>[^<]*</p>\s*'
                     r"<a href='([^']+)'[^>]*>(.*?)</a>", re.S)
    seen, out = set(), []
    for d, href, title in pat.findall(h):
        title = htmlmod.unescape(re.sub(r"\s+", " ", title)).strip()
        date = dt.datetime.strptime(d.strip(), "%b %d, %Y").date()
        key = (href, title)
        if key in seen:  # the listing repeats a handful of items verbatim
            continue
        seen.add(key)
        out.append({"date": date, "title": title, "href": href, "file": href.rsplit("/", 1)[-1]})
    return out


def title_wef(title: str) -> str | None:
    m = re.search(r"w\.?e\.?f\.?\s*([A-Za-z]+\s+\d{1,2},?\s*\d{4}|\d{1,2}-[A-Za-z]{3}-\d{4})", title)
    if not m:
        return None
    d = pd.to_datetime(re.sub(r"(\d),?\s*(\d{4})", r"\1, \2", m.group(1)), errors="coerce")
    return None if pd.isna(d) else str(d.date())


def fetch() -> pd.DataFrame:
    import requests
    rows = []
    sel = [i for i in listing_items() if i["date"] >= START and TITLE_SEL.search(i["title"])]
    s = requests.Session()
    s.headers.update(UA)
    for it in sorted(sel, key=lambda r: (r["date"], r["file"])):
        p = CACHE / it["file"]
        equity = not TITLE_NON_EQUITY.search(it["title"])
        status = "ok" if p.exists() else ("skipped_non_equity" if not equity else "")
        if equity and not p.exists():
            url = BASE + it["href"]
            try:
                r = s.get(url, timeout=60)
                ok = r.status_code == 200 and r.content[:4] == b"%PDF"
                if ok:
                    p.write_bytes(r.content)
                status = "ok" if ok else f"http_{r.status_code}_or_not_pdf"
            except Exception as e:  # noqa: BLE001 - recorded in the manifest, never silently dropped
                status = f"error_{type(e).__name__}"
            time.sleep(0.6)  # <= 2 req/s
        rows.append({"date": it["date"], "title": it["title"], "file": it["file"], "url": BASE + it["href"],
                     "equity": equity, "title_wef": title_wef(it["title"]), "fetch_status": status})
    m = pd.DataFrame(rows)
    m.to_csv(MANIFEST, index=False)
    print(m.fetch_status.value_counts().to_string())
    return m


# ----------------------------------------------------------------------------------------------------------- text
TEXT_CACHE = ROOT / ".cache" / "membership_rebuild" / "text"
OCR_PS1 = Path(__file__).with_name("_winocr.ps1")
MIN_TEXT = 300  # below this many characters of extracted text a PDF is treated as image-only and OCR'd


def _ocr_pdf(pdf: Path) -> str:
    """Windows.Media.Ocr fallback (win32 only). Rebuilds table rows by grouping OCR lines on their y coordinate."""
    import subprocess
    import tempfile

    import fitz  # PyMuPDF
    out = []
    with tempfile.TemporaryDirectory() as td:
        for i, page in enumerate(fitz.open(str(pdf))):
            png = Path(td) / f"p{i:02d}.png"
            page.get_pixmap(dpi=200).save(str(png))
            r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(OCR_PS1),
                                str(png)], capture_output=True, text=True, timeout=180)
            items = []
            for ln in r.stdout.splitlines():
                parts = ln.split("\t", 2)
                if len(parts) == 3 and parts[0].lstrip("-").isdigit():
                    items.append((int(parts[0]), int(parts[1]), parts[2]))
            items.sort()
            rows, cur, y0 = [], [], None
            for y, x, t in items:
                if y0 is not None and y - y0 > 14:
                    rows.append(" ".join(t for _, t in sorted(cur)))
                    cur = []
                if not cur:
                    y0 = y
                cur.append((x, t))
            if cur:
                rows.append(" ".join(t for _, t in sorted(cur)))
            out.append("\n".join(rows))
    return "\n".join(out)


def pdf_text(file: str) -> tuple[str, str]:
    """(text, method). Cached under .cache/membership_rebuild/text/ (regenerable, gitignored)."""
    TEXT_CACHE.mkdir(parents=True, exist_ok=True)
    c = TEXT_CACHE / (file + ".txt")
    if c.exists():
        method, _, body = c.read_text(encoding="utf-8").partition("\n")
        return body, method
    import pypdf
    try:
        body = "\n".join(pg.extract_text() or "" for pg in pypdf.PdfReader(str(CACHE / file)).pages)
    except Exception:  # noqa: BLE001
        body = ""
    method = "pypdf"
    if len(body.strip()) < MIN_TEXT and sys.platform == "win32":
        try:
            body, method = _ocr_pdf(CACHE / file), "winocr"
        except Exception as e:  # noqa: BLE001
            method = f"ocr_failed_{type(e).__name__}"
    c.write_text(method + "\n" + body, encoding="utf-8")
    return body, method


# ----------------------------------------------------------------------------------------------------------- parse
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RX = rf"((?:{MONTHS})\s+\d{{1,2}}\s*,?\s*\d{{4}})"
EFF_RX = re.compile(rf"(?:effective\s+(?:from|date|on)?|w\.?\s?e\.?\s?f\.?|with\s+effect\s+from)\s*:?\s*(?:the\s+)?"
                    rf"{DATE_RX}", re.I)
N500_SUFFIX = (r"(?!\s*(?:Multicap|Value|Momentum|Quality|Equal|Shariah|LargeMidSmall|Low|Multifactor|Healthcare|"
               r"Flexicap|Ahimsa|Multi))")
H500 = re.compile(r"^\s*(?:\d{1,2}|[A-Za-z])\s*[\)\.]\s*NIFTY\s?500" + N500_SUFFIX + r"(?:\s+index)?\s*:?\s*$", re.I)
HANY = re.compile(r"^\s*(?:\d{1,2}|[A-Za-z]{1,2})\s*[\)\.]\s*(?:NIFTY|Nifty)|^\s*[A-H]\.\s+[A-Z]")
END = re.compile(r"^\s*(?:About (?:National Stock|NSE|The National|IISL|India Index)|For more (?:details|information))",
                 re.I)
TABLE_500 = re.compile(r"^\s*\d{1,2}\s+NIFTY\s?500\b" + N500_SUFFIX + r"\s*(.*)$", re.I)
TABLE_ANY = re.compile(r"^\s*\d{1,2}\s+(?:NIFTY|Nifty)|^\s*\d{1,2}\s*$")
REMARK = re.compile(r"\b([A-Z0-9][A-Z0-9&\-]{1,19})[*#]*\s+(Inclusion revoked|Exclusion revoked|Inclusion|Exclusion)\s*$")
ROW = re.compile(r"^\s*(\d{1,3})(?:\s+(.*\S))?\s*$")
SYMTOK = re.compile(r"^[A-Z0-9][A-Z0-9&\-]{0,19}$")
NOT_SYM = {"LTD", "LIMITED", "INDIA", "BANK", "CO", "OF", "AND", "THE", "REIT", "PLC", "AG", "II", "III", "NIFTY",
           "NIFTY500", "SYMBOL", "NSE", "SME", "IPO", "EMERGE"}
REPLACES = re.compile(r"stands\s+replaced\s+with\s+the\s+list", re.I)


def _date(s: str) -> pd.Timestamp:
    return pd.to_datetime(re.sub(r"\s*,?\s*(\d{4})$", r", \1", re.sub(r"\s+", " ", s.strip())), errors="coerce")


def _sym(tok: str) -> str | None:
    tok = tok.strip().rstrip("*#").strip()
    if SYMTOK.match(tok) and re.search(r"[A-Z]", tok) and tok not in NOT_SYM:
        return tok
    return None


def _eff_before(text: str, pos: int, fallback: str | None) -> tuple[pd.Timestamp | None, str]:
    """Effective date for a section: the last w.e.f./effective-from date stated before it, else the title's w.e.f.,
    else the first one stated after it."""
    best = None
    for m in EFF_RX.finditer(text, 0, pos):
        best = m
    if best is not None and pd.notna(_date(best.group(1))):
        return _date(best.group(1)), "text_before_section"
    if fallback:
        return pd.Timestamp(fallback), "title_wef"
    m = EFF_RX.search(text, pos)
    if m and pd.notna(_date(m.group(1))):
        return _date(m.group(1)), "text_after_section"
    return None, "none"


def _rows(lines: list[str]) -> tuple[list[str], list[str]]:
    """Symbols from the 'Sr. No. | Company Name | Symbol' rows of one list. A row starts with its serial number (which
    must be the next in sequence, so stray page numbers are not rows) and may wrap onto following lines; the symbol
    is the last upper-case token of the row, skipping trailing page numbers and page-footer words."""
    syms, bad, buf, nxt = [], [], None, 1

    def flush(b):
        sym = None
        for tok in reversed(b.split()):
            if tok.isdigit() or re.search(r"[a-z@]", tok) or len(tok.rstrip("*#")) < 2:
                continue
            sym = _sym(tok)
            break
        (syms.append(sym) if sym else bad.append(b))

    for ln in lines:
        s = ln.strip()
        if not s or re.match(r"^(Sr\.?|No\.|Company Name|Symbol|Index Name|Security)", s, re.I):
            continue
        m = ROW.match(s)
        if m and int(m.group(1)) == nxt:
            if buf is not None:
                flush(buf)
            buf, nxt = (m.group(2) or ""), nxt + 1
        elif buf is not None and not s.isdigit():
            buf += " " + s
    if buf is not None:
        flush(buf)
    return syms, bad


def parse_release(file: str, text: str, title_wef: str | None) -> tuple[list[dict], dict]:
    lines = text.splitlines()
    offs, o = [], 0
    for ln in lines:
        offs.append(o)
        o += len(ln) + 1
    ev = []
    info = {"sections": 0, "table_rows": 0, "unparsed_rows": [], "supersedes": bool(REPLACES.search(text))}
    # (a) classic sections: "k) NIFTY 500" ... "being excluded" rows ... "being included" rows
    i = 0
    while i < len(lines):
        if not H500.match(lines[i]):
            i += 1
            continue
        start, j = i, i + 1
        while j < len(lines) and not (HANY.match(lines[j]) or END.match(lines[j])):
            j += 1
        eff, eff_src = _eff_before(text, offs[start], title_wef)
        mode, blocks = None, {"drop": [], "add": []}
        for ln in lines[start + 1:j]:
            low = ln.lower().strip()
            if re.search(r"being\s+excluded|are\s+excluded|is\s+excluded|being\s+removed", low):
                mode = "drop"
                continue
            if re.search(r"being\s+included|are\s+included|is\s+included", low):
                mode = "add"
                continue
            if re.match(r"(the above|no (?:exclusion|inclusion|change)|\*|#)", low):
                mode = None
                continue
            if mode:
                blocks[mode].append(ln)
        info["sections"] += 1
        for act in ("drop", "add"):
            syms, bad = _rows(blocks[act])
            info["unparsed_rows"] += [f"{act}: {b}" for b in bad]
            ev += [{"file": file, "symbol_raw": s, "action": act, "effective": eff, "eff_source": eff_src,
                    "format": "section"} for s in syms]
        i = j
    # (b) remark tables: "k Nifty 500 <Security> <SYMBOL> <Inclusion | Exclusion | Inclusion revoked | ...>"
    i = 0
    while i < len(lines):
        m = TABLE_500.match(lines[i])
        if not m:
            i += 1
            continue
        eff, eff_src = _eff_before(text, offs[i], title_wef)
        chunk, j = [m.group(1)], i + 1
        while j < len(lines) and not (TABLE_ANY.match(lines[j]) or END.match(lines[j])
                                      or lines[j].strip().startswith(("*", "#", "The above", "Sr."))):
            chunk.append(lines[j])
            j += 1
        for ln in chunk:
            r = REMARK.search(ln)
            if r:
                act = {"Inclusion": "add", "Exclusion": "drop", "Inclusion revoked": "revoke_add",
                       "Exclusion revoked": "revoke_drop"}[r.group(2)]
                info["table_rows"] += 1
                ev.append({"file": file, "symbol_raw": r.group(1), "action": act, "effective": eff,
                           "eff_source": eff_src, "format": "remark_table"})
        i = j
    return ev, info


def parse() -> pd.DataFrame:
    m = pd.read_csv(MANIFEST)
    rows, log = [], {}
    for r in m[m.fetch_status == "ok"].itertuples():
        if r.file in log:
            continue
        text, method = pdf_text(r.file)
        wef = r.title_wef if isinstance(r.title_wef, str) else None
        ev, info = parse_release(r.file, text, wef)
        info.update({"text_method": method, "text_chars": len(text), "date": str(r.date), "title": r.title,
                     "n500_mentioned": bool(re.search(r"NIFTY\s?500" + N500_SUFFIX, text, re.I)), "events": len(ev)})
        log[r.file] = info
        for e in ev:
            e["announced"] = str(r.date)
        rows += ev
    e = pd.DataFrame(rows)
    e["effective"] = pd.to_datetime(e["effective"]).dt.date
    e = e.sort_values(["effective", "announced", "file", "action", "symbol_raw"]).reset_index(drop=True)
    e.to_csv(EVENTS, index=False)
    PARSE_LOG.write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
    n_sec = sum(1 for v in log.values() if v["sections"] or v["table_rows"])
    print(f"releases read {len(log)}; with a NIFTY 500 change {n_sec}; events {len(e)}")
    print(e.action.value_counts().to_string())
    return e


# ----------------------------------------------------------------------------------------------------------- build
DUP_WINDOW_DAYS = 45  # same symbol + same action within this many days across releases = one event, re-dated


def renames() -> pd.DataFrame:
    f = next((p for p in SYMCHG if p.exists()), None)
    if f is None:
        raise FileNotFoundError("symbolchange.csv not cached (see SYMCHG)")
    s = pd.read_csv(f, encoding="latin-1")
    s.columns = [c.strip().upper() for c in s.columns]
    s = s.rename(columns={"OLD SYMBOL": "old", "NEW SYMBOL": "new", "EFFECTIVE DATE": "date"})
    s["old"], s["new"] = s["old"].str.strip(), s["new"].str.strip()
    s["date"] = pd.to_datetime(s["date"].str.strip(), format="%d-%b-%Y", errors="coerce")
    s = s.dropna(subset=["date"])[["old", "new", "date"]].assign(source="nse_symbolchange")
    extra = pd.read_csv(ALIASES)[["old", "new"]].assign(source="manual_alias")
    if ALIAS_MAP.exists():
        am = json.loads(ALIAS_MAP.read_text(encoding="utf-8"))["aliases"]
        extra = pd.concat([extra, pd.DataFrame([{"old": k, "new": v["to"], "source": "delisted_alias_map"}
                                                for k, v in am.items()])])
    extra = extra[~extra.old.isin(s.old)].assign(date=pd.Timestamp("2099-01-01"))  # undated: always applies
    return pd.concat([s, extra], ignore_index=True).sort_values("date")


def to_current(sym: str, asof: pd.Timestamp, rn: pd.DataFrame) -> str:
    """Follow NSE renames that take effect after `asof` (a rename is not an exit)."""
    seen = set()
    while sym not in seen:
        seen.add(sym)
        r = rn[(rn.old == sym) & (rn.date > asof - pd.Timedelta(days=30))]
        if r.empty:
            break
        sym, asof = r.iloc[0]["new"], r.iloc[0]["date"]
    return sym


def alias_groups(rn: pd.DataFrame) -> dict[str, set[str]]:
    """Every symbol linked to a symbol through the rename table (connected component), for price-data lookups."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for o, n in zip(rn.old, rn.new):
        parent[find(o)] = find(n)
    groups: dict[str, set[str]] = {}
    for x in list(parent):
        groups.setdefault(find(x), set()).add(x)
    return {x: groups[find(x)] for x in parent}


def anchor_symbols() -> list[str]:
    a = pd.read_csv(ANCHOR, header=None, skiprows=2, dtype=str)
    syms = a.iloc[:, 1].str.strip()
    assert syms.notna().all() and syms.nunique() == len(syms) == 500, "anchor list is not 500 unique symbols"
    return sorted(syms)


def resolve(e: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Apply supersessions, revocations and re-datings. Returns the clean add/drop events and a log of each fix."""
    log = []
    e = e.copy()
    e["effective"] = pd.to_datetime(e["effective"])
    e["announced"] = pd.to_datetime(e["announced"])
    e["keep"] = True
    plog = json.loads(PARSE_LOG.read_text(encoding="utf-8"))
    # (1) a release that says the earlier list "stands replaced with the list given hereunder" replaces every
    #     NIFTY 500 section event of earlier releases with the same effective date.
    for f in [f for f, v in plog.items() if v["supersedes"] and v["sections"]]:
        new = e[(e.file == f) & (e.format == "section")]
        for eff in new.effective.unique():
            old = e.keep & (e.format == "section") & (e.effective == eff) & (e.file != f) & \
                  (e.announced < new.announced.min())
            for r in e[old].itertuples():
                log.append({"fix": "superseded", "file": r.file, "symbol": r.ticker, "action": r.action,
                            "effective": str(r.effective.date()), "by": f})
            e.loc[old, "keep"] = False
    # (2) revocations cancel the latest earlier-announced event of that symbol and action
    for r in e[e.action.str.startswith("revoke_")].itertuples():
        act = r.action.replace("revoke_", "")
        cand = e[e.keep & (e.ticker == r.ticker) & (e.action == act) & (e.announced < r.announced)]
        e.loc[r.Index, "keep"] = False
        if cand.empty:
            log.append({"fix": "revocation_without_target", "file": r.file, "symbol": r.ticker, "action": r.action})
            continue
        k = cand.sort_values("announced").index[-1]
        e.loc[k, "keep"] = False
        log.append({"fix": "revoked", "file": e.loc[k, "file"], "symbol": r.ticker, "action": act,
                    "effective": str(e.loc[k, "effective"].date()), "by": r.file})
    # (3) same symbol + action announced twice within DUP_WINDOW_DAYS (a reschedule, e.g. the 2017 SBI-associate
    #     mergers or the 2020 Yes Bank replacement): one event, dated by the later-announced release.
    e = e[e.keep].sort_values(["ticker", "action", "effective", "announced"])
    drop_idx = []
    for (_t, _a), g in e.groupby(["ticker", "action"]):
        g = g.sort_values("effective")
        prev = None
        for idx, row in g.iterrows():
            if prev is not None and abs((row.effective - g.loc[prev, "effective"]).days) <= DUP_WINDOW_DAYS:
                loser, winner = (prev, idx) if row.announced >= g.loc[prev, "announced"] else (idx, prev)
                drop_idx.append(loser)
                log.append({"fix": "duplicate_redated", "file": g.loc[loser, "file"], "symbol": _t, "action": _a,
                            "effective": str(g.loc[loser, "effective"].date()), "by": g.loc[winner, "file"],
                            "kept_effective": str(g.loc[winner, "effective"].date())})
                prev = winner
            else:
                prev = idx
    e = e.drop(index=drop_idx)
    return e.drop(columns="keep").sort_values(["effective", "action", "ticker"]).reset_index(drop=True), log


def roll(ev: pd.DataFrame, anchor: set[str]) -> tuple[list[tuple[pd.Timestamp, set[str]]], list[dict]]:
    """States [(valid_from, members)] in date order, rolled backward and forward from the anchor date.
    Walking back past effective date d: names ADDED at d were not members before d (remove them); names DROPPED at
    d were members before d (add them back). Walking forward: the usual drop-then-add."""
    issues = []
    back = ev[ev.effective <= ANCHOR_DATE]
    fwd = ev[ev.effective > ANCHOR_DATE]
    states_back = []
    cur = set(anchor)
    for d in sorted(back.effective.unique(), reverse=True):
        g = back[back.effective == d]
        adds, drops = set(g[g.action == "add"].ticker), set(g[g.action == "drop"].ticker)
        for s in adds - cur:
            issues.append({"date": str(pd.Timestamp(d).date()), "direction": "backward", "symbol": s,
                           "issue": "added at d but not a member after d"})
        for s in drops & cur:
            issues.append({"date": str(pd.Timestamp(d).date()), "direction": "backward", "symbol": s,
                           "issue": "dropped at d but still a member after d"})
        states_back.append((pd.Timestamp(d), set(cur)))  # composition in force from d onward
        cur = (cur - adds) | drops
    first = (pd.Timestamp("2016-12-01"), set(cur))
    states = [first] + list(reversed(states_back))
    cur = set(anchor)  # the composition in force at the anchor date; roll forward
    for d in sorted(fwd.effective.unique()):
        g = fwd[fwd.effective == d]
        adds, drops = set(g[g.action == "add"].ticker), set(g[g.action == "drop"].ticker)
        for s in drops - cur:
            issues.append({"date": str(pd.Timestamp(d).date()), "direction": "forward", "symbol": s,
                           "issue": "dropped at d but not a member before d"})
        for s in adds & cur:
            issues.append({"date": str(pd.Timestamp(d).date()), "direction": "forward", "symbol": s,
                           "issue": "added at d but already a member before d"})
        cur = (cur - drops) | adds
        states.append((pd.Timestamp(d), set(cur)))
    return states, issues


def build() -> pd.DataFrame:
    rn = renames()
    e = pd.read_csv(EVENTS, parse_dates=["effective", "announced"])
    e = e.dropna(subset=["effective"])
    man = pd.read_csv(MANUAL, parse_dates=["effective", "announced"])
    man["format"], man["eff_source"] = "manual", "manual_from_release_text"
    voids = man[man.action == "void"]
    e = pd.concat([e, man[man.action != "void"].drop(columns="note")], ignore_index=True)
    vmask = pd.Series(False, index=e.index)
    for v in voids.itertuples():
        vmask |= (e.effective == v.effective) & (e.announced < v.announced) & (e.format != "manual")
    void_log = [{"fix": "void", "file": r.file, "symbol": r.symbol_raw, "action": r.action,
                 "effective": str(r.effective.date()), "by": voids.file.iloc[0]} for r in e[vmask].itertuples()]
    e = e[~vmask]
    e["ticker"] = [to_current(s, d, rn) for s, d in zip(e.symbol_raw, e.effective)]
    ev, fixes = resolve(e)
    fixes = void_log + fixes
    anchor = {to_current(s, ANCHOR_DATE, rn) for s in anchor_symbols()}
    states, issues = roll(ev, anchor)
    # intervals per ticker from consecutive states
    src = {(r.ticker, r.effective, r.action): r.file for r in ev.itertuples()}
    rows = []
    open_ = {}
    for k, (d, mem) in enumerate(states):
        nxt = states[k + 1][0] if k + 1 < len(states) else None
        for t in mem - set(open_):
            open_[t] = d
        if nxt is not None:
            nmem = states[k + 1][1]
            for t in [t for t in list(open_) if t not in nmem]:
                start = open_.pop(t)
                rows.append({"ticker": t, "from_date": start, "to_date": nxt - pd.Timedelta(days=1),
                             "from_event": src.get((t, start, "add"), "start_of_window"),
                             "to_event": src.get((t, nxt, "drop"), "")})
    for t, start in open_.items():
        rows.append({"ticker": t, "from_date": start, "to_date": OPEN_END,
                     "from_event": src.get((t, start, "add"), "start_of_window"), "to_event": "open"})
    out = pd.DataFrame(rows).sort_values(["ticker", "from_date"]).reset_index(drop=True)
    out["from_censored"] = out["from_event"].eq("start_of_window")
    ag = alias_groups(rn)
    out["aliases"] = ["|".join(sorted(ag.get(t, {t}))) for t in out.ticker]
    out.loc[out.from_censored, "from_date"] = pd.Timestamp("2017-01-01")
    for c in ("from_date", "to_date"):
        out[c] = pd.to_datetime(out[c]).dt.date
    out.to_parquet(OUT, index=False)
    ev.to_csv(EXPLORE / "2026-11-30_membership_rebuild_events_resolved.csv", index=False)
    (EXPLORE / "2026-11-30_membership_rebuild_build_log.json").write_text(json.dumps(
        {"anchor_date": str(ANCHOR_DATE.date()), "anchor_members": len(anchor), "events_raw": int(len(e)),
         "events_resolved": int(len(ev)), "effective_dates": int(ev.effective.nunique()), "fixes": fixes,
         "roll_issues": issues, "intervals": int(len(out)), "tickers": int(out.ticker.nunique())},
        indent=1, default=str), encoding="utf-8")
    print(f"resolved events {len(ev)}; fixes {len(fixes)}; roll issues {len(issues)}; intervals {len(out)}; "
          f"tickers {out.ticker.nunique()}")
    return out


if __name__ == "__main__":
    for stage in sys.argv[1:] or ["fetch", "parse", "build"]:
        globals()[stage]()
