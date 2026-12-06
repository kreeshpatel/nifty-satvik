"""Pre-trade grade (IDEA-27, Build track item 5). SHADOW ONLY, displayed nowhere, and nothing live reads it.
UNINFORMATIVE IN BACKTEST (Brier 0.2494 vs base 0.2518); computed silently as a forward check (owner 2026-12-06).

Spec: diagnostics/research/2026-12_pretrade_grade/METHOD.md (committed before any outcome was read). Seven factors,
each scored 0/1/2 (2 = the favourable, lower-risk side; 1 also means "unknown"), equal weights, summed 0-14 and
mapped to a grade:

    F1 ext            extension over the 44-week SMA, percentile against the stock's own prior 52 weeks
    F2 gap_through    sessions in the last 252 whose open gapped through the prior ISO week's low
    F3 liquidity      the live-sizing position (nq.risk.sizing, Rs 10L, heat and liquidity caps off) / median
                      20-session traded value
    F4 event          a board meeting (results or other) intimated by the signal date, dated inside the buy window
    F5 crash          lower-circuit locks in the last 252 sessions, and a long-term ASM / GSM flag in force
    F6 cluster        open names of the same book in the candidate's point-in-time peer cluster
    F7 index_overlap  the name is in the Nifty Midcap150 Momentum 50 list [assumed current constituents]

Grade: A 11-14, B 9-10, C 7-8, D 0-6.

Pure functions: no I/O, no clock, no globals read at call time. Every price factor truncates its bars at the signal
date first, so data dated after the signal date cannot reach it (tests/test_pretrade_grade.py, no-peek).
"""
from __future__ import annotations

import math
from typing import Iterable, Mapping

import numpy as np
import pandas as pd

from nq.risk import sizing as SZ

FACTORS = ("ext", "gap_through", "liquidity", "event", "crash", "cluster", "index_overlap")
UNKNOWN = 1
GRADE_BANDS = (("A", 11), ("B", 9), ("C", 7), ("D", 0))      # (grade, minimum score)

# cut-offs, METHOD.md section 3 (fixed a priori; never refitted)
EXT_REF_WEEKS, EXT_MIN_REF, EXT_LO, EXT_HI = 52, 26, 1.0 / 3.0, 2.0 / 3.0
SESSIONS_252, MIN_SESSIONS = 252, 126
GAP_GOOD_MAX, GAP_MID_MAX = 1, 4                 # count <= 1 -> 2; 2..4 -> 1; >= 5 -> 0
LIQ_GOOD, LIQ_BAD = 0.001, 0.005                 # ratio < 0.1% -> 2; < 0.5% -> 1; else 0
MTV_SESSIONS = 20
EQUITY = 1_000_000.0                             # call_metrics.EQ0, the shadow-sizing base
MAX_RISK_PCT = 0.10                              # card stop = max(week low, entry x (1 - 10%))
LOCK_TOL, LOCK_MIN_DROP = 1e-6, 0.019
EVENT_LOOKBACK_DAYS, BUY_WINDOW_DAYS = 90, 7
SMA_WEEKS, ATR_WEEKS = 44, 13

NO_LIQ_NO_HEAT = SZ.SizingParams(heat_cap_pct=math.inf)


# ─────────────────────────────────────────────────────────────────────────────────────────── bars
def upto(df: pd.DataFrame | None, d) -> pd.DataFrame | None:
    """The bars dated on or before d (the signal date). Everything below reads only this."""
    if df is None or not len(df):
        return None
    idx = pd.DatetimeIndex(df.index).normalize()
    out = df.loc[np.asarray(idx <= pd.Timestamp(d).normalize())]
    return out if len(out) else None


def _iso_key(idx) -> np.ndarray:
    iso = pd.DatetimeIndex(idx).normalize().isocalendar()
    return iso["year"].to_numpy(dtype=np.int64) * 100 + iso["week"].to_numpy(dtype=np.int64)


def weekly(df: pd.DataFrame) -> pd.DataFrame:
    """ISO-week bars: c = last daily close, h = max high, l = min low. Index = year*100+week, ascending."""
    k = _iso_key(df.index)
    g = pd.DataFrame({"k": k, "h": df["High"].to_numpy(float), "l": df["Low"].to_numpy(float),
                      "c": df["Close"].to_numpy(float)})
    return g.groupby("k", sort=True).agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))


