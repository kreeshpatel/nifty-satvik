"""SHADOW pre-trade grade of the issued calls (IDEA-27, Build track item 5; owner-only). Reporting only.

Nothing here feeds a fill, a stop, a size, an order or the card list: the grade is computed AFTER the scan has made
every decision, from the record the scan already wrote, and it is stored on the issued-call row under owner-only keys
(shadow_grade, shadow_p_win, shadow_grade_*). The API strips them for every non-admin.

Spec: diagnostics/research/2026-12_pretrade_grade/METHOD.md. Factors: nq/risk/pretrade_grade.py. The grade ->
P(win) table is frozen in diagnostics/research/2026-12_pretrade_grade/grade_table.json (fit 2017-01..2023-12).

Inputs, each read as known at the call's issued_date (the signal Friday), and each optional (a missing input makes
its factor "unknown" = 1, listed in shadow_grade_missing, never an error):
  * daily OHLCV (the scan's own cache): F1 ext, F2 gap-through, F3 liquidity, F5 lower-circuit locks;
  * NSE PR zips' Bm*.txt under <root>/.cache/bhavcopy/raw: F4 event. The live scan fetches missing zips from the
    exchange archive host (#266 feed, reachable from Actions; owner 2026-12-06); research and the backfill read the cache;
  * results/surveillance_record.json lists (from 2026-12-02), else <root>/data/asm_events.parquet: F5 surveillance;
  * <root>/data/peer_clusters.parquet, else the committed 2026-06-29 snapshot: F6 cluster;
  * the committed Momentum 50 list [assumed current constituents]: F7.

A row that already carries a grade keeps it: the grade is frozen at its first computation.
"""
from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path

import pandas as pd

from nq.risk import pretrade_grade as PG

ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = Path(os.environ.get("NQ_ROOT") or ROOT)          # a checkout holding the git-ignored data
STUDY = ROOT / "diagnostics" / "research" / "2026-12_pretrade_grade"
TABLE_FILE = STUDY / "grade_table.json"
CLUSTER_SNAPSHOT = STUDY / "peer_clusters_latest.json"
MOM50_LIST = ROOT / "diagnostics" / "research" / "2026-12_sizing_cluster" / "inputs" / "ind_niftymidcap150momentum50_list.csv"
FIELDS = PG.FIELDS
FILLED = ("FILLED", "EXITED")
BM_COVER_FROM = pd.Timestamp("2019-02-01")
ASM_COVER_FROM = pd.Timestamp("2019-01-02")
SURV_MAX_AGE_DAYS = 7


# ── F4: board-meeting intimations from the PR zips ────────────────────────────────────────────────────
def parse_bm(text: str, file_date) -> list[dict]:
    """Rows of a Bm*.txt: 'COMPANY NAME   SYMBOL : DD-MON-YYYY : PURPOSE'. The symbol is the last token of the first
    field (scripts/eod_risk_scan.py:fetch_pr_feeds). Continuation lines without ' : ' are skipped."""
    out = []
    fd = str(pd.Timestamp(file_date).date())
    for line in text.splitlines()[1:]:
        parts = [x.strip() for x in line.split(" : ", 2)]
        if len(parts) < 2 or not parts[0]:
            continue
        d = pd.to_datetime(parts[1], format="%d-%b-%Y", errors="coerce")
        if pd.isna(d):
            continue
        out.append({"symbol": parts[0].split()[-1], "bm_date": str(d.date()),
                    "purpose": parts[2] if len(parts) > 2 else "", "file_date": fd})
    return out


