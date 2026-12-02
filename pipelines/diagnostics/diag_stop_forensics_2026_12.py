"""Stop-loss forensics, 2026-12 — why trades get stopped (MEASUREMENT; no rule, no trial, no screen row).

Method, fixed before any result: diagnostics/research/2026-12_stop_forensics_METHOD.md. Every formula below is
the one the method doc cites by function name.

Datasets
  A  LIVE      results/attribution_ledger.csv (call records) + results/paper_trades_10l.jsonl (Rs 10L book).
  B  BACKTEST  the swing engine via nq.lab.runs.replay on the training window (prices cut 2024-06-30):
               B_unc = uncapped (every Grade-A fill; the powered set), B_cap = the live capped book.
  C  PLACEBO   the stress suite's N2 generator (random entries, swing's own exits), run on the B_unc config,
               seeds 0..N_SEEDS-1. (N4 has every stop disabled, so it contains no stopped trade; see the doc.)

Reproduce:  python pipelines/diagnostics/diag_stop_forensics_2026_12.py --live-ohlcv <live cron ohlcv.pkl>
Outputs:    diagnostics/research/2026-12_stop_forensics/{trades_A,trades_B_unc,trades_B_cap,trades_C}.csv,
            diagnostics/research/2026-12_stop_forensics.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

OUT_DIR = ROOT / "diagnostics" / "research" / "2026-12_stop_forensics"
OUT_JSON = ROOT / "diagnostics" / "research" / "2026-12_stop_forensics.json"
TRI_CSV = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap_150_tri.csv"
CUT = pd.Timestamp("2024-06-30")
LIVE_START = pd.Timestamp("2026-07-01")
N_SEEDS = 10
N_BOOT = 2000
BOOT_SEED = 20261202
FIX_WIN = 20             # fixed post-entry window (sessions) for market/cluster/event features
BETA_WIN, BETA_MIN = 126, 100
ATR_WIN = 63
MIN_STOP_DISTANCE = 0.005  # = run_bhanushali_cron.MIN_STOP_DISTANCE (degenerate-stop guard); R metrics exclude
STOP_REASONS = ("stop", "stop_part")
ANCHOR_CAP_SHARPE, ANCHOR_CAP_DD, ANCHOR_UNC_R = 1.025, -40.1, 650.2

# the test family (fixed before results); see the method doc §4
TEST_FEATURES = [
    "mkt20_beta", "clx20",                                        # 1 market vs stock (fixed window)
    "sig_day_ret", "sig_week_ret", "dist_44d", "zone_pos", "mon_gap",   # 2 entry quality
    "stop_pct", "stop_atr",                                       # 3 stop geometry
    "ev_results20", "ev_ca20", "ev_surv20", "ev_limit20",         # 5 events (fixed window)
    "reg_dd252", "reg_trend_up",                                  # 7 regime at entry
]


# ================================================================================================ inputs
def load_tri() -> pd.Series:
    t = pd.read_csv(TRI_CSV, parse_dates=["date"]).set_index("date")["tri"].sort_index()
    t.index = pd.DatetimeIndex(t.index).normalize()
    return t[~t.index.duplicated(keep="last")]


def load_events() -> dict:
    res = pd.read_parquet(ROOT / "data" / "events_results.parquet", columns=["symbol", "first_tradable_session"])
    res = res.dropna()
    res["d"] = pd.to_datetime(res["first_tradable_session"]).dt.normalize()
    asm = pd.read_parquet(ROOT / "data" / "asm_events.parquet")
    asm["d"] = pd.to_datetime(asm["eff_date"]).dt.normalize()
    bands = pd.read_parquet(ROOT / "data" / "nse_bands" / "band_hitters.parquet", columns=["date", "symbol"])
    bands["d"] = pd.to_datetime(bands["date"]).dt.normalize()
    ca = []
    reg = pd.read_csv(ROOT / "data" / "corporate_actions_demerger_register.csv", comment="#")
    ca += [(r.ticker, r.ex_date) for r in reg.itertuples()]
    dm = pd.read_csv(ROOT / "data" / "corporate_actions_demergers.csv", comment="#", skipinitialspace=True)
    ca += [(str(r.ticker).strip(), str(r.date).strip()) for r in dm.itertuples()]
    ph = pd.read_csv(ROOT / "data" / "corporate_actions_post_harvest.csv", comment="#")
    ca += [(r.symbol, r.ex_date) for r in ph.itertuples()]
    ca = pd.DataFrame(ca, columns=["symbol", "d"])
    ca["d"] = pd.to_datetime(ca["d"], errors="coerce").dt.normalize()
    g = lambda df: {k: np.sort(v["d"].dropna().unique()) for k, v in df.groupby("symbol")}
    asm_by = {k: v.sort_values("d")[["d", "stage"]].to_numpy() for k, v in asm.groupby("symbol")}
    return {"results": g(res), "bands": g(bands), "ca": g(ca.dropna()), "asm": asm_by}


def load_clusters() -> pd.DataFrame:
    c = pd.read_parquet(ROOT / "data" / "peer_clusters.parquet")
    c["month_end"] = pd.to_datetime(c["month_end"]).dt.normalize()
    return c


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.index = pd.DatetimeIndex(df.index).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df[["Open", "High", "Low", "Close"]].astype(float)


# ================================================================================================ features
class Px:
    """Per-ticker daily bars plus an aligned close panel for the peer clusters."""

    def __init__(self, ohlcv: dict):
        self.d = {t: _norm(v) for t, v in ohlcv.items() if v is not None and len(v)}
        self.close = pd.DataFrame({t: v["Close"] for t, v in self.d.items()}).sort_index()


def _pos(idx: pd.DatetimeIndex, d) -> int:
    """index of the first session on/after d (len(idx) if none)."""
    return int(idx.searchsorted(pd.Timestamp(d).normalize(), side="left"))


def beta_at(sr: pd.Series, tri: pd.Series, e: pd.Timestamp) -> float:
    """OLS beta of daily close-to-close returns on Midcap150 TRI returns, the BETA_WIN sessions before entry."""
    w = sr[sr.index < e].iloc[-(BETA_WIN + 1):]
    s = w.pct_change()
    # TRI sampled AS-OF each stock bar, so both returns span the same interval even when one calendar has a session
    # the other lacks (e.g. the 2026-02-01 Sunday Budget session is in the TRI, not in the vendor stock series).
    # Corrected 2026-12-02 after the blind replica (it had used reindex on TRI's own returns).
    m = tri.reindex(w.index, method="ffill").pct_change()
    ok = s.notna() & m.notna()
    if ok.sum() < BETA_MIN:
        return float("nan")
    x, y = m[ok].to_numpy(), s[ok].to_numpy()
    return float(np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1))


def tri_ret(tri: pd.Series, d0: pd.Timestamp, d1: pd.Timestamp) -> float:
    """TRI close at the last session <= d1 over TRI close at the last session <= d0, minus one."""
    a, b = tri[tri.index <= d0], tri[tri.index <= d1]
    if not len(a) or not len(b) or b.index[-1] > tri.index[-1]:
        return float("nan")
    return float(b.iloc[-1] / a.iloc[-1] - 1)


def cluster_peers(cl: pd.DataFrame, t: str, e: pd.Timestamp) -> list:
    """Peers of t in its PIT cluster: the latest month_end strictly before entry, t itself excluded."""
    m = cl[cl["month_end"] < e]
    if not len(m):
        return []
    m = m[m["month_end"] == m["month_end"].max()]
    me = m[m["symbol"] == t]
    if not len(me):
        return []
    return [s for s in m.loc[m["cluster"] == int(me["cluster"].iloc[0]), "symbol"] if s != t]


def peer_ret(px: Px, peers: list, d0: pd.Timestamp, d1: pd.Timestamp) -> float:
    """Equal-weight mean of peers' close(d1)/close(d0)-1 (last session <= each date; peers with both closes)."""
    cols = [p for p in peers if p in px.close.columns]
    if not cols:
        return float("nan")
    c = px.close[cols]
    a, b = c[c.index <= d0], c[c.index <= d1]
    if not len(a) or not len(b):
        return float("nan")
    r = (b.iloc[-1] / a.iloc[-1] - 1).replace([np.inf, -np.inf], np.nan).dropna()
    return float(r.mean()) if len(r) else float("nan")


