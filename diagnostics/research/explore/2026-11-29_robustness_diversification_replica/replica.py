"""Blind replica of the 2026-11-29 robustness/diversification measurements.

Written from SPEC.md only. Does not import the study pipeline. Holdout: nothing after 2024-06-28/30.
Run: python diagnostics/research/explore/2026-11-29_robustness_diversification_replica/replica.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
OUT = Path(__file__).resolve().parent / "replica_results.json"

CUT = pd.Timestamp("2024-06-28")
N = 10_000
rng = np.random.default_rng(20261129 + 7)  # replica's own seed


def trunc(s):
    s = s.copy()
    s.index = pd.to_datetime(s.index).normalize()
    return s[s.index <= CUT].sort_index()


def win(s, a, b):
    return s[(s.index >= pd.Timestamp(a)) & (s.index <= pd.Timestamp(b))]


def weekly(nav):
    return nav.resample("W-FRI").last().pct_change().dropna()


def maxdd(r):
    nav = np.concatenate([[1.0], np.cumprod(1 + np.asarray(r, float))])
    return float(np.max(1 - nav / np.maximum.accumulate(nav)) * 100)


def maxdd_rows(R):
    """R: (n_draws, h) returns -> max DD % per row."""
    nav = np.concatenate([np.ones((R.shape[0], 1)), np.cumprod(1 + R, axis=1)], axis=1)
    return np.max(1 - nav / np.maximum.accumulate(nav, axis=1), axis=1) * 100


def sb_idx(T, h, L, n, rng):
    idx = np.empty((n, h), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, n)
    for j in range(1, h):
        jump = rng.random(n) < 1.0 / L
        idx[:, j] = np.where(jump, rng.integers(0, T, n), (idx[:, j - 1] + 1) % T)
    return idx


def pct(x, q):
    return float(np.nanpercentile(x, q))


# ---------------------------------------------------------------- load
navs = pd.read_pickle(ROOT / ".cache/robust_sizing/navs.pkl")
swing = trunc(navs["swing"])
mom = trunc(navs["momentum"])
W0, W1 = "2019-03-01", "2024-06-28"

res = {"meta": {"seed": 20261129 + 7, "draws": N}}

# ---------------------------------------------------------------- R1
rm = win(mom, W0, W1).pct_change().dropna()
rs = win(swing, W0, W1).pct_change().dropna()
dts = rm.index.intersection(rs.index)
r = 0.7 * rm.loc[dts] + 0.3 * rs.loc[dts]
vol = r.rolling(20).std().shift(1) * np.sqrt(252)
expo = np.minimum(1.0, 0.11 / vol).where(vol.notna(), 1.0)
blend_r = expo * r + (1 - expo) * 0.06 / 252
blend_nav = (1 + blend_r).cumprod()


def leg_trades(df, tcol, pcol, nav):
    df = df.copy()
    df["entry_date"] = pd.to_datetime(df["entry_date"]).dt.normalize()
    df["exit_date"] = pd.to_datetime(df["exit_date"]).dt.normalize()
    df = df[(df.entry_date >= pd.Timestamp(W0)) & (df.exit_date <= CUT)]
    den = []
    for e in df.entry_date:
        prior = nav[nav.index < e]
        den.append(prior.iloc[-1] if len(prior) else np.nan)
    df["g"] = df[pcol].values / np.array(den)
    df["tk"] = df[tcol]
    return df[["tk", "entry_date", "exit_date", "g"]]


sl = navs["swing_ledger"]
sw_tr = leg_trades(sl[sl.reason != "eos"], "tkr", "net_pnl", swing)
mo_tr = leg_trades(navs["momentum_trades"], "ticker", "pnl", mom)


def expo_at(d):
    e = expo[expo.index <= d]
    return float(e.iloc[-1]) if len(e) else 1.0  # before first exposure date -> 1 (ambiguity A3)


bl = pd.concat([
    mo_tr.assign(g=[0.7 * expo_at(d) * g for d, g in zip(mo_tr.entry_date, mo_tr.g)]),
    sw_tr.assign(g=[0.3 * expo_at(d) * g for d, g in zip(sw_tr.entry_date, sw_tr.g)]),
])
books = {
    "swing": (swing, sw_tr),
    "0001": (mom, mo_tr),
    "blend_vt11": (blend_nav, bl),
}
res["R1"] = {}
for name, (nav, tr) in books.items():
    tr = tr.sort_values(["exit_date", "entry_date", "tk"], kind="mergesort")
    g = tr.g.to_numpy(float)
    perm = np.array([rng.permutation(g) for _ in range(N)])
    dd_perm = maxdd_rows(perm)
    tw_perm = np.prod(1 + perm, axis=1)
    navw = win(nav, W0, W1)
    wk = weekly(navw).to_numpy()
    T = len(wk)
    out = {
        "n_trades": int(len(g)),
        "orig_dd": maxdd(g),
        "perm_dd_p50": pct(dd_perm, 50),
        "perm_dd_p95": pct(dd_perm, 95),
        "terminal_wealth_orig": float(np.prod(1 + g)),
        "terminal_wealth_perm_min": float(tw_perm.min()),
        "terminal_wealth_perm_max": float(tw_perm.max()),
        "terminal_wealth_perm_spread": float(tw_perm.max() - tw_perm.min()),
        "n_weeks": int(T),
    }
    for h, tag in [(T, "full"), (156, "h156")]:
        idx = sb_idx(T, h, 8, N, rng)
        d = maxdd_rows(wk[idx])
        out[f"boot_{tag}_dd_p50"] = pct(d, 50)
        out[f"boot_{tag}_dd_p95"] = pct(d, 95)
    out["nav_terminal_ratio"] = float(navw.iloc[-1] / navw.iloc[0])
    res["R1"][name] = out
    print("R1", name, out)

# ---------------------------------------------------------------- R2
sw17 = trunc(pd.read_pickle(ROOT / ".cache/robustness_div/swing_2017-01-01.pkl")["nav"])


def sharpe_rows(X):
    return X.mean(axis=1) / X.std(axis=1, ddof=1) * np.sqrt(252)


res["R2"] = {}
for name, nav in [("0001", mom), ("swing", sw17)]:
    d = win(nav, "2017-01-01", W1).pct_change().dropna()
    parts = {"IS": win(d, "2017-01-01", "2019-02-28").to_numpy(), "OOS": win(d, W0, W1).to_numpy()}
    out, draws = {}, {}
    for p, x in parts.items():
        sh = float(x.mean() / x.std(ddof=1) * np.sqrt(252))
        idx = sb_idx(len(x), len(x), 40, N, rng)
        draws[p] = sharpe_rows(x[idx])
        out[p] = {"n": len(x), "sharpe": sh, "ci_lo": pct(draws[p], 2.5), "ci_hi": pct(draws[p], 97.5)}
    ratio = draws["OOS"] / draws["IS"]
    out["ratio_point"] = out["OOS"]["sharpe"] / out["IS"]["sharpe"]
    out["ratio_ci_lo"] = pct(ratio, 2.5)
    out["ratio_p50"] = pct(ratio, 50)
    out["ratio_ci_hi"] = pct(ratio, 97.5)
    res["R2"][name] = out
    print("R2", name, out)

# ---------------------------------------------------------------- R3
def read_tri(fn):
    t = pd.read_csv(ROOT / "diagnostics/research/benchmarks/tri" / fn, parse_dates=["date"])
    return trunc(t.set_index("date")["tri"].astype(float))


mm50 = read_tri("nifty_midcap150_momentum_50_tri.csv")
n500 = read_tri("nifty_500_tri.csv")
lh = trunc(pd.read_pickle(ROOT / ".cache/robustness_div/lh.pkl")["2024-06-30"])


def read_mf(code):
    j = json.loads((ROOT / f".cache/arbitrage_nav/{code}.json").read_text())
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in j["data"]})
    return trunc(s)


kot, ici = read_mf(119771), read_mf(120364)
R3A, R3B = "2017-01-01", W1
mdates = win(mom, R3A, R3B).index


def onto(s, dates):
    return s.reindex(s.index.union(dates)).ffill().reindex(dates)


idx_r = (onto(mm50, mdates).pct_change() - 0.003 / 252).fillna(0.0)  # day-1 NaN -> 0 (ambiguity)
arb_r = (onto(kot, mdates).pct_change().fillna(0) + onto(ici, mdates).pct_change().fillna(0)) / 2
reb_days = set()
for y in range(mdates[0].year, mdates[-1].year + 1):
    c = mdates[mdates <= pd.Timestamp(f"{y}-03-31")]
    c = c[c.year == y]
    if len(c):
        reb_days.add(c[-1])
a_i, a_a, mixv = 0.6, 0.4, []
for d in mdates:
    a_i *= 1 + idx_r.loc[d]
    a_a *= 1 + arb_r.loc[d]
    tot = a_i + a_a
    mixv.append(tot)
    if d in reb_days:
        a_i, a_a = 0.6 * tot, 0.4 * tot
mix = pd.Series(mixv, index=mdates)

series = {"swing": swing, "0001": mom, "long_horizon": lh, "mm50_tri": mm50, "mix_60_40": mix}
wk_all = {k: weekly(win(v, R3A, R3B)) for k, v in series.items()}
n500w = weekly(win(n500, R3A, R3B))


def corr_rows(A, B):
    a = A - A.mean(axis=1, keepdims=True)
    b = B - B.mean(axis=1, keepdims=True)
    with np.errstate(invalid="ignore", divide="ignore"):
        return (a * b).sum(1) / np.sqrt((a * a).sum(1) * (b * b).sum(1))


def rankdata_rows(X):
    return np.apply_along_axis(stats.rankdata, 1, X)


res["R3"] = {}
keys = list(series)
for i in range(len(keys)):
    for j in range(i + 1, len(keys)):
        ka, kb = keys[i], keys[j]
        df = pd.concat([wk_all[ka].rename("a"), wk_all[kb].rename("b"), n500w.rename("m")], axis=1)
        df = df.dropna(subset=["a", "b"])
        a, b = df.a.to_numpy(), df.b.to_numpy()
        down = (df.m < -0.02).to_numpy()  # NaN m -> not a down week
        T = len(a)
        pear = float(np.corrcoef(a, b)[0, 1])
        spear = float(stats.spearmanr(a, b)[0])
        pdn = float(np.corrcoef(a[down], b[down])[0, 1])
        idx = sb_idx(T, T, 8, N, rng)
        A, B, D = a[idx], b[idx], down[idx]
        bp = corr_rows(A, B)
        bs = corr_rows(rankdata_rows(A), rankdata_rows(B))
        bd = np.empty(N)
        for k in range(N):
            m = D[k]
            bd[k] = np.corrcoef(A[k, m], B[k, m])[0, 1] if m.sum() >= 3 else np.nan
        idx2 = sb_idx(T, 156, 8, N, rng)
        ddA, ddB = maxdd_rows(a[idx2]), maxdd_rows(b[idx2])
        ddC = maxdd_rows(0.5 * a[idx2] + 0.5 * b[idx2])
        sa, sb_ = a.std(ddof=1), b.std(ddof=1)
        sc = np.sqrt(0.25 * sa**2 + 0.25 * sb_**2 + 0.5 * pear * sa * sb_)
        p95a, p95b = pct(ddA, 95), pct(ddB, 95)
        out = {
            "n_weeks": T, "pearson": pear, "pearson_ci": [pct(bp, 2.5), pct(bp, 97.5)],
            "spearman": spear, "spearman_ci": [pct(bs, 2.5), pct(bs, 97.5)],
            "down_n": int(down.sum()), "down_pearson": pdn,
            "down_pearson_ci": [pct(bd, 2.5), pct(bd, 97.5)],
            "down_draws_nan": int(np.isnan(bd).sum()),
            "dd156_p95_a": p95a, "dd156_p95_b": p95b, "dd156_p95_combo": pct(ddC, 95),
            "dd156_p95_combo_theory": (0.5 * p95a + 0.5 * p95b) * sc / (0.5 * sa + 0.5 * sb_),
        }
        res["R3"][f"{ka}|{kb}"] = out
        print("R3", ka, kb, {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()})

# ---------------------------------------------------------------- R4
from run_bhanushali_path1 import corrected_universe  # noqa: E402
from nq.data.membership import load_membership  # noqa: E402

uni = corrected_universe()
mem = load_membership()
PC = pd.Timestamp("2024-06-30")
closes, dv = {}, {}
for t, df in uni.items():
    df = df.copy()
    df.index = pd.to_datetime(df.index).normalize()
    df = df[df.index <= PC].sort_index()
    df = df[~df.index.duplicated(keep="last")]
    if df.empty:
        continue
    closes[t] = df["Close"]
    # ADV over the ticker's own sessions (ambiguity A14)
    dv[t] = (df["Close"] * df["Volume"]).rolling(20, min_periods=10).mean()
C = pd.DataFrame(closes).sort_index()
ADV = pd.DataFrame(dv).reindex(C.index)
cal = C.index[C.notna().sum(axis=1) >= 100]
C = C.reindex(cal)
ADV = ADV.reindex(cal)
Cff = C.ffill()
RANK = pd.read_pickle(ROOT / ".cache/robustness_div/rank0001.pkl")
RANK.index = pd.to_datetime(RANK.index).normalize()
RANK = RANK[RANK.index <= PC].sort_index()


def is_member(t, d):
    dd = d.date()
    return any(a <= dd <= b for a, b in mem.get(t, []))


def slip(adv):
    if pd.notna(adv) and adv >= 50e7:
        return 0.0005
    if pd.notna(adv) and adv >= 5e7:
        return 0.0022
    return 0.0040


calS = pd.Series(cal, index=cal)
form = {
    "weekly": pd.DatetimeIndex(calS.groupby(calS.dt.to_period("W-FRI")).last().values),
    "monthly": pd.DatetimeIndex(calS.groupby(calS.dt.to_period("M")).last().values),
}
P_ = {"weekly": 52, "monthly": 12}


def nav_asof(d):
    return float(mom[mom.index <= d].iloc[-1])


res["R4"] = {}
for freq, F in form.items():
    F = list(F)
    rows, prevD = [], {}
    for k in range(1, len(F) - 1):
        t0, t, t1 = F[k - 1], F[k], F[k + 1]
        if t < pd.Timestamp("2019-01-01") or t1 > PC:
            continue
        ct0, ct = C.loc[t0], C.loc[t]
        ok = ct0.notna() & ct.notna()
        names = [n for n in ok.index[ok] if is_member(n, t)]
        prior = ct[names] / ct0[names] - 1
        nxt = Cff.loc[t1, names] / ct[names] - 1
        rk = prior.rank(method="first")
        dec = pd.qcut(rk, 10, labels=False)
        bot = list(dec.index[dec == 0])
        top = list(dec.index[dec == 9])
        g_b, g_t, g_u = nxt[bot].mean(), nxt[top].mean(), nxt.mean()
        legs = {}
        for leg, D in [("bot", bot), ("top", top)]:
            tau = 1.0 if leg not in prevD else 1 - len(set(D) & prevD[leg]) / len(D)
            pc = np.mean([0.0013 + slip(ADV.at[t, n]) for n in D])
            legs[leg] = (tau, 2 * tau * pc)
            prevD[leg] = set(D)
        # addendum: 0001 ranker spread (no membership filter -- addendum does not ask for one)
        rrow = RANK[RANK.index <= t]
        rk_sp, rk_n = np.nan, 0
        if len(rrow):
            sc = rrow.iloc[-1].dropna()
            sc = sc[[n for n in sc.index if n in C.columns and pd.notna(C.at[t, n])]]
            rk_n = len(sc)
            if rk_n >= 20:
                rd = pd.qcut(sc.rank(method="first"), 10, labels=False)
                nx = Cff.loc[t1, sc.index] / C.loc[t, sc.index] - 1
                rk_sp = nx[rd.index[rd == 9]].mean() - nx[rd.index[rd == 0]].mean()
        rows.append({
            "rk_spread": rk_sp, "rk_n": rk_n,
            "t": t, "n_uni": len(names), "spread": g_b - g_t, "lo": g_b - g_u,
            "tau_bot": legs["bot"][0], "tau_top": legs["top"][0],
            "cost_bot": legs["bot"][1], "cost_top": legs["top"][1],
            "book": nav_asof(t1) / nav_asof(t) - 1,
        })
    df = pd.DataFrame(rows)
    P = P_[freq]

    def fric(ret, cost):
        g = ret.mean() * P
        c = cost.mean() * P
        tax = 0.208 * max(g - c, 0)
        return g, c, tax, bool(g > c + tax)

    def tstat(x):
        return float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))))

    gs, cs, ts, vs = fric(df.spread, df.cost_bot + df.cost_top)
    gl, cl, tl, vl = fric(df.lo, df.cost_bot)
    out = {
        "n_periods": int(len(df)), "first_t": str(df.t.iloc[0].date()), "last_t": str(df.t.iloc[-1].date()),
        "mean_universe_n": float(df.n_uni.mean()),
        "spread": {"mean_pct": float(df.spread.mean() * 100), "t": tstat(df.spread),
                   "annual_gross": gs, "annual_cost": cs, "tax": ts, "clears": vs,
                   "tau_bot": float(df.tau_bot.mean()), "tau_top": float(df.tau_top.mean())},
        "long_only": {"mean_pct": float(df.lo.mean() * 100), "t": tstat(df.lo),
                      "annual_gross": gl, "annual_cost": cl, "tax": tl, "clears": vl,
                      "tau_bot": float(df.tau_bot.mean())},
        "corr_spread_vs_0001": float(np.corrcoef(df.spread, df.book)[0, 1]),
    }
    rk = df.dropna(subset=["rk_spread"])
    out["ranker_addendum"] = {
        "n_periods": int(len(rk)),
        "first_t": str(rk.t.iloc[0].date()), "last_t": str(rk.t.iloc[-1].date()),
        "mean_names": float(rk.rk_n.mean()),
        "ranker_spread_mean_pct": float(rk.rk_spread.mean() * 100),
        "corr_reversal_vs_ranker": float(np.corrcoef(rk.spread, rk.rk_spread)[0, 1]),
    }
    res["R4"][freq] = out
    print("R4", freq, out)

OUT.write_text(json.dumps(res, indent=2, default=str))
print("wrote", OUT)