def fetch_pr_zips(days, raw: Path) -> int:
    """Fetch missing pr_YYYYMMDD.zip files from the exchange ARCHIVE host into raw, the host GitHub Actions reaches
    (#266, scripts/eod_risk_scan.py). Polite and cached by nq.data.bhavcopy. Fail-open: a day that cannot be fetched
    is skipped, and F4 then reads it as not covered (score 1, unknown). Returns the number fetched."""
    from nq.data import bhavcopy as BC
    raw.mkdir(parents=True, exist_ok=True)
    pol, got = BC._Polite(), 0
    for ts in days:
        name = f"pr_{ts:%Y%m%d}.zip"
        if (raw / name).exists():
            continue
        try:
            code, body = BC._cached(pol, f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip", name)
        except Exception:  # noqa: BLE001 - blocked/offline: the day stays uncovered
            continue
        if code == 200 and body[:2] == b"PK":
            if not (raw / name).exists():
                (raw / name).write_bytes(body)
            got += 1
    return got


def load_bm(start, end, raw_dir: Path | None = None, fetch=None) -> tuple[dict[str, list[dict]], set]:
    """({symbol: [intimations]}, {file dates read}) from pr_YYYYMMDD.zip dated in [start, end].
    fetch: optional callable(days, raw_dir) that downloads missing zips first (the live scan passes fetch_pr_zips;
    research and the backfill read the local cache only)."""
    raw = Path(raw_dir or DATA_ROOT / ".cache" / "bhavcopy" / "raw")
    by: dict[str, list[dict]] = {}
    days: set = set()
    if fetch is not None:
        try:
            fetch(list(pd.bdate_range(pd.Timestamp(start), pd.Timestamp(end))), raw)
        except Exception:  # noqa: BLE001 - fail-open
            pass
    if not raw.is_dir():
        return by, days
    lo, hi = pd.Timestamp(start).strftime("%Y%m%d"), pd.Timestamp(end).strftime("%Y%m%d")
    for z in sorted(raw.glob("pr_*.zip")):
        m = re.match(r"pr_(\d{8})\.zip$", z.name)
        if not m or not (lo <= m.group(1) <= hi):
            continue
        try:
            zf = zipfile.ZipFile(z)
            for n in zf.namelist():
                if n.split("/")[-1].lower().startswith("bm"):
                    for r in parse_bm(zf.read(n).decode("latin1"), pd.Timestamp(m.group(1))):
                        by.setdefault(r["symbol"], []).append(r)
            days.add(pd.Timestamp(m.group(1)))
        except (zipfile.BadZipFile, OSError):
            continue
    return by, days


def bm_covered(d, days: set) -> bool:
    """Coverage for F4: the signal date is on or after 2019-02-01 and a PR zip was read in the 7 days up to it."""
    d0 = pd.Timestamp(d).normalize()
    return d0 >= BM_COVER_FROM and any(d0 - pd.Timedelta(days=7) <= x <= d0 for x in days)


# ── F5: surveillance flag ─────────────────────────────────────────────────────────────────────────────
def load_asm(path: Path | None = None) -> pd.DataFrame | None:
    p = Path(path or DATA_ROOT / "data" / "asm_events.parquet")
    if not p.exists():
        return None
    a = pd.read_parquet(p)
    a["date"] = pd.to_datetime(a["date"]).dt.normalize()
    return a.sort_values(["date", "eff_date"])


def asm_flag(asm: pd.DataFrame | None, ticker: str, d) -> bool | None:
    """Long-term ASM in force at d from the circular history: the latest event with circular date <= d, stage >= 21
    (combined code 20+k = LT stage k). None when the history does not cover d."""
    if asm is None:
        return None
    d0 = pd.Timestamp(d).normalize()
    if d0 < ASM_COVER_FROM or d0 > asm["date"].max() + pd.Timedelta(days=SURV_MAX_AGE_DAYS):
        return None
    e = asm[(asm["symbol"] == ticker) & (asm["date"] <= d0)]
    return bool(len(e) and float(e["stage"].iloc[-1]) >= 21)


def record_flag(record: dict | None, ticker: str, d) -> bool | None:
    """Long-term ASM (asm_lt >= 1) or any GSM from the latest surveillance_record list dated <= d and <= 7 days old.
    The record is current-only (lists from 2026-12-02); None when it has no list for d."""
    lists = (record or {}).get("lists") or {}
    d0 = pd.Timestamp(d).normalize()
    keys = [k for k in lists if pd.Timestamp(k) <= d0 and (d0 - pd.Timestamp(k)).days <= SURV_MAX_AGE_DAYS]
    if not keys:
        return None
    on = lists[max(keys)] or {}
    return bool(((on.get("asm_lt") or {}).get(ticker) or 0) >= 1 or ticker in (on.get("gsm") or {}))


def surv_flag(record, asm, ticker, d) -> bool | None:
    f = record_flag(record, ticker, d)
    return f if f is not None else asm_flag(asm, ticker, d)


# ── F6: peer clusters ─────────────────────────────────────────────────────────────────────────────────
class Clusters:
    """PIT peer cluster: the latest month_end strictly before the date (diag_sizing_cluster_2026_12.Clusters)."""

    def __init__(self, frame: pd.DataFrame | None):
        self.me, self.by = [], {}
        if frame is not None and len(frame):
            c = frame.copy()
            c["month_end"] = pd.to_datetime(c["month_end"]).dt.normalize()
            self.by = {m: dict(zip(g["symbol"], g["cluster"].astype(int))) for m, g in c.groupby("month_end")}
            self.me = sorted(self.by)

    def of(self, t, d):
        d0 = pd.Timestamp(d).normalize()
        prior = [m for m in self.me if m < d0]
        return self.by[prior[-1]].get(t) if prior else None


def load_clusters() -> Clusters:
    p = DATA_ROOT / "data" / "peer_clusters.parquet"
    if p.exists():
        return Clusters(pd.read_parquet(p))
    if CLUSTER_SNAPSHOT.exists():
        s = json.loads(CLUSTER_SNAPSHOT.read_text(encoding="utf-8"))
        return Clusters(pd.DataFrame([{"month_end": s["month_end"], "symbol": k, "cluster": v}
                                      for k, v in s["clusters"].items()]))
    return Clusters(None)


def load_constituents(path: Path = MOM50_LIST) -> list[str] | None:
    return list(pd.read_csv(path)["Symbol"].astype(str).str.strip()) if Path(path).exists() else None


def load_table(path: Path = TABLE_FILE) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - no table: grades are written, p_win is None
        return None


# ── the call record ───────────────────────────────────────────────────────────────────────────────────
def open_at(rows: list[dict], d, exclude_id: str | None = None) -> list[dict]:
    """Call-record positions open at d: filled on or before d and not exited by d (known at d)."""
    d0 = str(pd.Timestamp(d).date())
    out = []
    for r in rows:
        if r.get("id") == exclude_id or r.get("state") not in FILLED or not r.get("entry_date"):
            continue
        e, x = str(r["entry_date"])[:10], (str(r["exit_date"])[:10] if r.get("exit_date") else None)
        if e <= d0 and (x is None or x > d0):
            out.append(r)
    return out


def apply_shadow_grade(rows: list[dict], ohlcv: dict | None, prior: list[dict] | None = None, *, source: str = "live",
                       inputs: dict | None = None) -> list[dict]:
    """Writes FIELDS on every row in place; returns a report row per graded call. A row whose prior record (or the row
    itself) already has a grade keeps it. Without price data nothing new is graded. Only FIELDS keys are written."""
    old = {r["id"]: r for r in prior or []}
    report = []
    need = [r for r in rows if not (old.get(r["id"], {}).get("shadow_grade") or r.get("shadow_grade"))]
    for r in rows:
        src = old.get(r["id"]) if old.get(r["id"], {}).get("shadow_grade") else (r if r.get("shadow_grade") else None)
        if src is not None:
            for k in FIELDS:
                r[k] = src.get(k)
    dates = [str(r["issued_date"])[:10] for r in need if r.get("issued_date")]
    if dates and ohlcv:
        inp = inputs if inputs is not None else load_inputs(min(dates), max(dates),
                                                         fetch=fetch_pr_zips if source == "live" else None)
        for r in need:
            d, t = r.get("issued_date"), r.get("ticker")
            if not d or not t or ohlcv.get(t) is None:
                continue
            cl = inp["clusters"]
            res = PG.grade_signal(
                t, d, ohlcv.get(t), entry=r.get("card_entry"), stop=r.get("stop"),
                bm_rows=inp["bm"].get(t), bm_covered=bm_covered(d, inp["bm_days"]),
                surv_flag=surv_flag(inp["record"], inp["asm"], t, d), cluster=cl.of(t, d),
                open_clusters=[cl.of(o["ticker"], d) for o in open_at(rows, d, exclude_id=r["id"])],
                constituents=inp["constituents"])
            r.update(PG.to_fields(res, inp["table"], source))
            report.append({"id": r["id"], "grade": res["grade"], "score": res["score"], "missing": res["missing"]})
    for r in rows:
        for k in FIELDS:
            r.setdefault(k, None)
    return report


def load_inputs(start: str, end: str, fetch=None) -> dict:
    """Every non-price input, each fail-soft. fetch: passed to load_bm (the live scan fetches missing PR zips from
    the archive host, owner 2026-12-06: F4 from the #266 bm feed)."""
    def _try(f, default):
        try:
            return f()
        except Exception as exc:  # noqa: BLE001 - one missing input costs its factor, never the scan
            print(f"::warning::shadow grade: input unavailable ({type(exc).__name__}: {exc})", flush=True)
            return default
    from nq.data.surveillance import load_record
    bm, days = _try(lambda: load_bm(pd.Timestamp(start) - pd.Timedelta(days=PG.EVENT_LOOKBACK_DAYS), end, fetch=fetch), ({}, set()))
    return {"bm": bm, "bm_days": days, "record": _try(load_record, None), "asm": _try(load_asm, None),
            "clusters": _try(load_clusters, Clusters(None)), "constituents": _try(load_constituents, None),
            "table": _try(load_table, None)}