def _in(arr, d0, d1) -> int:
    if arr is None or not len(arr):
        return 0
    a = np.asarray(arr, dtype="datetime64[ns]")
    return int(((a >= np.datetime64(d0)) & (a <= np.datetime64(d1))).any())


def surv_change(asm_rows, d0, d1) -> int:
    """1 if the ASM/GSM stage on any effective date in [d0, d1] differs from the stage in force at d0."""
    if asm_rows is None or not len(asm_rows):
        return 0
    d = asm_rows[:, 0].astype("datetime64[ns]")
    st = asm_rows[:, 1].astype(float)
    before = st[d < np.datetime64(d0)]
    cur = before[-1] if len(before) else 0.0
    w = st[(d >= np.datetime64(d0)) & (d <= np.datetime64(d1))]
    return int(any(x != cur for x in w))


def trade_features(tr: dict, px: Px, tri: pd.Series, ev: dict, cl: pd.DataFrame) -> dict:
    """Every per-trade column of the post-mortem (method doc §3). `tr` carries the trade's own fills."""
    t, e = tr["tkr"], pd.Timestamp(tr["entry_date"]).normalize()
    x = pd.Timestamp(tr["exit_date"]).normalize() if pd.notna(tr.get("exit_date")) else pd.NaT
    entry, stop0 = float(tr["entry"]), float(tr["stop0"])
    risk = entry - stop0
    out = {"stop_pct": risk / entry if entry > 0 else np.nan, "degenerate": bool(risk / entry < MIN_STOP_DISTANCE)}
    df = px.d.get(t)
    if df is None or not len(df):
        return {**out, "px_missing": True}
    idx = df.index
    ie = _pos(idx, e)
    if ie >= len(idx) or ie < 2:
        return {**out, "px_missing": True}
    O, H, Lw, C = (df[c].to_numpy() for c in ("Open", "High", "Low", "Close"))
    # ---- signal week = the ISO week before the entry window's first day (tr['win0'] or the entry date)
    w0 = pd.Timestamp(tr.get("win0") or e).normalize()
    iso = (w0 - pd.Timedelta(days=7)).isocalendar()
    wk = np.array([(d.isocalendar()[0], d.isocalendar()[1]) == (iso[0], iso[1]) for d in idx[max(0, ie - 15):ie]])
    sig_idx = np.arange(max(0, ie - 15), ie)[wk] if len(wk) else np.array([], int)
    if len(sig_idx):
        s_end, s_first = int(sig_idx[-1]), int(sig_idx[0])
        out["sig_day_ret"] = C[s_end] / C[s_end - 1] - 1 if s_end >= 1 else np.nan
        out["sig_week_ret"] = C[s_end] / C[s_first - 1] - 1 if s_first >= 1 else np.nan
        out["dist_44d"] = C[s_end] / C[max(0, s_end - 43):s_end + 1].mean() - 1 if s_end >= 43 else np.nan
        out["mon_gap"] = O[s_end + 1] / C[s_end] - 1 if s_end + 1 < len(idx) else np.nan
        lo = tr.get("zone_lo") if pd.notna(tr.get("zone_lo", np.nan)) else Lw[s_first:s_end + 1].min()
        hi = tr.get("zone_hi") if pd.notna(tr.get("zone_hi", np.nan)) else H[s_first:s_end + 1].max()
    else:
        lo, hi = tr.get("zone_lo", np.nan), tr.get("zone_hi", np.nan)
    if pd.notna(lo) and pd.notna(hi) and hi > lo:
        out["zone_pos"] = (entry - lo) / (hi - lo)
        out["fill_loc"] = "below" if entry <= lo else ("above" if entry >= hi else "inside")
    # ---- stop geometry: daily ATR(63) over the sessions before entry (simple mean of true range)
    if ie > ATR_WIN:
        pc = C[ie - ATR_WIN - 1:ie - 1]
        hh, ll = H[ie - ATR_WIN:ie], Lw[ie - ATR_WIN:ie]
        atr = np.mean(np.maximum(hh - ll, np.maximum(abs(hh - pc), abs(ll - pc))))
        out["atr63_pct"] = atr / entry
        out["stop_atr"] = risk / atr if atr > 0 else np.nan
    # ---- market vs stock
    d_pre = idx[ie - 1]
    beta = beta_at(df["Close"], tri, e)
    out["beta"] = beta
    peers = cluster_peers(cl, t, e)
    out["n_peers"] = len(peers)
    i20 = ie - 1 + FIX_WIN
    if i20 < len(idx):
        d20 = idx[i20]
        m20 = tri_ret(tri, d_pre, d20)
        c20 = peer_ret(px, peers, d_pre, d20)
        out["mkt20"] = m20
        out["mkt20_beta"] = beta * m20 if beta == beta else np.nan
        out["clx20"] = c20 - m20 if c20 == c20 and m20 == m20 else np.nan
        out["stk20"] = C[i20] / C[ie - 1] - 1
    if pd.notna(x):
        ix = _pos(idx, x)
        d_last = idx[min(ix, len(idx)) - 1]                 # the session before the exit fill
        mh = tri_ret(tri, d_pre, d_last)
        ch = peer_ret(px, peers, d_pre, d_last)
        r_trade = float(tr["exit_px"]) / entry - 1
        out.update(r_hold=r_trade, mkt_hold=mh, mkt_hold_beta=beta * mh if beta == beta else np.nan,
                   clu_hold=ch, clx_hold=ch - mh if ch == ch and mh == mh else np.nan,
                   sessions=int(ix - ie))
        mpart = out["mkt_hold_beta"]
        cpart = out["clx_hold"]
        out["idio_hold"] = r_trade - (mpart if mpart == mpart else 0) - (cpart if cpart == cpart else 0)
        if r_trade < 0 and mpart == mpart and cpart == cpart:
            out["share_mkt_cluster"] = float(np.clip((mpart + cpart) / r_trade, 0.0, 1.0))
        # MAE/MFE in R: daily highs/lows from the entry session to the session before the exit fill, + the exit
        if risk > 0 and ix > ie:
            lows = np.append(Lw[ie:ix], float(tr["exit_px"]))
            highs = np.append(H[ie:ix], float(tr["exit_px"]))
            out["mae_r"] = (lows.min() - entry) / risk
            out["mfe_r"] = (highs.max() - entry) / risk
            j = int(np.argmax(Lw[ie:ix] <= stop0)) if (Lw[ie:ix] <= stop0).any() else None
            out["sessions_to_first_pierce"] = j
    # ---- events in the fixed window [entry, entry + FIX_WIN sessions]
    dE = idx[min(ie - 1 + FIX_WIN, len(idx) - 1)]
    sym = t.upper()
    out["ev_results20"] = _in(ev["results"].get(sym), e, dE)
    out["ev_ca20"] = _in(ev["ca"].get(sym), e, dE)
    out["ev_limit20"] = _in(ev["bands"].get(sym), e, dE)
    out["ev_surv20"] = surv_change(ev["asm"].get(sym), e, dE)
    if pd.notna(x):
        out["ev_results_hold"] = _in(ev["results"].get(sym), e, x)
        out["ev_ca_hold"] = _in(ev["ca"].get(sym), e, x)
        out["ev_limit_hold"] = _in(ev["bands"].get(sym), e, x)
        out["ev_surv_hold"] = surv_change(ev["asm"].get(sym), e, x)
    # ---- regime at entry (TRI at the session before entry)
    tt = tri[tri.index < e]
    if len(tt) >= 252:
        out["reg_dd252"] = float(tt.iloc[-1] / tt.iloc[-252:].max() - 1)
        s50, s200 = tt.iloc[-50:].mean(), tt.iloc[-200:].mean()
        up, dn = tt.iloc[-1] > s50 > s200, tt.iloc[-1] < s50 < s200
        out["reg_trend_up"] = int(up)
        out["reg_state"] = "up" if up else ("down" if dn else "mixed")
    # ---- gap-through (stop exits only): R lost beyond the stop level in force at exit
    if tr["reason"] in STOP_REASONS and risk > 0:
        lvl = float(tr.get("stop_exit", stop0))
        out["stop_level_exit"] = lvl
        out["gap_r"] = max(0.0, lvl - float(tr["exit_px"])) / risk
    return out