def weekly_atr13(df: pd.DataFrame | None, d) -> float | None:
    """Weekly true-range ATR(13) over the 13 completed ISO weeks ending with the signal week (the
    call_metrics.weekly_atr13_at definition, evaluated for the week after the signal)."""
    x = upto(df, d)
    if x is None:
        return None
    w = weekly(x)
    pc = w["c"].shift(1)
    tr = np.maximum(w["h"] - w["l"], np.maximum((w["h"] - pc).abs(), (w["l"] - pc).abs()))
    a = tr.rolling(ATR_WEEKS).mean()
    v = a.iloc[-1] if len(a) else float("nan")
    return float(v) if np.isfinite(v) else None


def card_geometry(df: pd.DataFrame | None, d) -> tuple[float, float] | None:
    """(entry, stop) as run_bhanushali_cron builds the card at the signal date: band = the signal week's low..high,
    entry = the signal-date close if strictly inside the band else the band midpoint, stop = max(low, 0.9 x entry)."""
    x = upto(df, d)
    if x is None:
        return None
    k = _iso_key(x.index)
    wk = x.loc[k == k[-1]]
    lo, hi, cur = float(wk["Low"].min()), float(wk["High"].max()), float(x["Close"].iloc[-1])
    if not all(np.isfinite([lo, hi, cur])):
        return None
    entry = cur if lo < cur < hi else (lo + hi) / 2.0
    return entry, max(lo, entry * (1.0 - MAX_RISK_PCT))


# ─────────────────────────────────────────────────────────────────────────────────────────── cut-offs
def score_ext(pct: float) -> int:
    return 2 if pct <= EXT_LO else (1 if pct <= EXT_HI else 0)


def score_gap(count: int) -> int:
    return 2 if count <= GAP_GOOD_MAX else (1 if count <= GAP_MID_MAX else 0)


def score_liquidity(ratio: float) -> int:
    return 2 if ratio < LIQ_GOOD else (1 if ratio < LIQ_BAD else 0)


def score_event(results_in_window: bool, other_in_window: bool) -> int:
    return 0 if results_in_window else (1 if other_in_window else 2)


def score_crash(locks: int | None, surv_flag: bool | None) -> int:
    if (locks is not None and locks >= 2) or surv_flag is True:
        return 0
    if locks is None or locks == 1 or surv_flag is None:
        return 1
    return 2


def score_cluster(n_open_same: int) -> int:
    return 2 if n_open_same == 0 else (1 if n_open_same == 1 else 0)


def score_index(in_index: bool) -> int:
    return 0 if in_index else 2


# ─────────────────────────────────────────────────────────────────────────────────────────── factors
def f_ext(df: pd.DataFrame | None, d) -> dict:
    """F1. pct = share of the prior 52 weekly extensions strictly below the signal week's extension."""
    x = upto(df, d)
    if x is None:
        return {"score": UNKNOWN, "known": False}
    w = weekly(x)
    sma = w["c"].rolling(SMA_WEEKS).mean()
    ext = (w["c"] / sma - 1.0).to_numpy(float)
    if len(ext) < 2 or not np.isfinite(ext[-1]):
        return {"score": UNKNOWN, "known": False}
    ref = ext[max(0, len(ext) - 1 - EXT_REF_WEEKS):len(ext) - 1]
    ref = ref[np.isfinite(ref)]
    if len(ref) < EXT_MIN_REF:
        return {"score": UNKNOWN, "known": False, "ext": float(ext[-1])}
    pct = float(np.mean(ref < ext[-1]))
    return {"score": score_ext(pct), "known": True, "ext": float(ext[-1]), "pct": pct, "n_ref": int(len(ref))}


def f_gap_through(df: pd.DataFrame | None, d) -> dict:
    """F2. Count of sessions s in the trailing 252 with Close[s-1] >= Lw(s) and Open[s] < Lw(s), Lw(s) = the low of
    the last completed ISO week before the week of s."""
    x = upto(df, d)
    if x is None:
        return {"score": UNKNOWN, "known": False}
    k = _iso_key(x.index)
    wl = pd.Series(x["Low"].to_numpy(float)).groupby(k).min()
    prev_low = wl.shift(1)                                     # the previous week that has bars
    lw = prev_low.reindex(k).to_numpy(float)
    o = x["Open"].to_numpy(float)
    pc = np.r_[np.nan, x["Close"].to_numpy(float)[:-1]]
    ev = (pc >= lw) & (o < lw)
    n = min(SESSIONS_252, len(x))
    if n < MIN_SESSIONS:
        return {"score": UNKNOWN, "known": False}
    cnt = int(np.nansum(ev[-n:]))
    return {"score": score_gap(cnt), "known": True, "count": cnt, "sessions": int(n)}


