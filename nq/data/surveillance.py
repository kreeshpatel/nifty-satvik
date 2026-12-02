"""NSE surveillance and price-band feed, and the live pre-trade refusals (owner-approved live change, 2026-12-02).

Owner decision 2026-12-02 (`live_pretrade_refusal` in models/bhanushali_weekly/config.json): from the effective
session on, the live book takes NO NEW ENTRY in a name that is
  * under GSM, any stage (NSE reportGSM lists every GSM name, stage 0 included);
  * under long-term ASM at stage II or higher (NSE reportASM, longterm, survCode "LTASM - II/III/IV ...");
  * in the trade-to-trade segment (series BE or BZ in the NSE daily band list sec_list_DDMMYYYY.csv);
and makes NO FILL on an entry session that OPENS LOCKED AT THE UPPER PRICE LIMIT (open == high and open at the
upper band, prev close x (1 + band%), for a name whose band list gives a numeric band; F&O names carry "No Band").

FAIL-OPEN. If the data a check needs is missing for a session, that check does not refuse; the session is listed in
`missing` and scan health reads it AMBER. A refusal never adds an action: it can only remove a fill.

POINT IN TIME. The record (results/surveillance_record.json) is keyed by date and is written by the daily
`cron-surveillance` workflow and by the Saturday scan:
  * `lists[date]`  - the GSM / ASM lists fetched on `date` (end of day). A fill on session d uses the latest lists
                     dated strictly before d and no more than LIST_MAX_AGE_DAYS old.
  * `bands[date]`  - the band list FOR `date` (sec_list_DDMMYYYY.csv names the day it is in force). A fill on d
                     uses bands[d] for the series and the band.
Only names in `universe` are stored for the band list (it lists ~3,700 securities a day); GSM/ASM are stored whole.

SOURCES (public; www.nseindia.com API answers 200 to a browser User-Agent, measured 2026-12-02):
  https://www.nseindia.com/api/reportGSM, https://www.nseindia.com/api/reportASM,
  https://nsearchives.nseindia.com/content/equities/sec_list_DDMMYYYY.csv
"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "results" / "surveillance_record.json"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
       "Referer": "https://www.nseindia.com/", "Accept": "*/*"}
GSM_URL = "https://www.nseindia.com/api/reportGSM"
ASM_URL = "https://www.nseindia.com/api/reportASM"
SEC_LIST_URL = "https://nsearchives.nseindia.com/content/equities/sec_list_{d:%d%m%Y}.csv"
LIST_MAX_AGE_DAYS = 7          # lists older than this before a fill session count as missing (fail-open)
KEEP_DAYS = 400                # the record keeps this many calendar days
T2T_SERIES = ("BE", "BZ")
ASM_LT_MIN_STAGE = 2
LOCK_TOL = 0.001               # open within 0.1% of the upper band (tick rounding), and open == high
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}


# ------------------------------------------------------------------------------------------------- parsing
def parse_gsm(rows) -> dict:
    """{symbol: survCode} for every name on the GSM list (any stage)."""
    return {str(r["symbol"]).strip(): str(r.get("survCode") or r.get("gsmStage") or "GSM")
            for r in rows or [] if isinstance(r, dict) and r.get("symbol")}


def asm_stage(code: str) -> int:
    """'LTASM - III (15)' -> 3; 0 when the stage cannot be read."""
    m = re.search(r"ASM\s*-\s*([IVX]+)", str(code or ""), re.I)
    return _ROMAN.get(m.group(1).upper(), 0) if m else 0


def parse_asm_lt(payload) -> dict:
    """{symbol: stage} for the long-term ASM list."""
    rows = ((payload or {}).get("longterm") or {}).get("data") or []
    return {str(r["symbol"]).strip(): asm_stage(r.get("survCode")) for r in rows if isinstance(r, dict) and r.get("symbol")}


def parse_sec_list(text: str, universe=None) -> dict:
    """{"b": {symbol: band %}, "s": {symbol: series}} from sec_list_DDMMYYYY.csv, universe names only when given.
    `b` holds numeric bands only (F&O names read "No Band" and cannot lock); `s` holds non-EQ series only. A name
    listed in several series keeps the trade-to-trade one if any."""
    df = pd.read_csv(io.StringIO(text), dtype=str)
    df.columns = [c.strip() for c in df.columns]
    uni = set(universe) if universe is not None else None
    bands: dict = {}
    series: dict = {}
    for _, r in df.iterrows():
        sym, ser = str(r["Symbol"]).strip(), str(r["Series"]).strip()
        if uni is not None and sym not in uni:
            continue
        b = str(r.get("Band", "")).strip()
        if ser != "EQ" and series.get(sym) not in T2T_SERIES:
            series[sym] = ser
        if re.fullmatch(r"\d+(\.\d+)?", b) and (sym not in bands or ser in T2T_SERIES):
            bands[sym] = float(b)
    return {"b": bands, "s": series}


# ------------------------------------------------------------------------------------------------- record
def load_record(path: Path = RECORD) -> dict:
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no record yet: everything is missing (fail-open)
        rec = {}
    rec.setdefault("lists", {})
    rec.setdefault("bands", {})
    return rec


def save_record(rec: dict, path: Path = RECORD, today=None) -> None:
    cut = (pd.Timestamp(today or pd.Timestamp.today()) - pd.Timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%d")
    for k in ("lists", "bands"):
        rec[k] = {d: v for d, v in sorted(rec.get(k, {}).items()) if d >= cut}
    rec["_doc"] = ("NSE surveillance lists (by fetch date) and band lists (by the date in force) for the live "
                   "pre-trade refusals; nq/data/surveillance.py. Written by cron-surveillance and the weekly scan.")
    # one line per date, so the daily commit diffs as one added line rather than a reformatted file
    parts = [f'"_doc": {json.dumps(rec["_doc"])}']
    for k in ("bands", "lists"):
        body = ",\n".join(f"  {json.dumps(d)}: {json.dumps(v, sort_keys=True, separators=(',', ':'))}"
                          for d, v in sorted(rec[k].items()))
        parts.append(f'"{k}": {{\n{body}\n }}' if body else f'"{k}": {{}}')
    Path(path).write_text("{\n " + ",\n ".join(parts) + "\n}\n", encoding="utf-8")


def update_record(rec: dict, *, today=None, universe=None, sessions=None, fetch=None) -> dict:
    """Fetch today's GSM/ASM lists and every missing band list for `sessions` (dates) into `rec`.
    Returns {"lists": ok?, "bands_added": [...], "errors": [...]}. Never raises."""
    import requests
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    errors, added = [], []
    sess = requests.Session()

    def _get(url):
        if fetch is not None:
            return fetch(url)
        r = sess.get(url, headers=HDR, timeout=40)
        return r.status_code, r.text

    ok_lists = False
    try:
        sg, tg = _get(GSM_URL)
        sa, ta = _get(ASM_URL)
        if sg == 200 and sa == 200:
            rec["lists"][str(today.date())] = {"gsm": parse_gsm(json.loads(tg)), "asm_lt": parse_asm_lt(json.loads(ta)),
                                               "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            ok_lists = True
        else:
            errors.append(f"lists: HTTP gsm {sg} asm {sa}")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"lists: {type(exc).__name__}: {exc}")
    for d in sessions or []:
        k = str(pd.Timestamp(d).date())
        if k in rec["bands"]:
            continue
        try:
            st, tx = _get(SEC_LIST_URL.format(d=pd.Timestamp(d)))
            if st == 200:
                rec["bands"][k] = parse_sec_list(tx, universe)
                added.append(k)
            elif st != 404:
                errors.append(f"bands {k}: HTTP {st}")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"bands {k}: {type(exc).__name__}: {exc}")
    return {"lists": ok_lists, "bands_added": added, "errors": errors}


# ------------------------------------------------------------------------------------------------- refusal
class PretradeRefusal:
    """The engine hook: ``reason(ticker, day, s, i)`` -> a refusal string, or None to allow the fill.

    ``s``/``i`` are the engine's per-ticker arrays and the session index (for the upper-lock test: o, h, c).
    Sessions before ``effective`` are never refused, so the rebuilt history before the change is untouched.
    ``log`` collects every refusal; ``missing`` every (check, session) that failed open."""

    def __init__(self, record: dict, effective: str, cfg: dict | None = None):
        self.rec = record or {"lists": {}, "bands": {}}
        self.eff = pd.Timestamp(effective).normalize()
        c = cfg or {}
        self.on = {k: bool(c.get(k, True)) for k in ("gsm", "asm_lt", "t2t", "upper_lock")}
        self.asm_min = int(c.get("asm_lt_min_stage", ASM_LT_MIN_STAGE))
        self.log: list[dict] = []
        self.missing: set = set()
        self._seen: set = set()
        self._list_dates = sorted(self.rec.get("lists", {}))

    def _lists_for(self, day: pd.Timestamp):
        prior = [d for d in self._list_dates if pd.Timestamp(d) < day]
        if not prior or (day - pd.Timestamp(prior[-1])).days > LIST_MAX_AGE_DAYS:
            return None
        return self.rec["lists"][prior[-1]]

    def reason(self, t: str, day, s=None, i=None):
        day = pd.Timestamp(day).normalize()
        if day < self.eff:
            return None
        k = str(day.date())
        why = None
        if self.on["gsm"] or self.on["asm_lt"]:
            L = self._lists_for(day)
            if L is None:
                self.missing.add(("surveillance_lists", k))
            else:
                if self.on["gsm"] and t in (L.get("gsm") or {}):
                    why = f"surveillance: GSM ({L['gsm'][t]})"
                elif self.on["asm_lt"] and (L.get("asm_lt") or {}).get(t, 0) >= self.asm_min:
                    why = f"surveillance: long-term ASM stage {L['asm_lt'][t]}"
        if why is None and (self.on["t2t"] or self.on["upper_lock"]):
            B = self.rec.get("bands", {}).get(k)
            if B is None:
                self.missing.add(("band_list", k))
            else:
                ser, band = (B.get("s") or {}).get(t), (B.get("b") or {}).get(t)
                if self.on["t2t"] and ser in T2T_SERIES:
                    why = f"trade-to-trade: series {ser}"
                elif self.on["upper_lock"] and band and s is not None and i is not None and i > 0:
                    o, h, pc = float(s["o"][i]), float(s["h"][i]), float(s["c"][i - 1])
                    up = pc * (1 + float(band) / 100.0)
                    if pc > 0 and abs(h - o) <= 1e-9 * max(o, 1.0) and o >= up * (1 - LOCK_TOL):
                        why = f"upper-limit lock: opened at the {band:g}% upper band"
        if why and (t, k) not in self._seen:
            self._seen.add((t, k))
            self.log.append({"ticker": t, "date": k, "reason": why})
        return why

    def summary(self) -> dict:
        return {"effective": str(self.eff.date()), "refused": list(self.log),
                "missing": sorted([{"check": c, "date": d} for c, d in self.missing], key=lambda x: (x["date"], x["check"]))}


def card_flag(record: dict, ticker: str, as_of) -> str | None:
    """Display-only: the refusal a NEW card for ``ticker`` would meet next session, from the latest lists and bands
    on or before ``as_of`` (the upper-lock test needs the entry session's own bar, so it is not shown)."""
    rec = record or {}
    lists = sorted(d for d in rec.get("lists", {}) if d <= str(pd.Timestamp(as_of).date()))
    bands = sorted(d for d in rec.get("bands", {}) if d <= str(pd.Timestamp(as_of).date()))
    if lists:
        L = rec["lists"][lists[-1]]
        if ticker in (L.get("gsm") or {}):
            return f"Not filled: surveillance (GSM, {L['gsm'][ticker]})"
        if (L.get("asm_lt") or {}).get(ticker, 0) >= ASM_LT_MIN_STAGE:
            return f"Not filled: surveillance (long-term ASM stage {L['asm_lt'][ticker]})"
    if bands:
        ser = (rec["bands"][bands[-1]].get("s") or {}).get(ticker)
        if ser in T2T_SERIES:
            return f"Not filled: trade-to-trade (series {ser})"
    return None