# ================================================================================================ datasets
def group_of(reason, R) -> str:
    if reason in STOP_REASONS:
        return "S"
    if reason == "eos" or reason is None or (isinstance(reason, float) and np.isnan(reason)):
        return "E"
    return "W" if R > 0 else "O"


def engine_trades(res: dict, P: dict, book: str, seed=None) -> list[dict]:
    """Engine ledger rows -> trade dicts (+ the entry window that filled, and the stop in force at exit)."""
    led = pd.DataFrame(res["ledger"])
    _e = res.get("event_log")
    ev = pd.DataFrame(_e if _e is not None else [])
    last_stop = {}
    if len(ev):
        rat = ev[ev["event_type"] == "stop_ratchet"].sort_values(["event_date", "event_seq"])
        for r in rat.itertuples():
            last_stop[(r.ticker, str(pd.Timestamp(r.entry_date).date()))] = float(r.stop_after)
    out = []
    for r in led.itertuples():
        t, e = r.tkr, pd.Timestamp(r.entry_date).normalize()
        s = P[t]
        dts = pd.DatetimeIndex(s["dates"]).normalize()
        ie = int(dts.searchsorted(e))
        win0, lo, hi = None, np.nan, np.nan
        for e0, wv in s["entry_win"].items():
            if ie in wv[0]:
                win0, lo, hi = dts[e0], wv[1], wv[2]
        out.append({"book": book, "seed": seed, "tkr": t, "entry_date": e, "entry": r.entry, "stop0": r.stop0,
                    "exit_date": r.exit_date, "exit_px": r.exit_px, "reason": r.reason, "R": r.R,
                    "half_date": r.half_date, "held_weeks": r.held_weeks, "win0": win0, "zone_lo": lo, "zone_hi": hi,
                    "stop_exit": last_stop.get((t, str(e.date())), r.stop0),
                    "group": group_of(r.reason, r.R)})
    return out


