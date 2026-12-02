"""Blind replica of 2026-12_index_sleeve_METHOD.md headline numbers.

Written from the METHOD document only. Does not read the original script or its outputs.
Shared helpers used: nq.validation.dsr, nq.runner.research.after_tax_curve,
explore_blend_drawdown_sizing.boot_dd (only to verify the cached-index copy below).
"""
from __future__ import annotations

import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "pipelines" / "diagnostics"))

from nq.validation.dsr import deflated_sharpe_ratio, expected_max_sharpe, lifetime_n_trials  # noqa: E402
from nq.runner.research import after_tax_curve  # noqa: E402

OUT = Path(__file__).resolve().parent
TRI_DIR = ROOT / "diagnostics/research/benchmarks/tri/long"
AMFI = ROOT / ".cache/rp02_raw/amfi"
SIZ = ROOT / ".cache/sizing_cluster"

IDX = ["midcap150_momentum50", "midcap150_quality50", "low_volatility50", "alpha_low_volatility30",
       "quality_low_volatility30", "alpha_quality_low_volatility30", "midcap150"]
FUNDS = {"midcap150_momentum50": ["150902", "150738", "152916"],
         "midcap150_quality50": ["150428", "150313"],
         "alpha_low_volatility30": ["150487", "153086", "152616", "149158"]}


def load_tri(slug):
    d = pd.read_csv(TRI_DIR / f"{slug}.csv", parse_dates=["date"])
    return d.set_index("date")["tri"].astype(float).sort_index()


def load_nav(code):
    d = json.loads((AMFI / f"{code}.json").read_text(encoding="utf-8"))
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in d["data"]}).sort_index()
    return s, d.get("meta", {}).get("scheme_name", "")


# ----------------------------------------------------------------------------- bootstrap
_IDX_CACHE: dict = {}


def boot_idx(T, h, block, n=10_000, seed=20261118):
    """Same generator as explore_blend_drawdown_sizing.boot_dd, cached per (T,h,block)."""
    key = (T, h, block, n, seed)
    if key not in _IDX_CACHE:
        rng = np.random.default_rng(seed + 1000 * block + h)
        idx = np.empty((n, h), dtype=np.int64)
        idx[:, 0] = rng.integers(0, T, n)
        jump = rng.random((n, h)) < 1.0 / block
        fresh = rng.integers(0, T, (n, h))
        for k in range(1, h):
            idx[:, k] = np.where(jump[:, k], fresh[:, k], (idx[:, k - 1] + 1) % T)
        _IDX_CACHE[key] = idx
    return _IDX_CACHE[key]


def boot_p95(r, h, block):
    r = np.asarray(r, float)
    idx = boot_idx(len(r), h, block)
    nav = np.concatenate([np.ones((idx.shape[0], 1)), np.cumprod(1 + r[idx], axis=1)], axis=1)
    dd = (1 - nav / np.maximum.accumulate(nav, axis=1)).max(axis=1) * 100
    return float(np.percentile(dd, 95))


def maxdd(nav):
    nav = np.asarray(nav, float)
    return float((1 - nav / np.maximum.accumulate(nav)).max() * 100)


