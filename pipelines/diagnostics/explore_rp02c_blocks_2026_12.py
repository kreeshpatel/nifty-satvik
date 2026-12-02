"""MEASUREMENT: RP-02c — block length, outer-bootstrap uncertainty, mission scale, Momentum 50 back-test haircut.

Method addendum, committed before any recompute: diagnostics/research/2026-12_rp02c_blocks_METHOD.md.
Reuses RP-02b's weekly simulator (explore_rp02b_weekly_2026_12). No rule, no trial, no screen.

    python pipelines/diagnostics/explore_rp02c_blocks_2026_12.py
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "pipelines" / "diagnostics")]
import explore_index_sleeve_2026_12 as S  # noqa: E402
import explore_rp02b_weekly_2026_12 as W  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_rp02c_blocks"
CACHE = ROOT / ".cache" / "rp02c"
SEEDS = W.SEEDS
CAPS = [25.0, 35.0, 50.0]
FIXED_BLOCKS = [8, 13, 26, 52]
N_OUTER, N_INNER, OUTER_BLOCK = 200, 1000, 8
HAIRCUTS = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]
LAUNCH = pd.Timestamp("2022-08-16")


def pw_block(x: np.ndarray) -> float:
    """Politis-White (2004) automatic block length for the stationary bootstrap, Patton-Politis-White (2009) fix."""
    x = np.asarray(x, float) - np.mean(x)
    n = len(x)
    Kn = max(5, int(math.ceil(math.sqrt(math.log10(n)))))
    Mmax = int(math.ceil(math.sqrt(n))) + Kn
    c = 2.0 * math.sqrt(math.log10(n) / n)
    var = float(x @ x / n)
    R = np.array([float(x[: n - k] @ x[k:] / n) for k in range(Mmax + Kn + 1)])
    rho = R / var
    m_hat = None
    for m in range(1, Mmax + 1):
        if np.all(np.abs(rho[m + 1: m + Kn + 1]) < c):
            m_hat = m
            break
    if m_hat is None:
        m_hat = Mmax
    M = min(2 * m_hat, Mmax)
    k = np.arange(-M, M + 1)
    lam = np.where(np.abs(k / M) <= 0.5, 1.0, np.where(np.abs(k / M) <= 1.0, 2 * (1 - np.abs(k / M)), 0.0))
    Rk = R[np.abs(k)]
    G = float(np.sum(lam * np.abs(k) * Rk))
    g = float(np.sum(lam * Rk))
    D = 2.0 * g ** 2
    return float((2 * G ** 2 / D) ** (1 / 3) * n ** (1 / 3))


def sb_idx(T: int, n: int, h: int, block: float, rng) -> np.ndarray:
    idx = np.empty((n, h), dtype=np.int32)
    idx[:, 0] = rng.integers(0, T, n)
    new = rng.random((n, h)) < 1.0 / block
    jumps = rng.integers(0, T, (n, h))
    for t in range(1, h):
        idx[:, t] = np.where(new[:, t], jumps[:, t], (idx[:, t - 1] + 1) % T)
    return idx


def p95_matrix(X: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """X: (T, C) returns; idx: (N, H). p95 of max drawdown per column, positive %."""
    out = np.empty(X.shape[1])
    for j0 in range(0, X.shape[1], 40):
        Y = X[:, j0:j0 + 40].astype(np.float32)[idx]                      # (N, H, c)
        P = np.cumprod(1.0 + Y, axis=1)
        P = np.concatenate([np.ones((P.shape[0], 1, P.shape[2]), np.float32), P], axis=1)
        dd = (P / np.maximum.accumulate(P, axis=1) - 1.0).min(axis=1)       # (N, c)
        out[j0:j0 + 40] = -np.percentile(dd, 5, axis=0) * 100
    return out


def frontier(cagr: np.ndarray, p95: np.ndarray, cap: float):
    ok = np.where(p95 <= cap)[0]
    if not len(ok):
        return None
    j = ok[np.argmax(cagr[ok])]
    return int(j), float(cagr[j])


def build_cells(R: pd.DataFrame, extra_mom50: dict | None = None):
    """The 360 RP-02b cells: weekly after-tax MTM returns, liquidation CAGR, replays, liquidation-week return."""
    keys, rets, cagr, reps, liqret = [], [], [], [], []
    seen = set()

    def add(key, w, Rx):
        if key in seen:
            return
        seen.add(key)
        sim = W.simulate(w, Rx[list(w)])
        nav = sim["nav"]
        r = nav.pct_change().dropna().to_numpy()
        yrs = (nav.index[-1] - nav.index[0]).days / 365.25
        liq = (1 + sim["at_cagr"] / 100) ** yrs * S.START_CAP
        keys.append(key); rets.append(r); cagr.append(sim["at_cagr"])
        reps.append({k: W.replay(nav, a, b) for k, (a, b) in W.REPLAYS.items()})
        liqret.append(liq / float(nav.iloc[-1]) - 1)
    for B in S.B_CHOICES:
        for e in S.EQUITY:
            for sp in S.SPLITS:
                key = ("midcap150_momentum50", e, 1.0) if sp == 1.0 else (B, e, sp)
                add(key, {k: v for k, v in S.weights(e, sp, B).items() if v > 0 or k == "cash"}, R)
    for L in ("midcap150", "nifty500", "nifty50"):
        for e in S.EQUITY:
            add((L, e, 1.0), {L: e, "cash": 1 - e}, R)
    return keys, np.array(rets).T, np.array(cagr), reps, np.array(liqret)


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    feed = json.loads((S.OUT_DIR / "rp08_funds.json").read_text())["td_feed"]
    for s, c in W.ALT_LEGS.items():
        feed[s] = W.td_of(c, s)["median"]
    slugs = ["midcap150_momentum50"] + S.B_CHOICES + ["midcap150", "nifty500", "nifty50"]
    R = W.returns(feed, slugs)
    f = CACHE / "cells.pkl"
    if f.exists():
        keys, X, cagr, reps, liqret = pd.read_pickle(f)
    else:
        keys, X, cagr, reps, liqret = build_cells(R)
        pd.to_pickle((keys, X, cagr, reps, liqret), f)
    T, C = X.shape
    print("cells", C, "weeks", T, round(time.time() - t0), flush=True)
    kidx = {k: i for i, k in enumerate(keys)}
    grid_cols = np.array([i for i, k in enumerate(keys) if k[0] not in ("midcap150", "nifty500", "nifty50")])

    # ---- 1. automatic block lengths
    auto_6040 = pw_block(X[:, kidx[("midcap150_momentum50", 0.6, 1.0)]])
    mom = R["midcap150_momentum50"].to_numpy()
    auto_mom = pw_block(mom)
    blocks = sorted(set(FIXED_BLOCKS + [int(round(auto_6040)), int(round(auto_mom))]))
    print("auto", auto_6040, auto_mom, blocks, flush=True)
    P95 = {}
    for b in blocks:
        for s in SEEDS:
            P95[(b, s)] = p95_matrix(X, sb_idx(T, W.N_BOOT, W.H, b, np.random.default_rng(s)))
        print("block", b, round(time.time() - t0), flush=True)
    b_auto = max(int(round(auto_6040)), int(round(auto_mom)))
    head = {s: np.maximum(P95[(8, s)], P95[(b_auto, s)]) for s in SEEDS}

    def front_table(pmap, cols=grid_cols):
        out = {}
        for cap in CAPS:
            rows = []
            for s in SEEDS:
                fr = frontier(cagr[cols], pmap[s][cols], cap)
                if fr:
                    j = cols[fr[0]]
                    rows.append({"cagr": fr[1], "cell": list(keys[j]), "p95": float(pmap[s][j]), "replays": reps[j]})
            out[str(cap)] = {"cagr_median": float(np.median([r["cagr"] for r in rows])),
                             "cagr_min": min(r["cagr"] for r in rows), "cagr_max": max(r["cagr"] for r in rows),
                             "cells": rows}
        return out
    by_block = {str(b): front_table({s: P95[(b, s)] for s in SEEDS}) for b in blocks}
    headline = front_table(head)
    anchors_block = {str(b): float(np.median([P95[(b, s)][kidx[("midcap150_momentum50", 0.6, 1.0)]] for s in SEEDS]))
                     for b in blocks}

    # ---- 2a. replica-gap test: append the liquidation week to every cell's risk series (block 26, as #247)
    Xl = np.vstack([X, liqret[None, :]])
    p26l = {s: p95_matrix(Xl, sb_idx(T + 1, W.N_BOOT, W.H, 26, np.random.default_rng(s))) for s in SEEDS}
    replica_test = {"with_liquidation_week_block26": front_table(p26l), "without_block26": by_block["26"],
                    "liq_week_return_6040": float(liqret[kidx[("midcap150_momentum50", 0.6, 1.0)]]),
                    "p95_6040_with": float(np.median([p26l[s][kidx[("midcap150_momentum50", 0.6, 1.0)]] for s in SEEDS])),
                    "p95_6040_without": anchors_block["26"]}
    print("replica test done", round(time.time() - t0), flush=True)

    # ---- 2b. outer bootstrap (block 8) of the joint history; inner 1,000 draws on the headline scale
    rng = np.random.default_rng(20261210)
    Xg = X[:, grid_cols]
    full_proxy = (np.prod(1 + Xg, axis=0) ** (52 / T) - 1) * 100
    outer = {str(c): [] for c in CAPS}
    for o in range(N_OUTER):
        oi = sb_idx(T, 1, T, OUTER_BLOCK, rng)[0]
        Xo = Xg[oi]
        cg = (np.prod(1 + Xo, axis=0) ** (52 / T) - 1) * 100
        p8 = p95_matrix(Xo, sb_idx(T, N_INNER, W.H, 8, rng))
        pa = p95_matrix(Xo, sb_idx(T, N_INNER, W.H, b_auto, rng))
        ph = np.maximum(p8, pa)
        for c in CAPS:
            fr = frontier(cg, ph, c)
            outer[str(c)].append(fr[1] if fr else np.nan)
        if o % 20 == 0:
            print("outer", o, round(time.time() - t0), flush=True)
    p_full = np.maximum(np.median([P95[(8, s)][grid_cols] for s in SEEDS], axis=0),
                        np.median([P95[(b_auto, s)][grid_cols] for s in SEEDS], axis=0))
    outer_sum = {}
    for c in CAPS:
        v = np.array(outer[str(c)])
        fr = frontier(full_proxy, p_full, c)
        outer_sum[str(c)] = {"proxy_full_sample": fr[1] if fr else None, "p5": float(np.nanpercentile(v, 5)),
                             "p50": float(np.nanpercentile(v, 50)), "p95": float(np.nanpercentile(v, 95)),
                             "n_valid": int(np.isfinite(v).sum()),
                             "half_width_pp": float((np.nanpercentile(v, 95) - np.nanpercentile(v, 5)) / 2)}

    # ---- 4. Momentum 50 back-test haircut, head-to-head on the headline scale
    h2h = {}
    others = {L: [kidx[(L, e, 1.0)] for e in S.EQUITY] for L in ("midcap150", "nifty500", "nifty50")}

    def leg_at_cap(cols, cg, pmap, cap):
        res = []
        for s in SEEDS:
            res.append(W.interp_at_cap([(e, float(pmap[s][j]), float(cg[k])) for k, (e, j) in enumerate(zip(S.EQUITY, cols))], cap))
        v = [r["cagr"] for r in res if r["cagr"] is not None]
        es = [r["e_star"] for r in res if r["e_star"] is not None]
        return {"cagr_median": float(np.median(v)) if v else None, "e_star_median": float(np.median(es)) if es else None}
    base_other = {cap: {L: leg_at_cap(cols, cagr[cols], head, cap) for L, cols in others.items()} for cap in (25.0, 35.0)}
    mom_by_h = {}
    for h in HAIRCUTS:
        Rh = R.copy()
        Rh.loc[Rh.index < LAUNCH, "midcap150_momentum50"] -= h / 100 / 52
        rets, cg = [], []
        for e in S.EQUITY:
            sim = W.simulate({"midcap150_momentum50": e, "cash": 1 - e}, Rh[["midcap150_momentum50", "cash"]])
            rets.append(sim["nav"].pct_change().dropna().to_numpy())
            cg.append(sim["at_cagr"])
        Xm = np.array(rets).T
        pm = {s: np.maximum(p95_matrix(Xm, sb_idx(T, W.N_BOOT, W.H, 8, np.random.default_rng(s))),
                            p95_matrix(Xm, sb_idx(T, W.N_BOOT, W.H, b_auto, np.random.default_rng(s)))) for s in SEEDS}
        mom_by_h[h] = {cap: leg_at_cap(list(range(len(S.EQUITY))), np.array(cg), pm, cap) for cap in (25.0, 35.0)}
        print("haircut", h, round(time.time() - t0), flush=True)
    for cap in (25.0, 35.0):
        rows = {}
        for h in HAIRCUTS:
            legs = {"midcap150_momentum50": mom_by_h[h][cap]["cagr_median"],
                    **{L: base_other[cap][L]["cagr_median"] for L in others}}
            rank = sorted(legs, key=lambda k: -(legs[k] or -1e9))
            rows[str(h)] = {"cagr": legs, "rank": rank, "mom50_e_star": mom_by_h[h][cap]["e_star_median"]}
        m150 = base_other[cap]["midcap150"]["cagr_median"]
        gap = [(h, mom_by_h[h][cap]["cagr_median"] - m150) for h in HAIRCUTS]
        tie = None
        for (h0, g0), (h1, g1) in zip(gap[:-1], gap[1:]):
            if g0 >= 0 > g1:
                tie = h0 + g0 / (g0 - g1) * (h1 - h0)
        h2h[str(cap)] = {"by_haircut": rows, "tie_haircut_vs_midcap150": tie, "gap_vs_midcap150": gap,
                         "others_e_star": {L: base_other[cap][L]["e_star_median"] for L in others}}

    # ---- live vs back-test gap (pre-tax TRI with measured TD)
    def seg_cagr(col, a, b):
        x = R[col][(R.index > pd.Timestamp(a)) & (R.index <= pd.Timestamp(b))]
        yrs = len(x) / 52.0
        return float((np.prod(1 + x) ** (1 / yrs) - 1) * 100)
    live = {}
    for col in ("midcap150_momentum50", "midcap150"):
        live[col] = {"backtest_2006_2022_08": seg_cagr(col, R.index[0], LAUNCH), "live_2022_08_2026_11": seg_cagr(col, LAUNCH, R.index[-1])}
    live["mom50_excess_over_midcap150"] = {k: live["midcap150_momentum50"][k] - live["midcap150"][k] for k in live["midcap150"]}
    live["gap_excess_live_minus_backtest_pp"] = (live["mom50_excess_over_midcap150"]["live_2022_08_2026_11"]
                                                 - live["mom50_excess_over_midcap150"]["backtest_2006_2022_08"])

    out = {"weeks": T, "cells": C, "auto_block": {"weekly_6040": auto_6040, "momentum50_weekly": auto_mom,
                                                   "used_auto": b_auto},
           "blocks": blocks, "anchor_6040_p95_by_block_full_window": anchors_block,
           "frontier_by_block": by_block, "frontier_headline_stricter_of_8_and_auto": headline,
           "replica_gap_test": replica_test, "outer_bootstrap": outer_sum,
           "haircut_head_to_head": h2h, "live_vs_backtest": live,
           "counts": {"configurations_rp02b": 360, "new_haircut_configurations": 15 * (len(HAIRCUTS) - 1),
                      "configurations_total": 360 + 15 * (len(HAIRCUTS) - 1),
                      "risk_evaluations_cells_x_blocks_x_seeds": C * len(blocks) * len(SEEDS),
                      "outer_draws": N_OUTER, "inner_draws": N_INNER},
           "seconds": round(time.time() - t0)}
    (OUT / "rp02c.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("auto_block", "blocks", "anchor_6040_p95_by_block_full_window", "outer_bootstrap")}, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