def live_trades() -> list[dict]:
    a = pd.read_csv(ROOT / "results" / "attribution_ledger.csv")
    a = a[pd.to_datetime(a["bought_date"], errors="coerce") >= LIVE_START]
    pb = [json.loads(l) for l in open(ROOT / "results" / "paper_trades_10l.jsonl", encoding="utf-8")]
    funded = {(p["ticker"], p["entry_date"]) for p in pb if p.get("kind") == "trade"}
    out = []
    for r in a.itertuples():
        if r.state not in ("closed", "open"):
            continue
        closed = r.state == "closed"
        reason = r.exit_reason if closed else "open"
        R = float(r.r_multiple) if closed and pd.notna(r.r_multiple) else np.nan
        out.append({"book": "live_calls", "seed": None, "tkr": r.ticker, "entry_date": pd.Timestamp(r.bought_date),
                    "signal_date": r.signal_date, "entry": float(r.entry_price_filled if pd.notna(r.entry_price_filled)
                                                                  else r.entry),
                    "stop0": float(r.stop), "exit_date": pd.Timestamp(r.close_date) if closed else pd.NaT,
                    "exit_px": float(r.close_price) if closed else np.nan, "reason": reason, "R": R,
                    "win0": pd.Timestamp(r.bought_date), "zone_lo": np.nan, "zone_hi": np.nan,
                    "card_zone_lo": r.buy_zone_low, "card_zone_hi": r.buy_zone_high,
                    "stop_exit": float(r.stop), "ledger_beyond_stop_r": r.beyond_stop_r,
                    "ledger_mae_r": r.mae_r, "ledger_mfe_r": r.mfe_r, "provenance": r.provenance,
                    "funded_10l": (r.ticker, str(r.bought_date)[:10]) in funded,
                    "group": ("S" if reason in STOP_REASONS else ("W" if closed and R > 0 else
                                                                  ("O" if closed else "E")))})
    # Rs 10L book rows not matched to a call record (should be none)
    calls = {(o["tkr"], str(o["entry_date"].date())) for o in out}
    unmatched = [p for p in pb if p.get("kind") == "trade" and (p["ticker"], p["entry_date"]) not in calls]
    return out, pb, unmatched


