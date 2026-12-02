"""Sizing gap, cluster concentration and active share, 2026-12 (MEASUREMENT; no rule, no trial, no screen row).

Method, fixed before any result: diagnostics/research/2026-12_sizing_cluster_METHOD.md.

The engine file is NOT edited. As in the stress suite, a source-patched copy is registered in its place with three
hooks that are all OFF by default (`_SZ` neutral); the script asserts that the neutral copy reproduces the committed
lab_cache replays exactly before any patched run.

  hook 1  sizing:   hybrid R (R_unit = max(entry - stop, weekly ATR13)) and a risk budget B; 5% ADV20 cap
  hook 2  cluster:  skip a fill while its PIT peer cluster already holds `cl_cap` positions
  hook 3  assert:   the engine's own over-risk assert reads max(2%, B)

Reproduce:
  python pipelines/diagnostics/diag_sizing_cluster_2026_12.py runs     # engine runs (parallel), cached
  python pipelines/diagnostics/diag_sizing_cluster_2026_12.py report --live-ohlcv <live cron ohlcv.pkl>
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import sys
import time
import types
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

CACHE = ROOT / ".cache" / "sizing_cluster"
OUT_DIR = ROOT / "diagnostics" / "research" / "2026-12_sizing_cluster"
OUT_JSON = ROOT / "diagnostics" / "research" / "2026-12_sizing_cluster.json"
TRI_CSV = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap_150_tri.csv"
CUT = pd.Timestamp("2024-06-30")
WIN = ("2019-03-01", "2024-06-28")         # reporting window: continuous slice (the stress suite's SW_WIN)
N_PATHS = 20
ATR_W = 13                                 # weekly true-range ATR length for hybrid R
ADV_CAP = 0.05                             # shares <= 5% of 20-day rupee ADV / entry
B_CLUSTER_CAP = 2                          # the cluster cap inside config (b) (middle of the step-2 grid)
MIN_STOP_DISTANCE = 0.005
NEUTRAL = {"mode": "live", "B": None, "adv_cap": None, "cl_cap": None}
STOP_REASONS = ("stop", "stop_part")
LIVE_START = pd.Timestamp("2026-07-01")

# config name -> (book, hooks).  B is filled in after calibration.
CONFIGS = {
    "cap_a":      ("cap", {}),
    "cap_b":      ("cap", {"mode": "hybrid", "adv_cap": ADV_CAP, "cl_cap": B_CLUSTER_CAP}),
    "cap_b_nocl": ("cap", {"mode": "hybrid", "adv_cap": ADV_CAP}),
    "cap_a_cl1":  ("cap", {"cl_cap": 1}),
    "cap_a_cl2":  ("cap", {"cl_cap": 2}),
    "cap_a_cl3":  ("cap", {"cl_cap": 3}),
    "unc_a":      ("unc", {}),
    "unc_b":      ("unc", {"mode": "hybrid", "adv_cap": ADV_CAP}),
    # sizing run 2 (owner option 2, 2026-12-02; ADDED AFTER FIRST LOOK): FIXED budget, hybrid R, 20% cap, 5% ADV,
    # no cluster cap. Method: diagnostics/research/2026-12_index_sleeve_METHOD.md section 1.
    "cap_bf100":  ("cap", {"mode": "hybrid", "B": 0.0100, "adv_cap": ADV_CAP}),
    "cap_bf125":  ("cap", {"mode": "hybrid", "B": 0.0125, "adv_cap": ADV_CAP}),
    "cap_bf150":  ("cap", {"mode": "hybrid", "B": 0.0150, "adv_cap": ADV_CAP}),
}


# ================================================================================================ patched engine
def install_engine():
    src_path = ROOT / "scripts" / "run_bhanushali_weekly_rank.py"
    src = src_path.read_text(encoding="utf-8")
    reps = [
        # hook 1: sizing
        ("            if en > st:\n                sh = sizing_eq * _risk / (en - st)\n",
         "            if en > st:\n"
         "                if _SZ['mode'] == 'hybrid':\n"
         "                    _ru = max(en - st, float(_SZ['atr13'][t][i]) if _SZ['atr13'][t][i] == _SZ['atr13'][t][i] else 0.0)\n"
         "                    sh = sizing_eq * _SZ['B'] / _ru\n"
         "                else:\n"
         "                    sh = sizing_eq * _risk / (en - st)\n"
         "                if _SZ['adv_cap'] is not None and en > 0 and s['adv20'][i] == s['adv20'][i] and s['adv20'][i] > 0:\n"
         "                    sh = min(sh, _SZ['adv_cap'] * s['adv20'][i] / en)\n"),
        # hook 2: cluster cap, before any sizing of the candidate
        ("        for rk, t, i, opn in sorted(cands, key=_key):\n            o_ = orders.get(t)\n"
         "            if o_ is None or t in op:\n                continue\n",
         "        for rk, t, i, opn in sorted(cands, key=_key):\n            o_ = orders.get(t)\n"
         "            if o_ is None or t in op:\n                continue\n"
         "            if _SZ['cl_cap'] is not None:\n"
         "                _c = _SZ['cluster_of'](t, d)\n"
         "                if _c is not None and sum(1 for _u in op if _SZ['cluster_of'](_u, d) == _c) >= _SZ['cl_cap']:\n"
         "                    _SZ['cl_skips'] = _SZ.get('cl_skips', 0) + 1\n"
         "                    continue\n"),
        # hook 3: the over-risk assert reads max(2%, B)
        ('                        assert rp <= _risk * 100 + 0.02, f"sizing over cap {rp:.3f}"\n',
         '                        assert rp <= max(_risk, _SZ.get("B") or 0.0) * 100 + 0.02, f"sizing over cap {rp:.3f}"\n'),
    ]
    for a, b in reps:
        assert src.count(a) == 1, f"patch anchor moved: {a[:70]!r}"
        src = src.replace(a, b)
    mod = types.ModuleType("run_bhanushali_weekly_rank")
    mod.__file__ = str(src_path)
    mod._SZ = dict(NEUTRAL)
    sys.modules["run_bhanushali_weekly_rank"] = mod
    exec(compile(src, str(src_path), "exec"), mod.__dict__)
    return mod


# ================================================================================================ PIT inputs
def weekly_atr13(s: dict) -> np.ndarray:
    """Per daily index i: weekly true-range ATR(13) over completed ISO weeks strictly before the week of bar i
    (the signal week is the last completed week before an entry week), in price units. NaN until 13 weeks."""
    dts = pd.DatetimeIndex(s["dates"]).normalize()
    iso = dts.isocalendar()
    key = (iso["year"].to_numpy() * 100 + iso["week"].to_numpy())
    df = pd.DataFrame({"k": key, "h": s["h"], "l": s["l"], "c": s["c"]})
    w = df.groupby("k", sort=True).agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    pc = w["c"].shift(1)
    tr = np.maximum(w["h"] - w["l"], np.maximum((w["h"] - pc).abs(), (w["l"] - pc).abs()))
    atr = tr.rolling(ATR_W).mean()
    prev = atr.shift(1)                                   # value as of the end of the PREVIOUS week
    return prev.reindex(key).to_numpy(dtype=float)


class Clusters:
    """PIT peer cluster: the latest month_end strictly before the date."""

    def __init__(self):
        c = pd.read_parquet(ROOT / "data" / "peer_clusters.parquet")
        c["month_end"] = pd.to_datetime(c["month_end"]).dt.normalize()
        self.me = np.sort(c["month_end"].unique())
        self.by = {m: dict(zip(g["symbol"], g["cluster"].astype(int))) for m, g in c.groupby("month_end")}
        self._cache = {}

    def of(self, t, d):
        d = np.datetime64(pd.Timestamp(d).normalize())
        j = int(np.searchsorted(self.me, d, side="left")) - 1
        if j < 0:
            return None
        m = self.me[j]
        return self.by[pd.Timestamp(m)].get(t)


# ================================================================================================ runs
_CTX = {}


def _worker_init():
    R94 = install_engine()
    from nq.lab import ensemble as E
    ctx = E.prepare_context()
    R94._SZ["atr13"] = {t: weekly_atr13(s) for t, s in ctx.P.items()}
    cl = Clusters()
    R94._SZ["cluster_of"] = cl.of
    _CTX.update(R94=R94, ctx=ctx, E=E, a_grade=R94.grade_a_entries(ctx.P))


def _run(task: tuple) -> dict:
    name, hooks, path, start, cost_delta, keep_plog = task
    from nq.lab import runs as L
    R94, ctx, E = _CTX["R94"], _CTX["ctx"], _CTX["E"]
    book = CONFIGS[name][0]
    cfg = {**L.normalize_config({"uncapped": book == "unc"}), "start": start}
    kw = L.engine_kwargs(cfg)
    keep = {k: R94._SZ[k] for k in ("atr13", "cluster_of")}
    R94._SZ.clear(); R94._SZ.update({**NEUTRAL, **hooks, **keep, "cl_skips": 0})
    led, plog = [], ([] if keep_plog else None)
    t0 = time.time()
    with E.cost_jitter(float(cost_delta)):
        out = R94.backtest(ctx.P, ctx.mem, ledger=led, a_grade=_CTX["a_grade"], **kw,
                           demerger_events=ctx.events, position_log=plog)
    skips = R94._SZ.get("cl_skips", 0)
    R94._SZ.clear(); R94._SZ.update({**NEUTRAL, **keep})
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    return {"name": name, "path": path, "nav": nav, "ledger": pd.DataFrame(led),
            "plog": pd.DataFrame(plog) if keep_plog else None, "skipped_cash": out.get("skipped_cash"),
            "cl_skips": skips, "seconds": round(time.time() - t0, 1)}


def calibrate_B(led_a: pd.DataFrame, nav_a: pd.Series, atr13: dict, P: dict, book: str) -> dict:
    """B such that the mean designed risk per trade (shares x (entry - stop) / sizing equity), computed on (a)'s
    base-run fills, is the same under (b)'s sizing (hybrid R, 20% notional, 5% ADV) as under (a)'s."""
    EQ0 = 1_000_000.0
    d = led_a.copy()
    d = d[(d.entry - d.stop0) / d.entry >= MIN_STOP_DISTANCE]
    rows = []
    for r in d.itertuples():
        s = P[r.tkr]
        i = int(pd.DatetimeIndex(s["dates"]).normalize().searchsorted(pd.Timestamp(r.entry_date).normalize()))
        dist = r.entry - r.stop0
        u = max(dist, atr13[r.tkr][i] if atr13[r.tkr][i] == atr13[r.tkr][i] else 0.0)
        if book == "unc":
            eq = EQ0
        else:
            x = nav_a[nav_a.index < pd.Timestamp(r.entry_date).normalize()]
            eq = float(x.iloc[-1]) if len(x) else EQ0          # sizing equity = the last close before the fill
        adv = s["adv20"][i]
        adv_frac = (ADV_CAP * adv / r.entry) * dist / eq if adv == adv and adv > 0 else np.inf
        rows.append((dist, u, r.entry, eq, adv_frac))
    a = np.array(rows, float)
    risk_a = np.minimum(0.02, 0.20 * a[:, 0] / a[:, 2])
    target = float(risk_a.mean())

    def mean_b(B):
        return float(np.minimum.reduce([B * a[:, 0] / a[:, 1], 0.20 * a[:, 0] / a[:, 2], a[:, 4]]).mean())

    lo, hi = 1e-4, 0.20
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if mean_b(mid) < target else (lo, mid)
    B = (lo + hi) / 2
    return {"B": B, "target_mean_risk_frac": target, "achieved_on_a_fills": mean_b(B), "n_trades": int(len(a)),
            "rupee_at_10L": B * EQ0, "target_rupee_at_10L": target * EQ0,
            "share_hybrid_binding": float((a[:, 1] > a[:, 0]).mean())}


def cmd_runs(workers: int) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    from nq.lab import ensemble as E
    from nq.lab import runs as L
    draws = E.draw_perturbations(N_PATHS, E.DEFAULT_SEED)
    with ProcessPoolExecutor(max_workers=1, initializer=_worker_init) as ex:
        # stage 1: neutral base runs + anchor (the patched copy, hooks off, must equal lab_cache exactly)
        base = {}
        for name in ("cap_a", "unc_a"):
            f = CACHE / f"{name}__base.pkl"
            if not f.exists():
                pd.to_pickle(ex.submit(_run, (name, {}, "base", L.MIN_START, 0.0, True)).result(), f)
            base[name] = pd.read_pickle(f)
        for name, h in (("cap_a", "4009e76e"), ("unc_a", "837c4624")):
            c = pd.read_pickle(next((ROOT / "lab_cache").glob(h + "*.pkl")))
            if not pd.DataFrame(c["ledger"]).equals(base[name]["ledger"]):
                raise SystemExit(f"anchor: neutral patched engine differs from lab_cache {h}: stop")
        print("anchor ok: neutral patched engine == lab_cache (cap, unc)", flush=True)
        # stage 2: calibrate B on (a)'s base fills
        R94_ctx = ex.submit(_calib_job).result()
    calib = R94_ctx
    (CACHE / "calibration.json").write_text(json.dumps(calib, indent=1))
    print("calibration", calib, flush=True)
    tasks = []
    for name, (book, hooks) in CONFIGS.items():
        hk = dict(hooks)
        if hk.get("mode") == "hybrid" and hk.get("B") is None:
            hk["B"] = calib[book]["B"]
        f = CACHE / f"{name}__base.pkl"
        if not f.exists():
            tasks.append((name, hk, "base", L.MIN_START, 0.0, True))
        for _, d in draws.iterrows():
            if not (CACHE / f"{name}__p{int(d['path'])}.pkl").exists():
                tasks.append((name, hk, int(d["path"]), str(pd.Timestamp(d["start"]).date()), float(d["cost_delta"]), False))
    print("tasks", len(tasks), flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init) as ex:
        for res in ex.map(_run, tasks):
            tag = "base" if res["path"] == "base" else f"p{res['path']}"
            pd.to_pickle(res, CACHE / f"{res['name']}__{tag}.pkl")
            print("done", res["name"], tag, res["seconds"], round(time.time() - t0), flush=True)


def _calib_job() -> dict:
    out = {}
    for name, book in (("cap_a", "cap"), ("unc_a", "unc")):
        r = pd.read_pickle(CACHE / f"{name}__base.pkl")
        out[book] = calibrate_B(r["ledger"], r["nav"], _CTX["R94"]._SZ["atr13"], _CTX["ctx"].P, book)
    return out


# ================================================================================================ metrics
def win(nav: pd.Series) -> pd.Series:
    return nav[(nav.index >= pd.Timestamp(WIN[0])) & (nav.index <= pd.Timestamp(WIN[1]))]


def sharpe(nav: pd.Series, additive: bool) -> float:
    s = win(nav)
    r = (s.diff() / 1_000_000.0).dropna() if additive else s.pct_change().dropna()
    return float(r.mean() / r.std() * np.sqrt(252))


def after_tax_cagr(nav: pd.Series, led: pd.DataFrame, additive: bool) -> float:
    """Compounding book: nq.runner.research.after_tax_curve (calendar-year STCG 20% on net positive realised PnL,
    paid out each year) on the full curve, CAGR over the reporting slice. Additive (uncapped) book: mean yearly
    (P&L - 20% x max(0, that year's realised P&L)) / Rs 10L over the slice."""
    from nq.runner.research import after_tax_curve
    trades = [{"exit_date": str(pd.Timestamp(x).date()), "pnl": float(p)} for x, p in zip(led["exit_date"], led["net_pnl"])
              if pd.notna(x)]
    if additive:
        s = win(nav)
        yrs = (s.index[-1] - s.index[0]).days / 365.25
        tr = pd.DataFrame(trades)
        tr["y"] = pd.to_datetime(tr["exit_date"]).dt.year
        tr = tr[(pd.to_datetime(tr["exit_date"]) >= s.index[0]) & (pd.to_datetime(tr["exit_date"]) <= s.index[-1])]
        tax = sum(0.20 * max(0.0, v) for v in tr.groupby("y")["pnl"].sum())
        return float(((s.iloc[-1] - s.iloc[0]) - tax) / 1_000_000.0 / yrs)
    curve = after_tax_curve({"equity_curve": [{"date": str(d.date()), "equity": float(v)} for d, v in nav.items()],
                             "trades": trades})
    c = pd.Series({pd.Timestamp(e["date"]): e["equity"] for e in curve})
    c = win(c)
    yrs = (c.index[-1] - c.index[0]).days / 365.25
    return float((c.iloc[-1] / c.iloc[0]) ** (1 / yrs) - 1)


def p95_dd(nav: pd.Series, additive: bool, seed: int) -> float:
    """156-week stationary block bootstrap (mean block 8 weeks, 10,000 draws) of W-FRI weekly returns of the slice;
    returns the p95 of the drawdown distribution (explore_blend_drawdown_sizing.boot_dd)."""
    import explore_blend_drawdown_sizing as BD
    s = win(nav)
    wk = s.resample("W-FRI").last().dropna()
    r = (wk.diff() / 1_000_000.0).dropna() if additive else wk.pct_change().dropna()
    dd = BD.boot_dd(r.to_numpy(), 156, 8, seed=seed)
    return float(np.percentile(dd, 95))


def maxdd(nav: pd.Series, additive: bool) -> float:
    s = win(nav)
    if additive:
        eq = 1_000_000.0 + (s - s.iloc[0])
        return float((eq / eq.cummax() - 1).min())
    return float((s / s.cummax() - 1).min())


def year_returns(nav: pd.Series, additive: bool) -> dict:
    s = win(nav)
    out = {}
    for y, g in s.groupby(s.index.year):
        prev = s[s.index < g.index[0]]
        b = prev.iloc[-1] if len(prev) else g.iloc[0]
        out[int(y)] = float((g.iloc[-1] - b) / 1_000_000.0) if additive else float(g.iloc[-1] / b - 1)
    return out


def trade_metrics(res: dict, book: str) -> dict:
    """Base-path trade-level metrics: rupee loss per stopped trade, seat usage, idle cash, F0131."""
    led = res["ledger"].copy()
    pl = res["plog"].copy()
    pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    led = led[(led.entry - led.stop0) / led.entry >= MIN_STOP_DISTANCE]
    led = led[pd.to_datetime(led.entry_date) >= pd.Timestamp(WIN[0])]
    S = led[led.reason.isin(STOP_REASONS)]
    loss = S["net_pnl"]
    nav = res["nav"]

    def eq_before(d):
        x = nav[nav.index < pd.Timestamp(d)]
        return float(x.iloc[-1]) if len(x) else 1_000_000.0
    loss_pct = S.apply(lambda r: r.net_pnl / eq_before(r.entry_date), axis=1) if len(S) else pd.Series(dtype=float)
    # weight at entry: first position-log row for (tkr, entry_date)
    w0 = []
    for r in led.itertuples():
        x = pl[(pl.tkr == r.tkr) & (pl.date == pd.Timestamp(r.entry_date).normalize())]
        if len(x):
            # UNC: the engine's uncapped "equity" is not a capital account (cash goes negative); size off Rs 10L
            # weight and risk at the SIZING equity (the close before the fill) and the fill price — measured at the
            # entry day's close the weight drifts with that day's move (corrected after the blind replica)
            den = 1_000_000.0 if book == "unc" else eq_before(r.entry_date)
            w0.append(((r.entry - r.stop0) / r.entry, float(x.shares.iloc[0] * r.entry / den),
                       float(x.shares.iloc[0] * (r.entry - r.stop0) / den)))
    w0 = np.array(w0) if w0 else np.zeros((0, 3))
    from scipy.stats import spearmanr
    days = pl[(pl.date >= pd.Timestamp(WIN[0])) & (pl.date <= pd.Timestamp(WIN[1]))]
    npos = days.groupby("date")["tkr"].nunique()
    cal = win(nav).index
    npos = npos.reindex(cal).fillna(0)
    inv = (days.groupby("date")["notional"].sum() / days.groupby("date")["equity"].last()).reindex(cal).fillna(0)

    def q(x, p):
        return float(np.percentile(x, p)) if len(x) else None
    return {
        "n_trades": int(len(led)), "n_stopped": int(len(S)),
        "stop_loss_inr": {"mean": float(loss.mean()), "sd": float(loss.std()), "cv": float(loss.std() / abs(loss.mean())),
                          "p5": q(loss, 5), "p25": q(loss, 25), "p50": q(loss, 50), "p75": q(loss, 75), "p95": q(loss, 95),
                          "worst": float(loss.min()), "iqr": q(loss, 75) - q(loss, 25)} if len(S) else None,
        "stop_loss_pct_equity": {"mean": float(loss_pct.mean()), "sd": float(loss_pct.std()), "p5": q(loss_pct, 5),
                                 "p95": q(loss_pct, 95), "worst": float(loss_pct.min())} if len(S) and book == "cap" else None,
        "positions_mean": float(npos.mean()), "positions_median": float(npos.median()),
        "days_at_5plus": float((npos >= 5).mean()),
        "invested_mean": float(inv.mean()) if book == "cap" else None,
        "idle_cash_mean": float(1 - inv.mean()) if book == "cap" else None,
        "skipped_cash": res.get("skipped_cash"), "cluster_skips": res.get("cl_skips"),
        "spearman_stop_vs_weight": float(spearmanr(w0[:, 0], w0[:, 1]).statistic) if len(w0) > 2 else None,
        "spearman_stop_vs_risk": float(spearmanr(w0[:, 0], w0[:, 2]).statistic) if len(w0) > 2 else None,
        "weight_at_entry_median": float(np.median(w0[:, 1])) if len(w0) else None,
        "risk_at_entry_mean": float(np.mean(w0[:, 2])) if len(w0) else None,
        "notional_cap_binding_share": float((w0[:, 1] >= 0.1999).mean()) if len(w0) else None,
    }


def f0131_terciles(res: dict) -> dict:
    """F0131 trade-off, base path: weeks split by the mean stop width of the positions held; mean seats held."""
    pl = res["plog"].copy()
    pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    pl = pl[(pl.date >= pd.Timestamp(WIN[0])) & (pl.date <= pd.Timestamp(WIN[1]))]
    pl["sw"] = (pl["entry"] - pl["stop"]) / pl["entry"]
    fri = pl[pl.date.dt.dayofweek == 4]
    g = fri.groupby("date").agg(sw=("sw", "mean"), n=("tkr", "nunique"), inv=("notional", "sum"), eq=("equity", "last"))
    g["inv"] = g["inv"] / g["eq"]
    if len(g) < 6:
        return {}
    g["t"] = pd.qcut(g["sw"], 3, labels=False, duplicates="drop")
    return {int(k): {"weeks": int(len(x)), "mean_stop_width": float(x.sw.mean()), "mean_positions": float(x.n.mean()),
                     "invested": float(x.inv.mean())} for k, x in g.groupby("t")}


def summarise_paths(name: str, additive: bool) -> dict:
    rows = []
    for k in range(N_PATHS):
        r = pd.read_pickle(CACHE / f"{name}__p{k}.pkl")
        rows.append({"path": k, "sharpe": sharpe(r["nav"], additive), "at_cagr": after_tax_cagr(r["nav"], r["ledger"], additive),
                     "p95dd": p95_dd(r["nav"], additive, seed=20261202 + k), "maxdd": maxdd(r["nav"], additive),
                     "years": year_returns(r["nav"], additive)})
    return {"rows": rows}


def band(x) -> dict:
    x = np.asarray(x, float)
    return {"median": float(np.median(x)), "p5": float(np.percentile(x, 5)), "p95": float(np.percentile(x, 95))}


# ================================================================================================ cluster legs
def cluster_backtest(res: dict, cl: Clusters) -> dict:
    """Capped base path: Friday positions per cluster; weeks with >= 3 in one cluster vs the rest."""
    pl = res["plog"].copy()
    pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    nav = win(res["nav"])
    wk = nav.resample("W-FRI").last().dropna()
    r = wk.pct_change().shift(-1).dropna()             # the return of the week AFTER the Friday snapshot
    # each W-FRI label -> the last session on or before it (a holiday Friday has no position rows; corrected after
    # the blind replica, which found 18 of 279 labels on non-trading Fridays)
    sess = pd.DatetimeIndex(sorted(pl.date.unique()))
    lab = {d: sess[sess <= d].max() for d in wk.index}
    fri = pl[pl.date.isin(set(lab.values()))].copy()
    back = {v: k for k, v in lab.items()}
    fri["date"] = fri["date"].map(back)
    fri["cl"] = [cl.of(t, d) for t, d in zip(fri.tkr, fri.date)]
    mx = fri.groupby(["date", "cl"])["tkr"].nunique().groupby("date").max().reindex(r.index).fillna(0)
    flag = (mx >= 3).astype(bool)
    lr = np.log1p(r)
    peak = wk.cummax().reindex(r.index)
    in_dd = (wk.reindex(r.index) < peak)                          # book below its prior peak at the snapshot
    neg_in_dd = lr.where((lr < 0) & in_dd, 0.0)
    diff = float(r[flag].mean() - r[~flag].mean()) if flag.any() and (~flag).any() else float("nan")
    # stationary block bootstrap (block 8) of the week sequence for the mean difference
    rng = np.random.default_rng(20261203)
    rv, fv, n = r.to_numpy(), flag.to_numpy(), len(r)
    bs = []
    for _ in range(5000):
        idx, j = [], int(rng.integers(n))
        while len(idx) < n:
            idx.append(j)
            j = int(rng.integers(n)) if rng.random() < 1 / 8 else (j + 1) % n
        ii = np.array(idx)
        a, b = rv[ii][fv[ii]], rv[ii][~fv[ii]]
        bs.append(a.mean() - b.mean() if len(a) and len(b) else np.nan)
    by_year = {}
    for y in sorted(set(r.index.year)):
        m = r.index.year == y
        if flag[m].any() and (~flag[m]).any():
            by_year[int(y)] = float(r[m][flag[m]].mean() - r[m][~flag[m]].mean())
    return {"weeks": int(n), "weeks_flagged": int(flag.sum()), "share_flagged": float(flag.mean()),
            "mean_wk_ret_flagged": float(r[flag].mean()) if flag.any() else None,
            "mean_wk_ret_rest": float(r[~flag].mean()), "diff": diff,
            "ci_diff": [float(np.nanpercentile(bs, 2.5)), float(np.nanpercentile(bs, 97.5))],
            "dd_loss_share_flagged": float(neg_in_dd[flag].sum() / neg_in_dd.sum()) if neg_in_dd.sum() else None,
            "diff_by_year": by_year, "max_positions_one_cluster_hist": mx.value_counts().sort_index().to_dict()}


def live_book_weeks(px_live: dict, cl: Clusters) -> pd.DataFrame:
    """The Rs 10L book, one row per (Friday snapshot, position): weight, open rupee risk, cluster."""
    rows = []
    snaps = {}
    for f in sorted(glob.glob(str(ROOT / "results" / "archive" / "*" / "paper_portfolio_weekly.json"))):
        day = Path(f).parent.name[:10]
        snaps[day] = f                                         # a rerun folder of the same day supersedes
    for day, f in sorted(snaps.items()):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        tv = float(d["total_value"])
        for t, p in (d.get("positions") or {}).items():
            mark = float(p.get("current_price") or p["entry_price"])
            stop = float(p.get("atr_stop") or 0)
            sh = float(p["shares"])
            rows.append({"week": day, "tkr": t, "weight": sh * mark / tv, "book_value": tv,
                         "open_risk": max(0.0, sh * (mark - stop)), "cl": cl.of(t, day)})
    return pd.DataFrame(rows)


def call_record_weeks(px_live: dict, cl: Clusters) -> pd.DataFrame:
    """The call record (every bought call), Rs 2L notional each on a Rs 10L base, one row per (Friday, open call)."""
    a = pd.read_csv(ROOT / "results" / "attribution_ledger.csv")
    a = a[pd.to_datetime(a["bought_date"], errors="coerce") >= LIVE_START]
    a = a[a.state.isin(["closed", "open"])]
    fridays = pd.date_range("2026-07-03", "2026-11-27", freq="W-FRI")
    rows = []
    for f in fridays:
        for r in a.itertuples():
            b = pd.Timestamp(r.bought_date)
            x = pd.Timestamp(r.close_date) if r.state == "closed" else pd.Timestamp("2100-01-01")
            if not (b <= f < x):
                continue
            df = px_live.get(r.ticker)
            if df is None:
                continue
            c = df["Close"]
            c.index = pd.DatetimeIndex(c.index).normalize()
            c = c[c.index <= f]
            if not len(c):
                continue
            sh = 200_000.0 / float(r.entry)
            mark = float(c.iloc[-1])
            rows.append({"week": str(f.date()), "tkr": r.ticker, "weight": sh * mark / 1_000_000.0,
                         "open_risk": max(0.0, sh * (mark - float(r.stop))), "book_value": 1_000_000.0,
                         "cl": cl.of(r.ticker, f)})
    return pd.DataFrame(rows)


def heat_summary(w: pd.DataFrame) -> dict:
    if w.empty:
        return {}
    g = w.dropna(subset=["cl"]).groupby(["week", "cl"])
    per = g.agg(n=("tkr", "nunique"), risk=("open_risk", "sum"), bv=("book_value", "last"))
    per["heat"] = per["risk"] / per["bv"]
    wk = per.groupby("week").agg(max_n=("n", "max"), max_heat=("heat", "max"), clusters=("n", "size"))
    tot = w.groupby("week").agg(heat=("open_risk", "sum"), bv=("book_value", "last"), n=("tkr", "nunique"))
    tot["heat"] = tot["heat"] / tot["bv"]
    top = per.reset_index().sort_values("heat", ascending=False).head(5)
    return {"weeks": int(len(wk)), "max_positions_in_one_cluster": {"median": float(wk.max_n.median()), "max": int(wk.max_n.max()),
                                                                   "weeks_ge3": int((wk.max_n >= 3).sum())},
            "max_cluster_heat": {"median": float(wk.max_heat.median()), "max": float(wk.max_heat.max())},
            "book_heat": {"median": float(tot.heat.median()), "max": float(tot.heat.max())},
            "positions_median": float(tot.n.median()),
            "top_cluster_weeks": top[["week", "cl", "n", "heat"]].to_dict("records"),
            "per_week": wk.reset_index().to_dict("records")}


def shared_stops(cl: Clusters) -> dict:
    """Live stopped call records that shared an exit ISO week and a PIT cluster with another stop."""
    a = pd.read_csv(ROOT / "results" / "attribution_ledger.csv")
    a = a[(pd.to_datetime(a["bought_date"], errors="coerce") >= LIVE_START) & a.exit_reason.isin(STOP_REASONS)].copy()
    a["xwk"] = pd.to_datetime(a.close_date).dt.strftime("%G-W%V")
    a["cl"] = [cl.of(t, d) for t, d in zip(a.ticker, a.bought_date)]
    g = a.groupby(["xwk", "cl"])["ticker"].apply(list)
    groups = {f"{k[0]} cluster {int(k[1])}": v for k, v in g.items() if len(v) >= 2 and k[1] == k[1]}
    return {"n_stops": int(len(a)), "n_in_shared_week_cluster": int(sum(len(v) for v in groups.values())),
            "groups": groups, "by_week": a.groupby("xwk")["ticker"].apply(list).to_dict()}


# ================================================================================================ live table
CA_NOTES = {"TECHM": "vendor mark error after the 1:1 bonus (2026-11-30); restatement route open",
            "HEG": "demerger 2026-09-07 left unadjusted in the vendor series",
            "APLAPOLLO": "owner review 2026-11-29: genuine move, not a corporate action"}


def live_r_table(px_live: dict, tri: pd.Series, B_rupee: float, matched_rupee: float) -> list:
    """Every live call (closed; open marked at the last bar): designed R, hybrid R, money R, excess R."""
    a = pd.read_csv(ROOT / "results" / "attribution_ledger.csv")
    a = a[(pd.to_datetime(a["bought_date"], errors="coerce") >= LIVE_START) & a.state.isin(["closed", "open"])]
    pb = {}
    for l in open(ROOT / "results" / "paper_trades_10l.jsonl", encoding="utf-8"):
        j = json.loads(l)
        if j.get("kind") == "trade":
            pb[(j["ticker"], j["entry_date"])] = j
    out = []
    for r in a.itertuples():
        df = px_live.get(r.ticker)
        if df is None:
            continue
        df = df.copy()
        df.index = pd.DatetimeIndex(df.index).normalize()
        s = {"dates": df.index, "h": df["High"].to_numpy(float), "l": df["Low"].to_numpy(float), "c": df["Close"].to_numpy(float)}
        atr = weekly_atr13(s)
        e = pd.Timestamp(r.bought_date)
        i = int(df.index.searchsorted(e))
        if i >= len(df):
            continue
        entry, stop = float(r.entry), float(r.stop)
        dist = entry - stop
        u = max(dist, atr[i] if atr[i] == atr[i] else 0.0)
        closed = r.state == "closed"
        exitp = float(r.close_price) if closed else float(df["Close"].iloc[-1])
        xd = pd.Timestamp(r.close_date) if closed else df.index[-1]
        designed = float(r.r_multiple) if closed and pd.notna(r.r_multiple) else (exitp - entry) / dist
        price_r = (exitp - entry) / dist
        hybrid = designed * dist / u
        f = pb.get((r.ticker, str(r.bought_date)[:10]))
        shares = float(f["shares"]) if f and f.get("shares") else 200_000.0 / entry
        rupee_risk = shares * dist
        money = designed * rupee_risk / B_rupee                 # rupee P&L incl. partial books = R x rupee risk
        money_matched = designed * rupee_risk / matched_rupee   # ADDED AFTER FIRST LOOK: B is degenerate (see report)
        t0 = tri[tri.index < e]
        t1 = tri[tri.index <= xd]
        mret = float(t1.iloc[-1] / t0.iloc[-1] - 1) if len(t0) and len(t1) and xd <= tri.index[-1] else float("nan")
        excess = designed - mret * entry / dist if mret == mret else float("nan")
        out.append({"ticker": r.ticker, "entry_date": str(e.date()), "exit_date": str(xd.date()),
                    "state": r.state, "exit_reason": r.exit_reason if closed else "open (marked)",
                    "funded_10l": f is not None, "stop_pct": dist / entry, "atr13w_pct": u / entry if u == u else None,
                    "designed_r": designed, "price_r": price_r, "hybrid_r": hybrid,
                    # money R against B is dropped: the uncapped B is not identified (any B >= ~4.4% reproduces (a))
                    "money_r_vs_mean_risk": money_matched,
                    "excess_r_price_only": (price_r - mret * entry / dist) if mret == mret else float("nan"), "rupee_risk": rupee_risk, "ca_note": CA_NOTES.get(r.ticker),
                    "excess_r": excess, "midcap150_ret": mret, "shares_basis": "10L book" if f else "Rs 2L notional"})
    return out


# ================================================================================================ active share
class IndexWeights:
    """Nifty Midcap150 Momentum 50 weights at a date, from the published constituent list and the factsheet's
    top-10 weights at `asof`. Names outside the top 10 carry an unknown weight: POINT = the remaining weight split
    equally at `asof`; bounds take 0 or the factsheet's 10th weight. Every weight is drifted from `asof` to the
    date by the name's own price ratio (no rebalance in between is ASSUMED), and POINT is renormalised to 1."""

    def __init__(self, mom_list: Path, top10: dict, asof: str, px: dict):
        self.syms = list(pd.read_csv(mom_list)["Symbol"])
        self.top10 = {k: v / 100.0 for k, v in top10.items()}
        rest = [x for x in self.syms if x not in self.top10]
        self.w_rest = (1.0 - sum(self.top10.values())) / len(rest)
        self.tenth = min(self.top10.values())
        self.asof, self.px = pd.Timestamp(asof), px

    def _p(self, t, d):
        df = self.px.get(t)
        if df is None:
            return None
        c = df["Close"].copy()
        c.index = pd.DatetimeIndex(c.index).normalize()
        c = c[c.index <= pd.Timestamp(d)]
        return float(c.iloc[-1]) if len(c) else None

    def at(self, d) -> dict:
        out = {"point": {}, "lo": {}, "hi": {}}
        for x in self.syms:
            pa, pdd = self._p(x, self.asof), self._p(x, d)
            f = pdd / pa if pa and pdd else 1.0
            if x in self.top10:
                for k in out:
                    out[k][x] = self.top10[x] * f
            else:
                out["point"][x], out["lo"][x], out["hi"][x] = self.w_rest * f, 0.0, self.tenth * f
        tot = sum(out["point"].values())
        out["point"] = {k: v / tot for k, v in out["point"].items()}
        return out


def _as(wb: dict, wi: dict) -> float:
    """Active share = 1 - sum_k min(w_book_k, w_index_k); book weights include cash as a non-index holding."""
    return 1.0 - sum(min(w, wi.get(k, 0.0)) for k, w in wb.items())


def as_series(books: dict, iw: IndexWeights) -> dict:
    rows = []
    for d, wb in sorted(books.items()):
        w = iw.at(d)
        rows.append({"date": str(pd.Timestamp(d).date()), "point": _as(wb, w["point"]),
                     "upper": _as(wb, w["lo"]), "lower": _as(wb, w["hi"]),
                     "overlap_names": sorted(set(wb) & set(iw.syms)), "n_names": len(wb)})
    df = pd.DataFrame(rows)
    slope = float(np.polyfit(np.arange(len(df)), df["point"], 1)[0]) if len(df) > 2 else None
    h = len(df) // 2
    return {"rows": rows, "median_point": float(df.point.median()), "median_upper": float(df.upper.median()),
            "median_lower": float(df.lower.median()), "slope_per_step": slope,
            "first_half_median": float(df.point.iloc[:h].median()) if h else None,
            "second_half_median": float(df.point.iloc[h:].median()) if h else None}


def live_book_weights(cl: Clusters, px: dict) -> dict:
    w = live_book_weeks(px, cl)
    return {pd.Timestamp(d): dict(zip(g.tkr, g.weight)) for d, g in w.groupby("week")}


def book_0001_targets(px: dict, dates: list) -> dict:
    """0001's TARGET book at each date (top 30 mid-band names by its NSE momentum score, equal weight 1/30), built
    as pipelines/lifecycle/update_records.momentum_run builds it, on the live scan cache. Not the paper record."""
    import run_0001_xsec_momentum as M
    from nq.data.membership import load_membership
    from nq.universe import build_universe
    first = min(d.index.min() for d in px.values())
    last = max(d.index.max() for d in px.values())
    p = M.add_signals(build_universe(px, load_membership(), start=str(first.date()), end=str(last.date())))
    b = p[p["ticker"].isin(p.loc[p["size_band"] == M.BAND, "ticker"].unique())].copy()
    b["rank"] = np.where(b["eligible"] & (b["size_band"] == M.BAND) & b["nms"].notna(), b["nms"], np.nan)
    b["date"] = pd.to_datetime(b["date"]).dt.normalize()
    out = {}
    for d in dates:
        dd = b.loc[b["date"] <= pd.Timestamp(d), "date"].max()
        r = b[(b["date"] == dd) & b["rank"].notna()].sort_values("rank", ascending=False).head(M.BOOK["top_n"])
        if len(r):
            out[dd] = {t: 1.0 / M.BOOK["top_n"] for t in r["ticker"]}
    return out


# ================================================================================================ report
def cmd_report(live_ohlcv: str, mom_list: str, factsheet_top10: str, factsheet_asof: str) -> None:
    calib = json.loads((CACHE / "calibration.json").read_text())
    cl = Clusters()
    out = {"calibration": calib, "configs": {}, "paths": {}, "base": {}}
    for name, (book, hooks) in CONFIGS.items():
        add = book == "unc"
        sp = summarise_paths(name, add)
        out["paths"][name] = sp
        base = pd.read_pickle(CACHE / f"{name}__base.pkl")
        out["base"][name] = {**trade_metrics(base, book), "f0131_terciles": f0131_terciles(base) if book == "cap" else None,
                             "sharpe": sharpe(base["nav"], add), "at_cagr": after_tax_cagr(base["nav"], base["ledger"], add),
                             "maxdd": maxdd(base["nav"], add)}
        rows = sp["rows"]
        out["configs"][name] = {k: (band([r[k] for r in rows]) if (book == "cap" or k == "sharpe") else None)
                                for k in ("sharpe", "at_cagr", "p95dd", "maxdd")}
        if book == "unc":                  # artifact check 3: an additive book holding ~48 x Rs 2L has no capital base
            out["configs"][name]["note"] = "after-tax CAGR and drawdowns not meaningful for the additive uncapped book"
    # paired differences vs the right baseline
    pairs = {"cap_b": "cap_a", "cap_b_nocl": "cap_a", "cap_a_cl1": "cap_a", "cap_a_cl2": "cap_a", "cap_a_cl3": "cap_a",
             "unc_b": "unc_a"}
    out["paired"] = {}
    for c, b in pairs.items():
        rc, rb = out["paths"][c]["rows"], out["paths"][b]["rows"]
        ks = ("sharpe", "at_cagr", "p95dd", "maxdd") if c.startswith("cap") else ("sharpe",)
        d = {k: band([x[k] - y[k] for x, y in zip(rc, rb)]) for k in ks}
        yrs = sorted(rc[0]["years"])
        d["year_diff_median"] = {y: float(np.median([x["years"][y] - z["years"][y] for x, z in zip(rc, rb)])) for y in yrs}
        d["years_positive"] = int(sum(v > 0 for v in d["year_diff_median"].values()))
        d["paths_sharpe_up"] = int(sum(x["sharpe"] > y["sharpe"] for x, y in zip(rc, rb)))
        out["paired"][f"{c}-{b}"] = d
    out["cluster_backtest"] = cluster_backtest(pd.read_pickle(CACHE / "cap_a__base.pkl"), cl)
    px_live = pd.read_pickle(live_ohlcv)
    out["live_book_heat"] = heat_summary(live_book_weeks(px_live, cl))
    out["call_record_heat"] = heat_summary(call_record_weeks(px_live, cl))
    out["shared_stops"] = shared_stops(cl)
    tri = pd.read_csv(TRI_CSV, parse_dates=["date"]).set_index("date")["tri"].sort_index()
    out["live_r_table"] = live_r_table(px_live, tri, calib["unc"]["rupee_at_10L"], calib["unc"]["target_rupee_at_10L"])
    top10 = json.loads(factsheet_top10)
    iw = IndexWeights(Path(mom_list), top10, factsheet_asof, px_live)
    out["active_share_live"] = as_series(live_book_weights(cl, px_live), iw)
    mends = ["2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-30", "2026-11-27"]
    out["active_share_0001"] = as_series(book_0001_targets(px_live, mends), iw)
    out["inputs"] = {"live_ohlcv": live_ohlcv, "mom50_list": mom_list, "factsheet_asof": factsheet_asof,
                     "factsheet_top10": top10}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(out["live_r_table"]).to_csv(OUT_DIR / "live_r_table.csv", index=False)
    OUT_JSON.write_text(json.dumps(out, indent=1, default=lambda o: None if o != o else str(o)), encoding="utf-8")
    print("wrote", OUT_JSON, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("runs")
    r.add_argument("--workers", type=int, default=6)
    p = sub.add_parser("report")
    p.add_argument("--live-ohlcv", required=True)
    p.add_argument("--mom50-list", required=True)
    p.add_argument("--factsheet-top10", required=True, help="JSON {symbol: weight %} from the factsheet")
    p.add_argument("--factsheet-asof", required=True)
    a = ap.parse_args()
    if a.cmd == "runs":
        cmd_runs(a.workers)
    else:
        cmd_report(a.live_ohlcv, a.mom50_list, a.factsheet_top10, a.factsheet_asof)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
