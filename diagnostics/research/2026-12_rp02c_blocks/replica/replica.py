"""Blind replica of RP-02c items 1 and 4, written from the three METHOD documents only.

Sources of method (nothing else):
  diagnostics/research/2026-12_rp02c_blocks_METHOD.md
  diagnostics/research/2026-12_rp02b_weekly_METHOD.md
  diagnostics/research/2026-12_index_sleeve_METHOD.md  (section 3)
Data: TRI csvs, AMFI mfapi json, rp08_funds.json[td_feed]. No import from nq/ or from the engine scripts.

Run:  python diagnostics/research/2026-12_rp02c_blocks/replica/replica.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
TRI_DIR = ROOT / "diagnostics/research/benchmarks/tri/long"
AMFI = ROOT / ".cache/rp02_raw/amfi"

START = pd.Timestamp("2006-04-07")
END = pd.Timestamp("2026-11-27")
LAUNCH_M50 = pd.Timestamp("2022-08-16")
V0 = 2_000_000.0
SEEDS = [20261202 + s for s in range(5)]
N_PATHS = 10_000
PATH_LEN = 156
CAPS = [0.25, 0.35, 0.50]
SHARES = [round(0.30 + 0.05 * i, 2) for i in range(15)]
SPLITS = [1.0, 0.75, 0.50, 0.25, 0.0]  # A share of equity
A = "midcap150_momentum50"
BS = ["midcap150_quality50", "low_volatility50", "alpha_low_volatility30",
      "quality_low_volatility30", "alpha_quality_low_volatility30"]
ALTS = ["midcap150", "nifty500", "nifty50"]
ALT_FUNDS = {"midcap150": [147622, 148726, 148807, 149389],
             "nifty500": [147625, 152731],
             "nifty50": [120716, 119063]}
H_GRID = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0]


# ----------------------------------------------------------------- data
def load_tri(slug):
    t = pd.read_csv(TRI_DIR / f"{slug}.csv", parse_dates=["date"]).set_index("date")["tri"]
    return t.sort_index()


def load_nav(code):
    d = json.loads((AMFI / f"{code}.json").read_text())
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in d["data"]})
    s = s.sort_index()
    return s[s > 0]


def to_weekly(s, fridays):
    """Last daily value on or before each Friday."""
    return s.reindex(s.index.union(fridays)).ffill().reindex(fridays)


def fund_td(code, slug):
    """RP-08 annualised TD: fund CAGR - TRI CAGR over common dates (days/365.25).
    Calibrated: reproduces 150902's published -0.006561 exactly."""
    n = load_nav(code)
    t = load_tri(slug)
    com = n.index.intersection(t.index)
    yrs = (com[-1] - com[0]).days / 365.25
    cf = (n[com].iloc[-1] / n[com].iloc[0]) ** (1 / yrs) - 1
    ct = (t[com].iloc[-1] / t[com].iloc[0]) ** (1 / yrs) - 1
    return cf - ct


def build_inputs(start=START, end=END):
    fridays = pd.date_range(start, end, freq="W-FRI")
    td_feed = json.loads((ROOT / "diagnostics/research/2026-12_index_sleeve/rp08_funds.json").read_text())["td_feed"]
    td = {k: td_feed[k] for k in [A] + BS}
    alt_td_detail = {}
    for slug, codes in ALT_FUNDS.items():
        vals = {c: fund_td(c, slug) for c in codes}
        alt_td_detail[slug] = vals
        td[slug] = float(np.median(list(vals.values())))
    tri_ret = {}
    for slug in [A] + BS + ALTS:
        w = to_weekly(load_tri(slug), fridays)
        tri_ret[slug] = w.pct_change().to_numpy()  # index 0 is NaN
    # cash leg
    liq = to_weekly(load_nav(100868), fridays)
    kot_raw = load_nav(119771)
    kot = to_weekly(kot_raw, fridays)
    kot_first = kot_raw.index[0]
    cash = np.full(len(fridays), np.nan)
    for i in range(1, len(fridays)):
        if fridays[i - 1] >= kot_first:
            cash[i] = kot.iloc[i] / kot.iloc[i - 1] - 1
        else:
            cash[i] = liq.iloc[i] / liq.iloc[i - 1] - 1 - 0.003 / 52
    return fridays, tri_ret, td, alt_td_detail, cash