# ================================================================================================ statistics
def _boot_diff(df: pd.DataFrame, f: str, rng, a="S", b="W") -> np.ndarray:
    """Cluster (entry-week) bootstrap of mean(f | group a) - mean(f | group b)."""
    d = df[df["group"].isin([a, b])][["wk", "group", f]].dropna()
    if d.empty or d["group"].nunique() < 2:
        return np.full(N_BOOT, np.nan)
    wks = d["wk"].unique()
    g = {w: x for w, x in d.groupby("wk")}
    sums = {w: (x.loc[x.group == a, f].sum(), (x.group == a).sum(), x.loc[x.group == b, f].sum(),
                (x.group == b).sum()) for w, x in g.items()}
    arr = np.array([sums[w] for w in wks], float)
    out = np.empty(N_BOOT)
    for i in range(N_BOOT):
        k = rng.integers(0, len(wks), len(wks))
        s = arr[k].sum(0)
        out[i] = (s[0] / s[1] if s[1] else np.nan) - (s[2] / s[3] if s[3] else np.nan)
    return out


def _p(boot: np.ndarray) -> float:
    b = boot[~np.isnan(boot)]
    if not len(b):
        return float("nan")
    return float(min(1.0, 2 * min(((b <= 0).sum() + 1) / (len(b) + 1), ((b >= 0).sum() + 1) / (len(b) + 1))))


def holm(ps: dict) -> dict:
    items = sorted(((p, k) for k, p in ps.items() if p == p))
    m, out, run = len(items), {}, 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def comparison_table(B: pd.DataFrame, C: pd.DataFrame) -> dict:
    rng = np.random.default_rng(BOOT_SEED)
    rows, ps = {}, {}
    for f in TEST_FEATURES:
        mB = lambda g: float(B.loc[B.group == g, f].mean())
        mC = lambda g: float(C.loc[C.group == g, f].mean())
        bB = _boot_diff(B, f, rng)
        bC = _boot_diff(C, f, rng)
        did = bB - bC
        d1 = mB("S") - mB("W")
        dd = d1 - (mC("S") - mC("W"))
        bSS = _boot_diff(pd.concat([B[B.group == "S"].assign(group="S"), C[C.group == "S"].assign(group="P")]),
                         f, rng, a="S", b="P")
        rows[f] = {"n_S_B": int(B.loc[B.group == "S", f].notna().sum()),
                   "n_W_B": int(B.loc[B.group == "W", f].notna().sum()),
                   "n_S_C": int(C.loc[C.group == "S", f].notna().sum()),
                   "n_W_C": int(C.loc[C.group == "W", f].notna().sum()),
                   "mean_S_B": mB("S"), "mean_W_B": mB("W"), "mean_S_C": mC("S"), "mean_W_C": mC("W"),
                   "d_SW_B": d1, "ci_SW_B": [float(np.nanpercentile(bB, 2.5)), float(np.nanpercentile(bB, 97.5))],
                   "d_SW_C": mC("S") - mC("W"),
                   "ci_SW_C": [float(np.nanpercentile(bC, 2.5)), float(np.nanpercentile(bC, 97.5))],
                   "did": dd, "ci_did": [float(np.nanpercentile(did, 2.5)), float(np.nanpercentile(did, 97.5))],
                   "d_S_BvC": mB("S") - mC("S"),
                   "ci_S_BvC": [float(np.nanpercentile(bSS, 2.5)), float(np.nanpercentile(bSS, 97.5))],
                   "p_SW_B": _p(bB), "p_did": _p(did)}
        ps[f + "|SW"] = rows[f]["p_SW_B"]
        ps[f + "|did"] = rows[f]["p_did"]
    h = holm(ps)
    for f, r in rows.items():
        r["holm_SW_B"], r["holm_did"] = h.get(f + "|SW"), h.get(f + "|did")
        exc = lambda ci: ci[0] > 0 or ci[1] < 0
        r["candidate"] = bool(exc(r["ci_SW_B"]) and exc(r["ci_did"]) and np.sign(r["d_SW_B"]) == np.sign(r["did"])
                              and (r["holm_SW_B"] or 1) < 0.05 and (r["holm_did"] or 1) < 0.05)
    return {"features": rows, "n_tests": len(ps), "n_features": len(TEST_FEATURES)}


def tercile_table(df: pd.DataFrame, f: str, edges=None) -> dict:
    """Owner hypothesis: terciles of f (edges from B_unc closed trades) vs mean net R and stop rate."""
    d = df[df.group.isin(["S", "W", "O"]) & ~df.degenerate][["wk", f, "R", "group"]].dropna()
    if edges is None:
        edges = list(np.nanquantile(d[f], [1 / 3, 2 / 3]))
    d["terc"] = np.digitize(d[f], edges)
    d["stopped"] = (d.group == "S").astype(float)
    rows = {int(k): {"n": int(len(x)), "mean_R": float(x.R.mean()), "stop_rate": float(x.stopped.mean()),
                     "sum_R": float(x.R.sum())} for k, x in d.groupby("terc")}
    rng = np.random.default_rng(BOOT_SEED + 7)
    agg = d.assign(r1=np.where(d.terc == 0, d.R, 0.0), n1=(d.terc == 0).astype(float),
                   s1=np.where(d.terc == 0, d.stopped, 0.0), r3=np.where(d.terc == 2, d.R, 0.0),
                   n3=(d.terc == 2).astype(float), s3=np.where(d.terc == 2, d.stopped, 0.0))
    arr = agg.groupby("wk")[["r1", "n1", "s1", "r3", "n3", "s3"]].sum().to_numpy()
    bR, bS = [], []
    for _ in range(N_BOOT):
        s = arr[rng.integers(0, len(arr), len(arr))].sum(0)
        bR.append(s[3] / s[4] - s[0] / s[1] if s[1] and s[4] else np.nan)
        bS.append(s[5] / s[4] - s[2] / s[1] if s[1] and s[4] else np.nan)
    return {"edges": [float(e) for e in edges], "terciles": rows,
            "T3_minus_T1_R": rows.get(2, {}).get("mean_R", np.nan) - rows.get(0, {}).get("mean_R", np.nan),
            "ci_R": [float(np.nanpercentile(bR, 2.5)), float(np.nanpercentile(bR, 97.5))], "p_R": _p(np.array(bR)),
            "T3_minus_T1_stop": rows.get(2, {}).get("stop_rate", np.nan) - rows.get(0, {}).get("stop_rate", np.nan),
            "ci_stop": [float(np.nanpercentile(bS, 2.5)), float(np.nanpercentile(bS, 97.5))],
            "p_stop": _p(np.array(bS))}