def median_traded_value(df: pd.DataFrame | None, d, n: int = MTV_SESSIONS) -> float | None:
    """Median Close x Volume over the n sessions ending on the signal date."""
    x = upto(df, d)
    if x is None or "Volume" not in x.columns:
        return None
    tv = (x["Close"].to_numpy(float) * x["Volume"].to_numpy(float))[-n:]
    tv = tv[np.isfinite(tv)]
    return float(np.median(tv)) if len(tv) >= n else None


def position_inr(entry: float, stop: float, atr13: float | None, equity: float = EQUITY) -> float | None:
    """The live sizing's position without its liquidity cap (the quantity under test) or heat cap:
    floor(min(1% x equity / hybrid R unit, 20% x equity / entry)) shares x entry."""
    if entry is None or stop is None:
        return None
    out = SZ.size({"entry": float(entry), "stop": float(stop), "atr13": atr13},
                  {"equity": equity, "open_risk_inr": 0.0},
                  {"price": float(entry), "median_traded_value_20": None}, NO_LIQ_NO_HEAT)
    return float(out["inr"]) if out["shares"] > 0 else None


def f_liquidity(df: pd.DataFrame | None, d, entry: float | None = None, stop: float | None = None) -> dict:
    """F3. ratio = position_inr / MTV20. entry/stop default to the card geometry at d."""
    if entry is None or stop is None:
        g = card_geometry(df, d)
        if g is None:
            return {"score": UNKNOWN, "known": False}
        entry, stop = g
    pos = position_inr(entry, stop, weekly_atr13(df, d))
    mtv = median_traded_value(df, d)
    if pos is None or not mtv or mtv <= 0:
        return {"score": UNKNOWN, "known": False, "position_inr": pos, "mtv20": mtv}
    r = pos / mtv
    return {"score": score_liquidity(r), "known": True, "ratio": r, "position_inr": pos, "mtv20": mtv}


def f_event(bm_rows: Iterable[Mapping] | None, d, covered: bool) -> dict:
    """F4. bm_rows: this symbol's intimations {file_date, bm_date, purpose} (dates as 'YYYY-MM-DD' or Timestamps).
    Only intimations filed on or before d (and within 90 days of it) count; the meeting must fall in (d, d + 7]."""
    if not covered:
        return {"score": UNKNOWN, "known": False}
    d0 = pd.Timestamp(d).normalize()
    lo, hi = d0 - pd.Timedelta(days=EVENT_LOOKBACK_DAYS), d0 + pd.Timedelta(days=BUY_WINDOW_DAYS)
    res = other = False
    for r in bm_rows or ():
        f, m = pd.Timestamp(r["file_date"]).normalize(), pd.Timestamp(r["bm_date"]).normalize()
        if lo <= f <= d0 and d0 < m <= hi:
            if "result" in str(r.get("purpose", "")).lower():
                res = True
            else:
                other = True
    return {"score": score_event(res, other), "known": True, "results_in_window": res, "other_in_window": other}


def lower_locks(df: pd.DataFrame | None, d) -> int | None:
    """Lower-circuit locks in the trailing 252 sessions: High == Low == Close (rel. tol 1e-6) and
    Close <= prev_close x (1 - 1.9%). None with fewer than 126 sessions."""
    x = upto(df, d)
    if x is None:
        return None
    n = min(SESSIONS_252, len(x))
    if n < MIN_SESSIONS:
        return None
    h, l, c = (x[k].to_numpy(float) for k in ("High", "Low", "Close"))
    pc = np.r_[np.nan, c[:-1]]
    tol = LOCK_TOL * np.abs(c)
    lock = (np.abs(h - l) <= tol) & (np.abs(c - h) <= tol) & (c <= pc * (1.0 - LOCK_MIN_DROP))
    return int(np.nansum(lock[-n:]))


def f_crash(df: pd.DataFrame | None, d, surv_flag: bool | None) -> dict:
    """F5. surv_flag: True = long-term ASM / GSM in force at d; False = covered and not flagged; None = no coverage."""
    locks = lower_locks(df, d)
    return {"score": score_crash(locks, surv_flag), "known": locks is not None and surv_flag is not None, "locks": locks, "surv_flag": surv_flag}