def fund_ret(tri_r, td, fridays, haircut_pp=0.0, ter=None):
    r = tri_r + td / 52 if ter is None else tri_r - ter / 52
    if haircut_pp:
        pre = np.array(fridays < LAUNCH_M50)
        r = r - np.where(pre, haircut_pp / 100 / 52, 0.0)
    return r


# ----------------------------------------------------------------- tax
def fy_of(d):
    return d.year if d.month >= 4 else d.year - 1


def fy_tax(st, lt, carry, fy):
    """Return (tax, new_carry). carry: list of (origin_fy, kind, amount>0)."""
    carry = [list(c) for c in carry if 1 <= fy - c[0] <= 8]
    # current-year inter-head set-off: STCL against LTCG
    if st < 0 and lt > 0:
        u = min(-st, lt)
        st += u
        lt -= u
    new = []
    if st < 0:
        new.append([fy, "st", -st])
        st = 0.0
    if lt < 0:
        new.append([fy, "lt", -lt])
        lt = 0.0
    # brought-forward, oldest first
    for c in sorted(carry, key=lambda c: c[0]):
        if c[1] == "st":
            u = min(c[2], st); st -= u; c[2] -= u
            u = min(c[2], lt); lt -= u; c[2] -= u
        else:
            u = min(c[2], lt); lt -= u; c[2] -= u
    tax = 0.20 * st + 0.125 * max(0.0, lt - 125_000.0)
    out = [c for c in carry if c[2] > 1e-9] + new
    return tax, out


def fifo_sell(lots, units, price, date, apply=False):
    """Gains (st, lt) from selling `units` FIFO. lots: list of [buy_date, units, cost_per_unit]."""
    st = lt = 0.0
    rem = units
    work = lots if apply else [l[:] for l in lots]
    i = 0
    while rem > 1e-12 and i < len(work):
        lot = work[i]
        q = min(lot[1], rem)
        g = q * (price - lot[2])
        if (date - lot[0]).days > 365:
            lt += g
        else:
            st += g
        lot[1] -= q
        rem -= q
        if lot[1] <= 1e-12:
            i += 1
    if apply:
        del work[:i]
    return st, lt


# ----------------------------------------------------------------- simulator
def simulate(rets: dict, weights: dict, fridays):
    """rets: leg -> weekly return array (index 0 unused). Returns (mtm_nav, liq_value)."""
    W = len(fridays)
    legs = [k for k, w in weights.items() if w > 0]
    price = {k: np.ones(W) for k in legs}
    for k in legs:
        for t in range(1, W):
            price[k][t] = price[k][t - 1] * (1 + rets[k][t])
    lots = {k: [[fridays[0], weights[k] * V0 / price[k][0], price[k][0]]] for k in legs}
    reb = [False] * W
    for t in range(1, W):
        d = fridays[t]
        nxt = d + pd.Timedelta(days=7)
        if d.month == 3 and nxt.month != 3:  # last Friday of March
            reb[t] = True
    carry = []
    nav = np.zeros(W)

    def units(k):
        return sum(l[1] for l in lots[k])

    for t in range(W):
        d = fridays[t]
        if reb[t] and t < W - 1:
            V = sum(units(k) * price[k][t] for k in legs)
            fy = fy_of(d)
            T = 0.0
            for _ in range(200):
                st = lt = 0.0
                for k in legs:
                    cur = units(k) * price[k][t]
                    tgt = weights[k] * (V - T)
                    if cur > tgt:
                        a, b = fifo_sell(lots[k], (cur - tgt) / price[k][t], price[k][t], d)
                        st += a; lt += b
                Tn, _ = fy_tax(st, lt, carry, fy)
                if abs(Tn - T) < 1e-7:
                    T = Tn
                    break
                T = Tn
            st = lt = 0.0
            for k in legs:
                cur = units(k) * price[k][t]
                tgt = weights[k] * (V - T)
                if cur > tgt:
                    a, b = fifo_sell(lots[k], (cur - tgt) / price[k][t], price[k][t], d, apply=True)
                    st += a; lt += b
                elif tgt > cur:
                    lots[k].append([d, (tgt - cur) / price[k][t], price[k][t]])
            T, carry = fy_tax(st, lt, carry, fy)
        nav[t] = sum(units(k) * price[k][t] for k in legs)
    # terminal liquidation (last week); FY tax paid
    t = W - 1
    d = fridays[t]
    st = lt = 0.0
    for k in legs:
        a, b = fifo_sell(lots[k], units(k), price[k][t], d, apply=True)
        st += a; lt += b
    T, _ = fy_tax(st, lt, carry, fy_of(d))
    liq = nav[t] - T
    return nav, liq