def hindsight_bound(df: pd.DataFrame, f: str, direction: float, edges) -> dict:
    """HINDSIGHT: R removed if every closed trade in the worst tercile of f had not been taken, by entry year."""
    d = df[df.group.isin(["S", "W", "O"]) & ~df.degenerate][[f, "R", "entry_date"]].dropna()
    terc = np.digitize(d[f], edges)
    worst = d[terc == (2 if direction > 0 else 0)]
    by = worst.groupby(pd.to_datetime(worst.entry_date).dt.year)["R"].sum()
    saved = {int(y): float(-v) for y, v in by.items()}
    return {"worst_tercile": "T3" if direction > 0 else "T1", "n_trades": int(len(worst)),
            "R_saved_total": float(-worst.R.sum()), "R_saved_by_year": saved,
            "years_positive": int(sum(v > 0 for v in saved.values())), "years": len(saved)}


def tally(row: dict) -> tuple[str, list]:
    """Dominant cause, rule fixed in the method doc §5 (applied in this order)."""
    flags = []
    if row.get("share_mkt_cluster", np.nan) == row.get("share_mkt_cluster", np.nan) and row["share_mkt_cluster"] > 0.60:
        flags.append("market")
    if row.get("stop_atr", np.nan) == row.get("stop_atr", np.nan) and row["stop_atr"] < 1.0:
        flags.append("stop inside noise")
    if row.get("gap_r", np.nan) == row.get("gap_r", np.nan) and row["gap_r"] > 0.30:
        flags.append("gap")
    return (flags[0] if flags else "stock-specific"), flags


OWNER_JSON = OUT_DIR / "stop_causes_live.json"


def write_owner_table(A_df: pd.DataFrame) -> None:
    """Owner page (display only): every live stopped call record with its dominant cause under the §5 rule."""
    r3 = lambda v: None if v != v else round(float(v), 3)
    rows = []
    for r in A_df[A_df.group == "S"].sort_values(["exit_date", "tkr"]).to_dict("records"):
        notes = [n for n, k in (("results broadcast", "ev_results_hold"), ("corporate action", "ev_ca_hold"),
                                ("surveillance change", "ev_surv_hold"), ("price-limit hit", "ev_limit_hold"))
                 if r.get(k) == 1]
        rows.append({"ticker": r["tkr"], "entry_date": str(pd.Timestamp(r["entry_date"]).date()),
                     "exit_date": str(pd.Timestamp(r["exit_date"]).date()), "exit_reason": r["reason"],
                     "r": r3(r["R"]), "funded_10l": bool(r["funded_10l"]), "cause": r["dominant_cause"],
                     "flags": [f for f in str(r["all_flags"] or "").split(";") if f and f != "nan"],
                     "stock_return": r3(r.get("r_hold")), "market_part": r3(r.get("mkt_hold_beta")),
                     "cluster_part": r3(r.get("clx_hold")), "share_market_cluster": r3(r.get("share_mkt_cluster")),
                     "stop_atr": r3(r.get("stop_atr")), "gap_r": r3(r.get("gap_r")),
                     "sessions": None if r.get("sessions") != r.get("sessions") else int(r["sessions"]),
                     "other_stops_same_week": None if r.get("n_same_week") != r.get("n_same_week")
                     else int(r["n_same_week"]), "notes": notes})
    tally = pd.Series([x["cause"] for x in rows]).value_counts().to_dict()
    OWNER_JSON.write_text(json.dumps({
        "title": "Why each stop happened", "owner_only": True, "display_only": True,
        "source": "diagnostics/research/2026-12_stop_forensics.md",
        "rule": ("first that fires: market (market + cluster explain > 60% of the loss) -> stop inside noise "
                 "(stop < 1 x ATR63) -> gap (gap-through > 0.3R) -> stock-specific"),
        "caveat": "Measurement only. No rule change follows from this table.",
        "tally": tally, "rows": rows}, indent=1), encoding="utf-8")