def f_cluster(cluster: int | None, open_clusters: Iterable[int | None]) -> dict:
    """F6. n = open names of the same book in the candidate's cluster (the candidate itself excluded by the caller)."""
    if cluster is None:
        return {"score": UNKNOWN, "known": False}
    n = sum(1 for c in open_clusters if c is not None and int(c) == int(cluster))
    return {"score": score_cluster(n), "known": True, "cluster": int(cluster), "n_open_same": n}


def f_index_overlap(ticker: str | None, constituents: Iterable[str] | None) -> dict:
    """F7. 0 if the name is in the (current) Momentum 50 list, 2 if not. [assumed current constituents]"""
    if not ticker or constituents is None:
        return {"score": UNKNOWN, "known": False}
    inside = str(ticker) in set(constituents)
    return {"score": score_index(inside), "known": True, "in_index": inside}


# ─────────────────────────────────────────────────────────────────────────────────────────── grade
def grade_of(score: int) -> str:
    for g, lo in GRADE_BANDS:
        if score >= lo:
            return g
    return "D"


def combine(factors: Mapping[str, Mapping]) -> dict:
    """{score, grade, scores, missing} from the seven factor results (equal weights)."""
    scores = {k: int(factors[k]["score"]) for k in FACTORS}
    total = int(sum(scores.values()))
    return {"score": total, "grade": grade_of(total), "scores": scores,
            "missing": [k for k in FACTORS if not factors[k].get("known")]}


def p_win(grade: str | None, table: Mapping | None) -> float | None:
    """The frozen fit-window probability for a grade (grade_table.json), None without a table."""
    if not grade or not table:
        return None
    g = (table.get("grades") or {}).get(grade)
    return None if g is None else float(g["p"])


def fit_table(grades: Iterable[str], wins: Iterable[int]) -> dict:
    """p_g = (wins_g + 2 b) / (n_g + 2), b = the overall win rate: a base-rate prior worth two trades."""
    gs, ys = list(grades), [int(y) for y in wins]
    b = float(np.mean(ys)) if ys else float("nan")
    out = {}
    for g, _ in GRADE_BANDS:
        y = [yy for gg, yy in zip(gs, ys) if gg == g]
        out[g] = {"n": len(y), "wins": int(sum(y)), "p": (sum(y) + 2.0 * b) / (len(y) + 2.0)}
    return {"base_rate": b, "n": len(ys), "grades": out}


def brier(p: Iterable[float], y: Iterable[int]) -> float:
    p, y = np.asarray(list(p), float), np.asarray(list(y), float)
    return float(np.mean((p - y) ** 2)) if len(p) else float("nan")


def grade_signal(ticker: str, d, df: pd.DataFrame | None, *, entry: float | None = None, stop: float | None = None,
                 bm_rows=None, bm_covered: bool = False, surv_flag: bool | None = None, cluster: int | None = None,
                 open_clusters: Iterable[int | None] = (), constituents: Iterable[str] | None = None) -> dict:
    """All seven factors and the grade for one signal at date d. Every input must be as known at d."""
    f = {"ext": f_ext(df, d), "gap_through": f_gap_through(df, d), "liquidity": f_liquidity(df, d, entry, stop),
         "event": f_event(bm_rows, d, bm_covered), "crash": f_crash(df, d, surv_flag),
         "cluster": f_cluster(cluster, open_clusters), "index_overlap": f_index_overlap(ticker, constituents)}
    return {**combine(f), "factors": f}


# ─────────────────────────────────────────────────────────────────────────────────────────── owner-only fields
FIELDS = ("shadow_grade", "shadow_p_win", "shadow_grade_score", "shadow_grade_factors", "shadow_grade_missing",
          "shadow_grade_source")
OWNER_ONLY_PREFIXES = ("shadow_grade", "shadow_p_win")


def strip_owner_only(row: Mapping) -> dict:
    """A member's view of a row: every shadow_grade* / shadow_p_win* key removed."""
    return {k: v for k, v in row.items() if not str(k).startswith(OWNER_ONLY_PREFIXES)}


def to_fields(res: Mapping, table: Mapping | None, source: str) -> dict:
    def _r(v):
        return round(v, 6) if isinstance(v, float) and math.isfinite(v) else (None if isinstance(v, float) else v)
    fac = {k: {kk: _r(vv) for kk, vv in res["factors"][k].items()} for k in FACTORS}
    p = p_win(res["grade"], table)
    return {"shadow_grade": res["grade"], "shadow_p_win": None if p is None else round(p, 4),
            "shadow_grade_score": res["score"], "shadow_grade_factors": fac,
            "shadow_grade_missing": list(res["missing"]), "shadow_grade_source": source}