def cagr_liq(liq, fridays):
    yrs = (fridays[-1] - fridays[0]).days / 365.25
    return (liq / V0) ** (1 / yrs) - 1


# ----------------------------------------------------------------- bootstrap
def sb_indices(T, b, seed):
    rng = np.random.default_rng(seed)
    p = 1.0 / b
    idx = np.empty((N_PATHS, PATH_LEN), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, N_PATHS)
    new = rng.random((N_PATHS, PATH_LEN)) < p
    rnd = rng.integers(0, T, (N_PATHS, PATH_LEN))
    for j in range(1, PATH_LEN):
        idx[:, j] = np.where(new[:, j], rnd[:, j], (idx[:, j - 1] + 1) % T)
    return idx


def p95_mdd(r, idx):
    eq = np.cumprod(1 + r[idx], axis=1)
    eq = np.concatenate([np.ones((eq.shape[0], 1)), eq], axis=1)
    dd = 1 - eq / np.maximum.accumulate(eq, axis=1)
    return float(np.percentile(dd.max(axis=1), 95))


# ----------------------------------------------------------------- Politis-White
def pw_block(x):
    x = np.asarray(x, float)
    n = len(x)
    xc = x - x.mean()
    Kn = max(5, int(math.ceil(math.sqrt(math.log10(n)))))
    max_lag = int(math.ceil(math.sqrt(n))) + Kn
    R = np.array([np.dot(xc[: n - k], xc[k:]) / n for k in range(max_lag + Kn + 1)])
    rho = R / R[0]
    c = 2 * math.sqrt(math.log10(n) / n)
    m_hat = max_lag
    for m in range(0, max_lag + 1):
        if all(abs(rho[m + j]) < c for j in range(1, Kn + 1)):
            m_hat = m
            break
    M_lit = min(2 * m_hat, max_lag)
    M = min(2 * max(m_hat, 1), max_lag)  # guard for m_hat = 0 (arch convention)

    def lam(t):
        t = abs(t)
        return 1.0 if t <= 0.5 else (2 * (1 - t) if t <= 1 else 0.0)

    G = sum(lam(k / M) * abs(k) * R[abs(k)] for k in range(-M, M + 1))
    g = sum(lam(k / M) * R[abs(k)] for k in range(-M, M + 1))
    D = 2 * g ** 2
    b = (2 * G ** 2 / D) ** (1 / 3) * n ** (1 / 3)
    return {"n": n, "Kn": Kn, "c": c, "m_hat": m_hat, "M": M, "M_literal": M_lit,
            "G": G, "g": g, "b": b, "rho_1_5": rho[1:6].tolist()}


# ----------------------------------------------------------------- replays
REPLAYS = {"2008": ("2008-01-01", "2009-03-31"), "2020": ("2020-01-01", "2020-06-30"),
           "2024_26": ("2024-09-01", "2026-06-30")}