# ================================================================================================ main
def concentration(df: pd.DataFrame, cl: pd.DataFrame) -> pd.DataFrame:
    """For each stopped trade: other stops in the same book (same seed) with an exit in the same ISO week,
    and how many of those share its PIT cluster."""
    df = df.copy()
    s = df[df.group == "S"].copy()
    s["xwk"] = pd.to_datetime(s.exit_date).dt.isocalendar().year * 100 + pd.to_datetime(s.exit_date).dt.isocalendar().week
    cmap = {}
    for r in s.itertuples():
        m = cl[cl.month_end < pd.Timestamp(r.entry_date)]
        if len(m):
            m = m[m.month_end == m.month_end.max()]
            c = m.loc[m.symbol == r.tkr, "cluster"]
            cmap[r.Index] = int(c.iloc[0]) if len(c) else None
    s["cl"] = pd.Series(cmap)
    key = ["book", "seed", "xwk"]
    s["seed"] = s["seed"].fillna(-1)
    s["n_same_week"] = s.groupby(key)["tkr"].transform("count") - 1
    s["n_same_week_cluster"] = s.groupby(key + ["cl"])["tkr"].transform("count").fillna(1) - 1
    df.loc[s.index, "n_same_week"] = s["n_same_week"]
    df.loc[s.index, "n_same_week_cluster"] = s["n_same_week_cluster"]
    df.loc[s.index, "cluster_id"] = s["cl"]
    return df