# ----------------------------------------------------------------------------- RP-08
def rp08():
    rows, feed = [], {}
    for slug, codes in FUNDS.items():
        tri = load_tri(slug)
        for code in codes:
            nav, name = load_nav(code)
            common = nav.index.intersection(tri.index)
            f, t = nav.loc[common], tri.loc[common]
            yrs = (common[-1] - common[0]).days / 365.25
            cagr_f = (f.iloc[-1] / f.iloc[0]) ** (1 / yrs) - 1
            cagr_t = (t.iloc[-1] / t.iloc[0]) ** (1 / yrs) - 1
            td = (cagr_f - cagr_t) * 100
            dr = f.pct_change() - t.pct_change()
            te = float(dr.dropna().std() * math.sqrt(252) * 100)
            annual = {}
            for y in range(common[0].year + 1, 2026):
                fy, ty = f[f.index.year <= y], t[t.index.year <= y]
                fp, tp = f[f.index.year <= y - 1], t[t.index.year <= y - 1]
                if len(fp) == 0:
                    continue
                annual[y] = round(((fy.iloc[-1] / fp.iloc[-1]) - (ty.iloc[-1] / tp.iloc[-1])) * 100, 3)
            rows.append({"index": slug, "code": code, "name": name, "inception": str(nav.index[0].date()),
                         "common_start": str(common[0].date()), "common_end": str(common[-1].date()),
                         "td_annualised_pct": round(td, 3), "te_pct": round(te, 3), "td_calendar": annual})
    df = pd.DataFrame(rows)
    allmed = float(df.td_annualised_pct.median())
    allmed_ex_fof = float(df[df.code != "149158"].td_annualised_pct.median())
    for slug in IDX:
        if slug in FUNDS:
            feed[slug] = float(df[df["index"] == slug].td_annualised_pct.median())
        else:
            feed[slug] = allmed
    # arbitrage CAGRs (no TRI)
    arb = {}
    for code in ["119771", "120364", "100868"]:
        s, name = load_nav(code)
        if code == "100868":  # face-value change 2015-08-30 (x100); neutralise that day
            r = s.pct_change()
            r[r > 1] = 0.0
            s = (1 + r.fillna(0)).cumprod() * s.iloc[0]
        yrs = (s.index[-1] - s.index[0]).days / 365.25
        arb[code] = {"name": name, "cagr_pct": round(((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1) * 100, 3)}
    return {"funds": rows, "feed_td_pct": feed, "median_all_equity": allmed,
            "median_all_equity_ex_fof": allmed_ex_fof, "arbitrage": arb}


# ----------------------------------------------------------------------------- RP-02
def month_end(s):
    g = s.groupby(s.index.to_period("M"))
    return pd.Series(g.last().values, index=pd.Index(g.apply(lambda x: x.index[-1]).values, name="date")), g.last()


def build_monthly(td_feed):
    """Monthly price series (fund-adjusted) for each index and the cash leg, indexed by Period('M')."""
    px = {}
    dates = None
    for slug in IDX:
        tri = load_tri(slug)
        _, lv = month_end(tri)
        lv = lv.loc[pd.Period("2006-04", "M"):pd.Period("2026-11", "M")]
        r = lv.pct_change() + td_feed[slug] / 100 / 12
        r.iloc[0] = 0.0
        px[slug] = (1 + r).cumprod()
        if slug == "midcap150_momentum50":
            dates = pd.Series(tri.groupby(tri.index.to_period("M")).apply(lambda x: x.index[-1]))
    liq, _ = load_nav("100868")
    r = liq.pct_change()
    r[r > 1] = 0.0
    liq = (1 + r.fillna(0)).cumprod()
    arb, _ = load_nav("119771")
    lm = liq.groupby(liq.index.to_period("M")).last()
    am = arb.groupby(arb.index.to_period("M")).last()
    per = px["midcap150_momentum50"].index
    cr = pd.Series(0.0, index=per)
    for i, p in enumerate(per):
        if i == 0:
            continue
        if p <= pd.Period("2013-01", "M"):
            cr[p] = lm[p] / lm[per[i - 1]] - 1 - 0.003 / 12
        else:
            cr[p] = am[p] / am[per[i - 1]] - 1
    px["cash"] = (1 + cr).cumprod()
    return px, dates.loc[per]


class TaxBook:
    def __init__(self):
        self.cf = []  # [fy, kind, amount>0]

    def tax(self, fy, st, lt, commit):
        cf = [list(x) for x in self.cf if fy - x[0] <= 8 and x[2] > 1e-9]
        new_cf = []
        stcl = ltcl = 0.0
        if st < 0:
            stcl, st = -st, 0.0
        if lt < 0:
            ltcl, lt = -lt, 0.0
        use = min(stcl, st)
        st -= use; stcl -= use
        use = min(stcl, lt)
        lt -= use; stcl -= use
        use = min(ltcl, lt)
        lt -= use; ltcl -= use
        cf.sort(key=lambda x: x[0])
        for x in cf:
            if x[1] == "ST":
                u = min(x[2], st); st -= u; x[2] -= u
                u = min(x[2], lt); lt -= u; x[2] -= u
            else:
                u = min(x[2], lt); lt -= u; x[2] -= u
        if stcl > 1e-9:
            new_cf.append([fy, "ST", stcl])
        if ltcl > 1e-9:
            new_cf.append([fy, "LT", ltcl])
        t = 0.20 * st + 0.125 * max(0.0, lt - 125_000.0)
        if commit:
            self.cf = [x for x in cf if x[2] > 1e-9] + new_cf
        return t


def fifo_sell(lots, units, price, date):
    """Return (st_gain, lt_gain, new_lots) without mutating."""
    st = lt = 0.0
    out = []
    rem = units
    for u, c, d in lots:
        if rem <= 1e-12:
            out.append((u, c, d)); continue
        take = min(u, rem)
        g = take * (price - c)
        if (date - d).days > 365:
            lt += g
        else:
            st += g
        rem -= take
        if u - take > 1e-12:
            out.append((u - take, c, d))
    return st, lt, out


def fy_of(date):
    return date.year if date.month <= 3 else date.year + 1


def simulate(weights, px, dates, start, end, cap0=2_000_000.0):
    """weights: dict asset->weight (sum 1). px: dict asset->Series by Period. Returns (liq, mtm Series)."""
    per = [p for p in px["cash"].index if start <= p <= end]
    assets = [a for a, w in weights.items() if w > 0]
    lots = {a: [] for a in assets}
    tb = TaxBook()
    mtm = []
    for i, p in enumerate(per):
        d = pd.Timestamp(dates[p])
        P = {a: float(px[a][p]) for a in assets}
        if i == 0:
            for a in assets:
                v = cap0 * weights[a]
                lots[a] = [(v / P[a], P[a], d)]
            mtm.append(cap0)
            continue
        V = {a: sum(u for u, _, _ in lots[a]) * P[a] for a in assets}
        tot = sum(V.values())
        last = i == len(per) - 1
        if last:
            st = lt = 0.0
            for a in assets:
                s_, l_, _ = fifo_sell(lots[a], sum(u for u, _, _ in lots[a]), P[a], d)
                st += s_; lt += l_
            T = tb.tax(fy_of(d), st, lt, commit=True)
            mtm.append(tot)  # risk series: pre-liquidation MTM at the last month-end
            return tot - T, pd.Series(mtm, index=per)
        if p.month == 3:
            T = 0.0
            for _ in range(200):
                st = lt = 0.0
                newlots = {}
                for a in assets:
                    tgt = (tot - T) * weights[a]
                    if V[a] > tgt:
                        s_, l_, nl = fifo_sell(lots[a], (V[a] - tgt) / P[a], P[a], d)
                        st += s_; lt += l_
                        newlots[a] = nl
                    else:
                        newlots[a] = lots[a] + ([((tgt - V[a]) / P[a], P[a], d)] if tgt - V[a] > 1e-9 else [])
                T2 = tb.tax(fy_of(d), st, lt, commit=False)
                if abs(T2 - T) < 1e-6:
                    break
                T = T2
            tb.tax(fy_of(d), st, lt, commit=True)
            lots = newlots
            tot = tot - T
        mtm.append(tot)
    raise RuntimeError("unreachable")


def cell_stats(weights, px, dates, start, end):
    liq, mtm = simulate(weights, px, dates, start, end)
    n_m = len(mtm) - 1
    cagr = ((liq / 2_000_000.0) ** (12 / n_m) - 1) * 100
    r = mtm.pct_change().dropna().to_numpy()
    p95 = boot_p95(r, 36, 12)
    rep, rep_alt = {}, {}
    for nm, (a, b) in {"2008-01..2009-03": ("2008-01", "2009-03"), "2020-01..2020-06": ("2020-01", "2020-06"),
                       "2024-09..2026-06": ("2024-09", "2026-06")}.items():
        pa, pb = pd.Period(a, "M"), pd.Period(b, "M")
        w = mtm[(mtm.index >= pa) & (mtm.index <= pb)]
        if len(w) == 0:
            rep[nm] = rep_alt[nm] = None; continue
        rep[nm] = round(maxdd(w.values), 2)
        w2 = mtm[(mtm.index >= pa - 1) & (mtm.index <= pb)]
        rep_alt[nm] = round(maxdd(w2.values), 2)
    return {"cagr_at": round(cagr, 3), "p95": round(p95, 2), "maxdd": round(maxdd(mtm.values), 2),
            "replays_from_first_in_window": rep, "replays_from_prior_month_end": rep_alt}


def rp02(td_feed):
    px, dates = build_monthly(td_feed)
    A = "midcap150_momentum50"
    Bs = ["midcap150_quality50", "low_volatility50", "alpha_low_volatility30", "quality_low_volatility30",
          "alpha_quality_low_volatility30"]
    s0, e0 = pd.Period("2006-04", "M"), pd.Period("2026-11", "M")
    anchor = cell_stats({A: 0.6, "cash": 0.4}, px, dates, pd.Period("2017-01", "M"), pd.Period("2026-06", "M"))
    anchor_alt = cell_stats({A: 0.6, "cash": 0.4}, px, dates, pd.Period("2016-12", "M"), pd.Period("2026-06", "M"))
    eqs = [round(0.30 + 0.05 * i, 2) for i in range(15)]
    splits = [(1.0, 0.0), (0.75, 0.25), (0.5, 0.5), (0.25, 0.75), (0.0, 1.0)]
    cells = []
    for e in eqs:
        for sa, sb in splits:
            for B in (Bs if sb > 0 else [None]):
                w = {A: e * sa, "cash": 1 - e}
                if B:
                    w[B] = e * sb
                w = {k: v for k, v in w.items() if v > 1e-12}
                st = cell_stats(w, px, dates, s0, e0)
                cells.append({"e": e, "split": f"{int(sa*100)}:{int(sb*100)}", "B": B, **st})
    best = {}
    for cap in (25, 35, 50):
        ok = [c for c in cells if c["p95"] <= cap]
        best[cap] = {"overall": max(ok, key=lambda c: c["cagr_at"]) if ok else None,
                     "per_B": {B: max([c for c in ok if c["B"] in (B, None)], key=lambda c: c["cagr_at"], default=None)
                               for B in Bs}}
    return {"anchor_2017-01_2026-06": anchor, "anchor_alt_start_2016-12": anchor_alt,
            "n_cells": len(cells), "best": best, "cells": cells}


# ----------------------------------------------------------------------------- RP-03
def rp03():
    r = pd.concat({s: load_tri(s).pct_change() for s in IDX}, axis=1)
    out = {}
    for nm, (a, b) in {"2008-01..2009-03": ("2008-01-01", "2009-03-31"), "2018-01..2018-12": ("2018-01-01", "2018-12-31"),
                       "2020-01..2020-06": ("2020-01-01", "2020-06-30"),
                       "2024-09..2026-06": ("2024-09-01", "2026-06-30")}.items():
        w = r.loc[a:b]
        out[nm] = {s: round(float(w["midcap150_momentum50"].corr(w[s])), 4) for s in IDX[1:]}
    return out


# ----------------------------------------------------------------------------- sizing run 2
W0, W1 = pd.Timestamp("2019-03-01"), pd.Timestamp("2024-06-28")


def arb_daily(dates):
    s, _ = load_nav("119771")
    s = s.reindex(s.index.union(dates)).ffill().reindex(dates)
    return s.pct_change().fillna(0.0)


def cash_share(base):
    P = base["plog"]
    g = P.groupby("date").agg(cash=("cash", "first"), equity=("equity", "first"))
    return (g.cash / g.equity)


def path_series(d, cshare):
    nav = d["nav"].astype(float)
    a = arb_daily(nav.index)
    c = cshare.reindex(nav.index).fillna(1.0)  # no position row -> all cash
    cprev = c.shift(1).fillna(1.0)
    L = d["ledger"]
    bt = {"equity_curve": [{"date": str(t.date()), "equity": float(v)} for t, v in nav.items()],
          "trades": [{"exit_date": str(pd.Timestamp(x).date()), "pnl": float(p)} for x, p in zip(L.exit_date, L.net_pnl)]}
    at = pd.Series([e["equity"] for e in after_tax_curve(bt)], index=nav.index)
    r = nav.pct_change()
    rat = at.pct_change()
    rp = r + cprev * a                    # pre-tax book + idle cash in arbitrage
    rpat = rat + cprev * a * (1 - 0.125)  # after-tax
    m = (nav.index > W0) & (nav.index <= W1)  # NAV anchored at the first session >= 2019-03-01
    first = nav.index[nav.index >= W0][0]
    m = (nav.index > first) & (nav.index <= W1)
    return {"rp": rp[m], "rpat": rpat[m], "a": a[m]}


def weekly(r):
    nav = pd.concat([pd.Series([1.0], index=[r.index[0] - pd.Timedelta(days=1)]), (1 + r).cumprod()])
    w = nav.resample("W-FRI").last().pct_change().dropna()
    return w.to_numpy()


def stats(r):
    days = (r.index[-1] - r.index[0]).days + 1
    cagr = ((1 + r).prod() ** (365.25 / days) - 1) * 100
    sh = r.mean() / r.std() * math.sqrt(252)
    return cagr, sh


def scaled(ps, k, which):
    return k * ps[which] + (1 - k) * ps["a"] * (1 - 0.125)


def med_p95(paths, k, which):
    return float(np.median([boot_p95(weekly(scaled(ps, k, which)), 156, 8) for ps in paths]))


def sizing():
    def load(cfg):
        base = pickle.load(open(SIZ / f"{cfg}__base.pkl", "rb"))
        cs = cash_share(base)
        return [path_series(pickle.load(open(SIZ / f"{cfg}__p{i}.pkl", "rb")), cs) for i in range(20)]

    A = load("cap_a")
    out = {}
    for cfg in ("cap_bf100", "cap_bf125", "cap_bf150"):
        Bp = load(cfg)
        res = {}
        for basis in ("rp", "rpat"):  # p95 on pre-tax r' (primary, literal) vs on after-tax series (variant)
            pa, pb = med_p95(A, 1.0, basis), med_p95(Bp, 1.0, basis)
            hi, lo_paths = ("cap_a", A) if pa > pb else (cfg, Bp)
            target = min(pa, pb)
            scal = A if pa > pb else Bp
            lo, hi_k = 0.0, 1.0
            for _ in range(30):
                mid = (lo + hi_k) / 2
                if med_p95(scal, mid, basis) > target:
                    hi_k = mid
                else:
                    lo = mid
            k = (lo + hi_k) / 2
            kA = k if pa > pb else 1.0
            kB = 1.0 if pa > pb else k
            dc, ds, ds_pre, ca, cb, sa, sb = [], [], [], [], [], [], []
            for x, y in zip(A, Bp):
                c1, s1 = stats(scaled(x, kA, "rpat"))
                c2, s2 = stats(scaled(y, kB, "rpat"))
                _, s1p = stats(scaled(x, kA, "rp"))
                _, s2p = stats(scaled(y, kB, "rp"))
                dc.append(c2 - c1); ds.append(s2 - s1); ds_pre.append(s2p - s1p)
                ca.append(c1); cb.append(c2); sa.append(s1); sb.append(s2)
            q = lambda v: [round(float(np.percentile(v, p)), 4) for p in (50, 5, 95)]
            res[basis] = {"p95_med_cap_a": round(pa, 3), f"p95_med_{cfg}": round(pb, 3), "scaled": hi,
                          "k": round(k, 4), "p95_after_scaling": round(med_p95(scal, k, basis), 3),
                          "cagr_at_cap_a": q(ca), f"cagr_at_{cfg}": q(cb), "sharpe_at_cap_a": q(sa),
                          f"sharpe_at_{cfg}": q(sb), "d_cagr_at": q(dc), "d_sharpe_at": q(ds),
                          "d_sharpe_pretax": q(ds_pre)}
        out[cfg] = res
    return out


# ----------------------------------------------------------------------------- RP-01
def parse_start(s):
    s = str(s)
    if len(s) == 4:
        return pd.Timestamp(f"{s}-01-01")
    if len(s) == 7:
        return pd.Timestamp(f"{s}-01")
    return pd.Timestamp(s)


def parse_end(s):
    s = str(s)
    if len(s) == 4:
        return pd.Timestamp("2026-06-30") if s == "2026" else pd.Timestamp(f"{s}-12-31")
    if len(s) == 7:
        return pd.Timestamp(f"{s}-01") + pd.offsets.MonthEnd(0)
    return pd.Timestamp(s)


def rp01():
    d = pd.read_csv(ROOT / "diagnostics/research/2026-12_index_sleeve/rp01_extraction.csv", dtype=str)
    d = d[d.scorable.str.strip().str.lower() == "yes"].copy()
    ppy = {"daily": 252, "weekly": 52, "monthly": 12}
    rows = []
    for _, x in d.iterrows():
        s, e = parse_start(x.window_start), parse_end(x.window_end)
        f = str(x.frequency).strip().lower()
        if f == "daily":
            n = int(np.busday_count(s.date(), (e + pd.Timedelta(days=1)).date()))
        elif f == "weekly":
            n = int(((e - s).days + 1) // 7)
        else:
            n = (e.year - s.year) * 12 + e.month - s.month + 1
        sr = float(x.sharpe_candidate)
        base = float(x.sharpe_baseline) if pd.notna(x.sharpe_baseline) and str(x.sharpe_baseline).strip() else None
        srh = base + 0.5 * (sr - base) if base is not None else 0.5 * sr
        yrs = ((e - s).days + 1) / 365.25
        t = float(x.alpha_t) if pd.notna(x.alpha_t) and str(x.alpha_t).strip() else sr * math.sqrt(yrs)
        sk = float(x["skew"]) if pd.notna(x["skew"]) and str(x["skew"]).strip() else 0.0
        ku = float(x["kurtosis"]) if pd.notna(x["kurtosis"]) and str(x["kurtosis"]).strip() else 3.0
        rows.append({"id": x.id, "sr": sr, "srh": srh, "base": base, "ppy": ppy[f], "n": n, "t": t, "skew": sk,
                     "kurt": ku, "years": yrs})
    R = pd.DataFrame(rows)
    R["sp"] = R.sr / np.sqrt(R.ppy)
    R["sph"] = R.srh / np.sqrt(R.ppy)
    var_raw = float(R.sp.var(ddof=1))
    var_h = float(R.sph.var(ddof=1))
    out = {"n_scorable": len(R), "lifetime_n_trials": lifetime_n_trials(), "var_pp_raw": var_raw,
           "var_pp_haircut": var_h, "t_gt_3": int((R.t > 3).sum()),
           "t_gt_3_ids": R[R.t > 3].id.tolist(), "n_with_baseline": int(R.base.notna().sum())}
    for N in (141, 80, 111):
        for lab, col, var in (("raw", "sp", var_raw), ("haircut", "sph", var_h), ("haircut_rawvar", "sph", var_raw)):
            dsr = [deflated_sharpe_ratio(v, n, skewness=sk, kurtosis=ku, n_trials=N, sharpe_variance=var)
                   for v, n, sk, ku in zip(R[col], R["n"], R["skew"], R["kurt"])]
            out[f"pass_N{N}_{lab}"] = int(sum(1 for q in dsr if q == q and q > 0.95))
            if N == 141 and lab == "raw":
                out["dsr_raw_N141_top5"] = sorted([(R.id[i], round(q, 4)) for i, q in enumerate(dsr)],
                                                  key=lambda z: -z[1])[:5]
    out["sr0_N141_annualised_daily"] = expected_max_sharpe(141, var_raw) * math.sqrt(252)
    out["sr0_N141_per_period"] = expected_max_sharpe(141, var_raw)
    out["ddof0_variant_sr0_ann"] = expected_max_sharpe(141, float(R.sp.var(ddof=0))) * math.sqrt(252)
    out["max_sr_annual"] = float(R.sr.max())
    return out


if __name__ == "__main__":
    # sanity: cached bootstrap equals boot_dd
    from explore_blend_drawdown_sizing import boot_dd
    rr = np.random.default_rng(1).normal(0.002, 0.03, 250)
    assert abs(boot_p95(rr, 156, 8) - float(np.percentile(boot_dd(rr, 156, 8), 95))) < 1e-9
    res = {}
    res["rp08"] = rp08()
    res["rp03"] = rp03()
    res["rp01"] = rp01()
    res["rp02"] = rp02(res["rp08"]["feed_td_pct"])
    res["sizing"] = sizing()
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "rp02"}, indent=1, default=str))
    r2 = {k: v for k, v in res["rp02"].items() if k != "cells"}
    print(json.dumps(r2, indent=1, default=str))