def replay(nav, fridays):
    out = {}
    for k, (a, b) in REPLAYS.items():
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        inw = np.where((fridays >= a) & (fridays <= b))[0]
        base = inw[0] - 1
        seg = nav[base: inw[-1] + 1]
        out[k] = float((1 - seg / np.maximum.accumulate(seg)).max())
    return out


# ----------------------------------------------------------------- main
def main():
    fridays, tri_ret, td, alt_td_detail, cash = build_inputs()
    W = len(fridays)
    print("weeks", W, fridays[0].date(), fridays[-1].date())

    # ---- cells
    cells = {}  # id -> dict(weights, rets, meta)
    for e in SHARES:
        for s in SPLITS:
            if s == 1.0:
                cid = f"A100|e{e:.2f}"
                cells[cid] = dict(eq=e, split="100:0", B=None, leg=A, weights={A: e, "cash": 1 - e})
            else:
                for B in BS:
                    cid = f"{B}|A{int(s*100)}|e{e:.2f}"
                    if s == 0.0:
                        w = {B: e, "cash": 1 - e}
                    else:
                        w = {A: e * s, B: e * (1 - s), "cash": 1 - e}
                    cells[cid] = dict(eq=e, split=f"{int(s*100)}:{int(100-s*100)}", B=B, leg=None, weights=w)
        for alt in ALTS:
            cells[f"alt_{alt}|e{e:.2f}"] = dict(eq=e, split="single", B=None, leg=alt, weights={alt: e, "cash": 1 - e})
    assert len(cells) == 360, len(cells)

    def rets_for(h=0.0):
        r = {k: fund_ret(tri_ret[k], td[k], fridays) for k in BS + ALTS}
        r[A] = fund_ret(tri_ret[A], td[A], fridays, haircut_pp=h)
        r["cash"] = cash
        return r

    base_rets = rets_for(0.0)
    res = {}
    for cid, c in cells.items():
        nav, liq = simulate(base_rets, c["weights"], fridays)
        res[cid] = dict(cagr=cagr_liq(liq, fridays), mtm_ret=nav[1:] / nav[:-1] - 1, replay=replay(nav, fridays))
    print("simulated 360 cells")

    # haircut cells
    hc = {}
    for h in H_GRID[1:]:
        r = rets_for(h)
        for e in SHARES:
            nav, liq = simulate(r, {A: e, "cash": 1 - e}, fridays)
            hc[(h, e)] = dict(cagr=cagr_liq(liq, fridays), mtm_ret=nav[1:] / nav[:-1] - 1, replay=replay(nav, fridays))
    for e in SHARES:
        hc[(0.0, e)] = res[f"A100|e{e:.2f}"]
    print("simulated haircut cells")

    # ---- PW
    pw_6040 = pw_block(res["A100|e0.60"]["mtm_ret"])
    m50 = base_rets[A][1:]
    pw_m50 = pw_block(m50)
    b_auto = int(round(max(pw_6040["b"], pw_m50["b"])))
    print("PW", pw_6040["b"], pw_m50["b"], "-> auto", b_auto)
    blocks = sorted(set([8, b_auto, 26]))

    T = W - 1
    p95 = {}  # (block, seed) -> {cid: p95}
    p95h = {}  # (block, seed) -> {(h,e): p95}
    for b in blocks:
        for sd in SEEDS:
            idx = sb_indices(T, b, sd)
            p95[(b, sd)] = {cid: p95_mdd(r["mtm_ret"], idx) for cid, r in res.items()}
            p95h[(b, sd)] = {k: (p95[(b, sd)][f"A100|e{k[1]:.2f}"] if k[0] == 0.0 else p95_mdd(v["mtm_ret"], idx))
                             for k, v in hc.items()}
            print("block", b, "seed", sd, "done")

    scales = {f"block{b}": {sd: p95[(b, sd)] for sd in SEEDS} for b in blocks}
    scales["headline"] = {sd: {cid: max(p95[(8, sd)][cid], p95[(b_auto, sd)][cid]) for cid in res} for sd in SEEDS}
    scales_h = {f"block{b}": {sd: p95h[(b, sd)] for sd in SEEDS} for b in blocks}
    scales_h["headline"] = {sd: {k: max(p95h[(8, sd)][k], p95h[(b_auto, sd)][k]) for k in hc} for sd in SEEDS}

    def frontier(scale, universe):
        out = {}
        for cap in CAPS:
            per = []
            for sd in SEEDS:
                ok = [cid for cid in universe if scale[sd][cid] <= cap]
                best = max(ok, key=lambda c: res[c]["cagr"]) if ok else None
                per.append(dict(seed=sd, cell=best, cagr=res[best]["cagr"] if best else None,
                                p95=scale[sd][best] if best else None,
                                eq=cells[best]["eq"] if best else None, split=cells[best]["split"] if best else None,
                                B=cells[best]["B"] or cells[best]["leg"] if best else None,
                                replay=res[best]["replay"] if best else None))
            cg = [p["cagr"] for p in per if p["cagr"] is not None]
            out[f"{int(cap*100)}"] = dict(median=float(np.median(cg)), min=min(cg), max=max(cg), per_seed=per)
        return out

    all_ids = list(res)
    grid_ids = [c for c in all_ids if not c.startswith("alt_")]
    fronts = {s: {"all360": frontier(scales[s], all_ids), "grid315": frontier(scales[s], grid_ids)} for s in scales}

    # ---- head-to-head
    def interp(es, ps, cs, cap):
        for k in range(len(es)):
            if ps[k] > cap:
                if k == 0:
                    return None, None, "even 30% exceeds cap"
                f = (cap - ps[k - 1]) / (ps[k] - ps[k - 1])
                return es[k - 1] + f * (es[k] - es[k - 1]), cs[k - 1] + f * (cs[k] - cs[k - 1]), "interp"
        return 1.0, cs[-1], "100% under cap"

    def h2h(scale_name):
        sc, sch = scales[scale_name], scales_h[scale_name]
        out = {}
        for cap in [0.25, 0.35]:
            row = {}
            for h in H_GRID:
                vals = []
                for sd in SEEDS:
                    ps = [sch[sd][(h, e)] for e in SHARES]
                    cs = [hc[(h, e)]["cagr"] for e in SHARES]
                    vals.append(interp(SHARES, ps, cs, cap))
                row[f"m50_h{h}"] = dict(cagr_median=float(np.median([v[1] for v in vals])),
                                        e_median=float(np.median([v[0] for v in vals])),
                                        cagr_range=[min(v[1] for v in vals), max(v[1] for v in vals)],
                                        flags=sorted(set(v[2] for v in vals)))
            for alt in ALTS:
                vals = []
                for sd in SEEDS:
                    ids = [f"alt_{alt}|e{e:.2f}" for e in SHARES]
                    vals.append(interp(SHARES, [sc[sd][i] for i in ids], [res[i]["cagr"] for i in ids], cap))
                row[alt] = dict(cagr_median=float(np.median([v[1] for v in vals])),
                                e_median=float(np.median([v[0] for v in vals])),
                                cagr_range=[min(v[1] for v in vals), max(v[1] for v in vals)],
                                flags=sorted(set(v[2] for v in vals)))
            ranks = {}
            for h in [0.0, 1.5, 3.0]:
                cand = {"momentum50": row[f"m50_h{h}"]["cagr_median"], **{a: row[a]["cagr_median"] for a in ALTS}}
                ranks[f"h{h}"] = sorted(cand, key=lambda k: -cand[k])
            # tie: linear interpolation of median M50 CAGR in h vs Midcap150
            target = row["midcap150"]["cagr_median"]
            ys = [row[f"m50_h{h}"]["cagr_median"] for h in H_GRID]
            tie = None
            for i in range(1, len(H_GRID)):
                if (ys[i - 1] - target) * (ys[i] - target) <= 0 and ys[i - 1] != ys[i]:
                    tie = H_GRID[i - 1] + (target - ys[i - 1]) / (ys[i] - ys[i - 1]) * (H_GRID[i] - H_GRID[i - 1])
                    break
            out[f"{int(cap*100)}"] = dict(rows=row, ranks=ranks, tie_h_pp=tie)
        return out

    h2h_all = {s: h2h(s) for s in ["headline", "block8", f"block{b_auto}"]}

    # ---- live vs back-test (pre-tax TRI + measured TD; weekly series; split at last Friday before launch)
    split = int(np.where(fridays < LAUNCH_M50)[0][-1])
    def seg_cagr(r, i0, i1):
        g = np.prod(1 + r[i0 + 1: i1 + 1])
        return g ** (365.25 / (fridays[i1] - fridays[i0]).days) - 1
    rm = fund_ret(tri_ret[A], td[A], fridays)
    rmid = fund_ret(tri_ret["midcap150"], td["midcap150"], fridays)
    gap = {}
    for name, (i0, i1) in {"backtest": (0, split), "live": (split, W - 1)}.items():
        cm, cmid = seg_cagr(rm, i0, i1), seg_cagr(rmid, i0, i1)
        cm_tri, cmid_tri = seg_cagr(tri_ret[A], i0, i1), seg_cagr(tri_ret["midcap150"], i0, i1)
        gap[name] = dict(start=str(fridays[i0].date()), end=str(fridays[i1].date()), m50_cagr=cm, mid150_cagr=cmid,
                         excess=cm - cmid, m50_tri_cagr=cm_tri, mid150_tri_cagr=cmid_tri, excess_tri=cm_tri - cmid_tri)
    # daily exact-date cross-check (pure TRI)
    tm, tmid = load_tri(A), load_tri("midcap150")
    def dcagr(t, a, b):
        va, vb = t[:a].iloc[-1], t[:b].iloc[-1]
        return (vb / va) ** (365.25 / (pd.Timestamp(b) - pd.Timestamp(a)).days) - 1
    for name, (a, b) in {"backtest_daily_tri": ("2006-04-07", "2022-08-16"), "live_daily_tri": ("2022-08-16", "2026-11-27")}.items():
        gap[name] = dict(m50=dcagr(tm, a, b), mid150=dcagr(tmid, a, b), excess=dcagr(tm, a, b) - dcagr(tmid, a, b))

    # ---- anchor: 60/40 2017-01..2026-06, TRI - 0.30% TER, block 8 (and auto)
    fa = pd.date_range("2017-01-06", "2026-06-26", freq="W-FRI")
    ma = to_weekly(load_tri(A), fa).pct_change().to_numpy() - 0.003 / 52
    kot = to_weekly(load_nav(119771), fa).pct_change().to_numpy()
    nav_a, liq_a = simulate({A: ma, "cash": kot}, {A: 0.6, "cash": 0.4}, fa)
    ra = nav_a[1:] / nav_a[:-1] - 1
    anchor = dict(cagr=cagr_liq(liq_a, fa))
    for b in blocks:
        anchor[f"p95_block{b}"] = [p95_mdd(ra, sb_indices(len(ra), b, sd)) for sd in SEEDS]
    # full-window 60/40 for reference
    full6040 = dict(cagr=res["A100|e0.60"]["cagr"],
                    **{f"p95_block{b}": [p95[(b, sd)]["A100|e0.60"] for sd in SEEDS] for b in blocks})

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        return o

    out = dict(window=[str(fridays[0].date()), str(fridays[-1].date())], weeks=W, td=td, alt_td_detail=alt_td_detail,
               pw={"6040_mtm": pw_6040, "m50_tri_td": pw_m50, "b_auto_rounded": b_auto}, blocks=blocks,
               anchor_2017_2026=anchor, full_6040=full6040, frontier=fronts, head_to_head=h2h_all, live_vs_backtest=gap,
               m50_haircut_cagr={str(h): {f"{e:.2f}": hc[(h, e)]["cagr"] for e in SHARES} for h in H_GRID})
    (OUT / "replica_results.json").write_text(json.dumps(clean(out), indent=1))
    print("written")


if __name__ == "__main__":
    main()