def build(trades: list[dict], px: Px, tri, ev, cl) -> pd.DataFrame:
    rows = []
    for tr in trades:
        f = trade_features(tr, px, tri, ev, cl)
        rows.append({**{k: v for k, v in tr.items()}, **f})
    df = pd.DataFrame(rows)
    e = pd.to_datetime(df.entry_date)
    df["wk"] = e.dt.isocalendar().year * 100 + e.dt.isocalendar().week
    df["degenerate"] = df["degenerate"].fillna(False).astype(bool)
    return concentration(df, cl)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True, help="the live cron's ohlcv.pkl (dict ticker -> OHLCV)")
    ap.add_argument("--seeds", type=int, default=N_SEEDS)
    ap.add_argument("--reuse-replay", action="store_true", help="read lab_cache (already verified equal to a fresh run)")
    a = ap.parse_args()
    t0 = time.time()
    from nq.lab import ensemble as E
    from nq.lab import runs as L
    import explore_stress_suite as SS

    R94 = L._engine()[0]
    # ---- anchors (rule 4): fresh replays, compared to the committed cache
    fresh = not a.reuse_replay
    cap = L.replay({}, use_cache=not fresh)
    unc = L.replay({"uncapped": True}, use_cache=not fresh)
    for res, h in ((cap, "4009e76e"), (unc, "837c4624")):
        cached = pd.read_pickle(next((ROOT / "lab_cache").glob(h + "*.pkl")))
        if not pd.DataFrame(cached["ledger"]).equals(pd.DataFrame(res["ledger"])):
            raise SystemExit(f"fresh replay ledger differs from lab_cache {h}: stop")
    lu = pd.DataFrame(unc["ledger"])
    filt = lu[(lu.entry - lu.stop0) / lu.entry >= MIN_STOP_DISTANCE]
    anchors = {"cap_sharpe": round(cap["sharpe"], 3), "cap_maxdd_pct": round(cap["maxdd"] * 100, 1)
               if abs(cap["maxdd"]) < 1 else round(cap["maxdd"], 1),
               "unc_total_R_filtered_marked_at_cut": round(float(filt.R.sum()), 1),
               "unc_total_R_unfiltered": round(float(lu.R.sum()), 2),
               "cap_n_trades": int(len(cap["ledger"])), "unc_n_trades": int(len(lu))}
    print("anchors", anchors, flush=True)
    if (anchors["cap_sharpe"] != ANCHOR_CAP_SHARPE or anchors["cap_maxdd_pct"] != ANCHOR_CAP_DD
            or anchors["unc_total_R_filtered_marked_at_cut"] != ANCHOR_UNC_R):
        raise SystemExit("anchor mismatch: stop")

    ctx = E.prepare_context()
    if max(pd.Timestamp(s["dates"][-1]) for s in ctx.P.values()) > CUT:
        raise SystemExit("holdout guard: a bar past 2024-06-30 reached the panel")
    B_unc = engine_trades(unc, ctx.P, "B_unc")
    B_cap = engine_trades(cap, ctx.P, "B_cap")

    # ---- placebo: N2 entries on the B_unc config, seeds 0..n-1 (cost jitter off, start = MIN_START)
    ctl = SS.SwingControls(ctx)
    kw = L.engine_kwargs({"uncapped": True})
    C = []
    pcache = ROOT / ".cache" / "stop_forensics"
    pcache.mkdir(parents=True, exist_ok=True)
    for k in range(a.seeds):
        P2, n_sig = ctl.build("N2", k)
        f = pcache / f"n2_unc_seed{k}.pkl"
        if f.exists():
            led, evl = pd.read_pickle(f)
        else:
            led, evl = [], []
            R94.backtest(P2, ctx.mem, ledger=led, a_grade=R94.grade_a_entries(P2), **kw,
                         demerger_events=ctx.events, event_log=evl)
            pd.to_pickle((led, evl), f)
        C += engine_trades({"ledger": led, "event_log": evl}, P2, "C_N2", seed=k)
        print("placebo seed", k, len(led), round(time.time() - t0), flush=True)

    # ---- prices
    univ = L.cut_universe(L._engine()[3]())
    px_bt = Px(univ)
    live_raw = pd.read_pickle(a.live_ohlcv)
    px_live = Px(live_raw)
    tri, ev, cl = load_tri(), load_events(), load_clusters()

    A, pb, unmatched = live_trades()
    dfs = {"A": build(A, px_live, tri, ev, cl), "B_unc": build(B_unc, px_bt, tri, ev, cl),
           "B_cap": build(B_cap, px_bt, tri, ev, cl), "C": build(C, px_bt, tri, ev, cl)}
    for k, d in dfs.items():
        if k != "A" and pd.to_datetime(d.exit_date).max() > CUT:
            raise SystemExit("holdout guard: an exit past the cut")
    # a live stop's dominant cause
    A_df = dfs["A"]
    causes = [tally(r) for r in A_df.to_dict("records")]
    A_df["dominant_cause"] = [c[0] if g == "S" else None for c, g in zip(causes, A_df.group)]
    A_df["all_flags"] = [";".join(c[1]) if g == "S" else None for c, g in zip(causes, A_df.group)]
    for k in ("B_unc", "B_cap", "C"):
        cc = [tally(r) for r in dfs[k].to_dict("records")]
        dfs[k]["dominant_cause"] = [c[0] if g == "S" else None for c, g in zip(cc, dfs[k].group)]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for k, d in dfs.items():
        d.to_csv(OUT_DIR / (f"trades_{k}.csv.gz" if k == "C" else f"trades_{k}.csv"), index=False)
    write_owner_table(A_df)

    Bt = dfs["B_unc"][~dfs["B_unc"].degenerate]
    Ct = dfs["C"][~dfs["C"].degenerate]
    comp = comparison_table(Bt, Ct)
    edges = {f: list(np.nanquantile(Bt[Bt.group.isin(["S", "W", "O"])][f].dropna(), [1 / 3, 2 / 3]))
             for f in TEST_FEATURES}
    owner = {f: {"B_unc": tercile_table(Bt, f, edges[f]), "C": tercile_table(Ct, f, edges[f]),
                 "B_cap": tercile_table(dfs["B_cap"][~dfs["B_cap"].degenerate], f, edges[f])}
             for f in ("sig_day_ret", "sig_week_ret")}
    owner_ps = {f"{f}|{m}": owner[f]["B_unc"]["p_" + m] for f in owner for m in ("R", "stop")}
    owner_holm = holm(owner_ps)
    bounds = {}
    for f, r in comp["features"].items():
        if r["candidate"] or f in ("sig_day_ret", "sig_week_ret"):
            bounds[f] = {"B_unc": hindsight_bound(Bt, f, r["d_SW_B"], edges[f]),
                         "C": hindsight_bound(Ct, f, r["d_SW_B"], edges[f]),
                         "is_candidate": r["candidate"]}

    def desc(d: pd.DataFrame) -> dict:
        cols = TEST_FEATURES + ["gap_r", "sessions", "mae_r", "mfe_r", "share_mkt_cluster", "n_same_week",
                                "n_same_week_cluster", "beta", "atr63_pct"]
        o = {}
        for g in ("S", "W", "O", "E"):
            x = d[d.group == g]
            o[g] = {"n": int(len(x)), **{c: (float(x[c].median()) if c in x and x[c].notna().any() else None)
                                         for c in cols}}
        return o

    tally_live = A_df[A_df.group == "S"]["dominant_cause"].value_counts().to_dict()
    tally_live_funded = A_df[(A_df.group == "S") & A_df.funded_10l]["dominant_cause"].value_counts().to_dict()
    tally_bt = {k: dfs[k][dfs[k].group == "S"]["dominant_cause"].value_counts(normalize=True).round(4).to_dict()
                for k in ("B_unc", "B_cap", "C")}
    flags_live = {f: int(A_df["all_flags"].fillna("").str.contains(f).sum())
                  for f in ("market", "stop inside noise", "gap")}
    live_sha = hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()
    out = {
        "study": "2026-12 stop forensics", "class": "MEASUREMENT", "anchors": anchors,
        "inputs": {"live_ohlcv": str(a.live_ohlcv), "live_ohlcv_sha256": live_sha,
                   "live_ohlcv_last_bar": str(max(v.index.max() for v in live_raw.values()).date()),
                   "tri_last": str(tri.index.max().date()), "placebo_seeds": a.seeds,
                   "cap_config_hash": cap["config_hash"], "unc_config_hash": unc["config_hash"]},
        "counts": {k: {**d.group.value_counts().to_dict(), "degenerate": int(d.degenerate.sum()),
                       "px_missing": int(d.get("px_missing", pd.Series(dtype=bool)).fillna(False).sum())}
                   for k, d in dfs.items()},
        "live_10l_rows": len(pb), "live_10l_unmatched": [p["trade_id"] for p in unmatched],
        "comparison": comp, "owner_hypothesis": owner, "owner_hypothesis_holm": owner_holm,
        "hindsight_bounds": bounds, "describe": {k: desc(d) for k, d in dfs.items()},
        "tally_live": tally_live, "tally_live_funded": tally_live_funded, "tally_live_flags": flags_live,
        "tally_share_backtest": tally_bt, "seconds": round(time.time() - t0, 1),
    }
    OUT_JSON.write_text(json.dumps(out, indent=1, default=lambda o: None if o != o else str(o)), encoding="utf-8")
    print("wrote", OUT_JSON, round(time.time() - t0), "s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
