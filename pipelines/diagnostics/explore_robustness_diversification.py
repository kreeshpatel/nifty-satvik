"""MEASUREMENT: robustness and diversification of existing books (owner request 2026-11-29).

1. trade-order reshuffle vs stationary block bootstrap (swing, 0001, blend at 11%)
2. IS (2017-01..2019-02) / OOS (2019-03..2024-06) Sharpe ratio with bootstrap intervals (0001, swing)
3. weekly correlation + diversification map (swing, 0001, long_horizon, MM50 TRI, 60/40 index/arbitrage)
4. short-term reversal feasibility bound on the PIT Nifty 500 (no strategy)

Method, formulas and fixed reading rules: diagnostics/research/explore/2026-11-29_robustness_diversification.md
(committed before this script produced any result). No trial, screen, sealed read or live change. Every return series
that enters a statistic passes nq.research.holdout.assert_pre_holdout.

    python pipelines/diagnostics/explore_robustness_diversification.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "research"),
                str(ROOT / "pipelines" / "diagnostics"), str(ROOT / "pipelines" / "lifecycle")]
import core as C  # noqa: E402
import explore_blend_drawdown_sizing as B  # noqa: E402
from nq.research.holdout import assert_pre_holdout  # noqa: E402

CACHE = ROOT / ".cache" / "robustness_div"
TRI_DIR = ROOT / "diagnostics" / "research" / "benchmarks" / "tri"
OUT_JSON = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_robustness_diversification.json"
EXPORT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_robustness_diversification_inputs"
SEED = 20261129
N = 10_000
CUT = pd.Timestamp("2024-06-28")
COMMON = (pd.Timestamp("2019-03-01"), CUT)
IS_WIN = (pd.Timestamp("2017-01-01"), pd.Timestamp("2019-02-28"))
OOS_WIN = (pd.Timestamp("2019-03-01"), CUT)
FULL_WIN = (pd.Timestamp("2017-01-01"), CUT)
TER_INDEX = 0.0030
LEG_BASE = 0.0003 + 0.001                       # config.py:47-48 brokerage + STT, per leg-side
STCG = 0.20 * 1.04


def guard(s, what):
    assert_pre_holdout(s, what=what)
    return s


def win(s: pd.Series, a, b) -> pd.Series:
    s = s.copy()
    s.index = pd.DatetimeIndex(s.index).normalize()
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s[(s.index >= a) & (s.index <= b)]


def sharpe(r) -> float:
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


def maxdd(r) -> float:
    return C._path_stats(np.asarray(r, float))[1]


def boot_idx(T: int, h: int, n: int, block: float, seed: int) -> np.ndarray:
    """Politis-Romano stationary bootstrap indices (same rule as B.boot_dd)."""
    rng = np.random.default_rng(seed)
    idx = np.empty((n, h), dtype=np.int64)
    idx[:, 0] = rng.integers(0, T, n)
    jump = rng.random((n, h)) < 1.0 / block
    fresh = rng.integers(0, T, (n, h))
    for k in range(1, h):
        idx[:, k] = np.where(jump[:, k], fresh[:, k], (idx[:, k - 1] + 1) % T)
    return idx


def dd_rows(r: np.ndarray) -> np.ndarray:
    """Max drawdown % of each row of a (n, h) return matrix."""
    nav = np.concatenate([np.ones((r.shape[0], 1)), np.cumprod(1 + r, axis=1)], axis=1)
    return (1 - nav / np.maximum.accumulate(nav, axis=1)).max(axis=1) * 100


def pc(v, ps=(50, 95)) -> dict:
    return {f"p{p}": round(float(np.percentile(v, p)), 2) for p in ps}


# ============================================================================================ inputs
def swing_from(start: str) -> dict:
    """The live swing book's engine, exactly as nq.lab.runs.replay, but with an arbitrary start (lab refuses < 2019)."""
    f = CACHE / f"swing_{start}.pkl"
    if f.exists():
        return pd.read_pickle(f)
    from nq.lab import runs as L
    from nq.data.membership import load_membership
    R94, live, load_demerger_rows, corrected_universe = L._engine()
    cfg = L.normalize_config({})
    cut = L.cut_universe(corrected_universe())
    L.assert_within_cut(cut)
    P = R94.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None)
    events = R94.build_demerger_events(cut, load_demerger_rows(), **{**live["LIVE_PREP"], "as_of": as_of})
    kw = {**L.engine_kwargs({}), "start": start}
    ledger: list = []
    out = R94.backtest(P, load_membership(), ledger=ledger, a_grade=R94.grade_a_entries(P) if cfg["grade_gate"] else None,
                       **kw, demerger_events=events, position_log=[], event_log=[])
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[nav.index >= pd.Timestamp(start)]
    res = {"nav": nav, "ledger": pd.DataFrame(ledger)}
    CACHE.mkdir(parents=True, exist_ok=True)
    pd.to_pickle(res, f)
    return res


def tri(name: str) -> pd.Series:
    s = pd.read_csv(TRI_DIR / f"{name}.csv", parse_dates=["date"]).set_index("date")["tri"].astype(float)
    return s.sort_index()


def sixty_forty(cal: pd.DatetimeIndex) -> pd.Series:
    """60% index fund (MM50 TRI less TER) / 40% arbitrage fund (mean Kotak+ICICI arb NAV return); reset each 31-Mar."""
    import explore_tax_mc_amendments as AM
    navs = AM.fetch_navs()
    r_idx = tri("nifty_midcap150_momentum_50_tri").reindex(cal).ffill().pct_change().fillna(0.0) - TER_INDEX / 252
    arb = [navs[k]["series"].reindex(cal.union(navs[k]["series"].index)).ffill().reindex(cal).pct_change()
           for k in ("kotak_arb", "icici_arb")]
    r_arb = pd.concat(arb, axis=1).mean(axis=1).fillna(0.0)
    resets = {cal[cal <= pd.Timestamp(f"{y}-03-31")][-1] for y in range(cal[0].year, cal[-1].year + 1)
              if (cal <= pd.Timestamp(f"{y}-03-31")).any() and pd.Timestamp(f"{y}-03-31") >= cal[0]}
    vi, va, out = 0.6, 0.4, []
    for d in cal:
        vi, va = vi * (1 + r_idx[d]), va * (1 + r_arb[d])
        out.append(vi + va)
        if d in resets:
            tot = vi + va
            vi, va = 0.6 * tot, 0.4 * tot
    nav = pd.Series(out, index=cal)
    return nav / nav.iloc[0]


def rank_pivot_0001() -> pd.DataFrame:
    f = CACHE / "rank0001.pkl"
    if f.exists():
        return pd.read_pickle(f)
    import run_0001_xsec_momentum as M
    from nq.data.membership import load_membership
    from nq.universe import build_universe
    from run_bhanushali_path1 import corrected_universe
    p = M.add_signals(build_universe(corrected_universe(), load_membership(), start=M.START, end="2024-06-30"))
    b = p[p["ticker"].isin(p.loc[p["size_band"] == M.BAND, "ticker"].unique())].copy()
    b["rank"] = np.where(b["eligible"] & (b["size_band"] == M.BAND) & b["nms"].notna(), b["nms"], np.nan)
    b["date"] = pd.to_datetime(b["date"])
    pv = b[b["date"] <= CUT].pivot_table(index="date", columns="ticker", values="rank", aggfunc="last")
    pd.to_pickle(pv, f)
    return pv


# ============================================================================================ part 1
def trades_g(book: str, d: dict, expo: pd.Series | None = None) -> pd.DataFrame:
    a, b = COMMON
    if book == "swing":
        t = d["swing_ledger"].copy()
        t = t[t["reason"] != "eos"].rename(columns={"tkr": "ticker", "net_pnl": "pnl"})
        nav = d["swing"]
    else:
        t = d["momentum_trades"].copy()
        nav = d["momentum"]
    t["ed"], t["xd"] = pd.to_datetime(t["entry_date"]).dt.normalize(), pd.to_datetime(t["exit_date"]).dt.normalize()
    t = t[(t["ed"] >= a) & (t["xd"] <= b)].copy()
    nv = win(nav, pd.Timestamp("2016-01-01"), b)
    t["eq"] = [float(nv[nv.index < e].iloc[-1]) for e in t["ed"]]
    t["g"] = t["pnl"].astype(float) / t["eq"]
    if expo is not None:
        w = 0.70 if book == "momentum" else 0.30
        ex = expo.sort_index()
        t["g"] = w * np.array([float(ex[ex.index <= e].iloc[-1]) if (ex.index <= e).any() else 1.0 for e in t["ed"]]) * t["g"]
    return t.sort_values(["xd", "ed", "ticker"])[["ticker", "ed", "xd", "pnl", "eq", "g"]].reset_index(drop=True)


def reshuffle(g: np.ndarray, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    orig_dd = maxdd(g)
    term = float(np.prod(1 + g))
    dds, terms = np.empty(N), np.empty(N)
    for s in range(0, N, 1000):
        m = np.stack([g[rng.permutation(len(g))] for _ in range(min(1000, N - s))])
        dds[s:s + len(m)] = dd_rows(m)
        terms[s:s + len(m)] = np.exp(np.log1p(m).sum(axis=1))
    return {"n_trades": int(len(g)), "terminal_original": round(term, 6),
            "terminal_shuffle_min": round(float(terms.min()), 6), "terminal_shuffle_max": round(float(terms.max()), 6),
            "terminal_max_rel_spread": float((terms.max() - terms.min()) / term),
            "maxdd_original_order": round(orig_dd, 2), "maxdd_shuffle": pc(dds),
            "original_percentile_in_shuffles": round(float((dds < orig_dd).mean() * 100), 1)}


def part1(d: dict) -> dict:
    sw, mo = win(d["swing"], *COMMON), win(d["momentum"], *COMMON)
    r11, expo11 = C.vol_target_blend(mo.pct_change().dropna(), sw.pct_change().dropna(), target=0.11)
    navs = {"swing": sw, "0001": mo, "blend_vt11": B.to_nav(r11)}
    tr = {"swing": trades_g("swing", d), "0001": trades_g("momentum", d)}
    tr["blend_vt11"] = pd.concat([trades_g("momentum", d, expo11), trades_g("swing", d, expo11)]).sort_values(["xd", "ed", "ticker"]).reset_index(drop=True)
    out = {}
    for i, (k, nav) in enumerate(navs.items()):
        guard(nav, f"{k} nav")
        w = C.weekly_returns(nav).to_numpy()
        res = reshuffle(tr[k]["g"].to_numpy(float), SEED + i)
        res["actual_book_terminal"] = round(float(nav.iloc[-1] / nav.iloc[0]), 6)
        res["actual_book_weekly_maxdd"] = round(maxdd(w), 2)
        res["actual_book_daily_maxdd"] = round(float((1 - nav / nav.cummax()).max() * 100), 2)
        res["n_weeks"] = int(len(w))
        res["boot_full_length"] = pc(B.boot_dd(w, len(w), 8, N, SEED + 10 * i))
        res["boot_h156"] = pc(B.boot_dd(w, 156, 8, N, SEED + 10 * i + 1))
        res["sum_g"] = round(float(tr[k]["g"].sum()), 4)
        res["deeper_p95_full_length"] = "block bootstrap" if res["boot_full_length"]["p95"] > res["maxdd_shuffle"]["p95"] else "reshuffle"
        out[k] = res
        tr[k].to_csv(EXPORT / f"trades_{k}.csv", index=False)
    return out


# ============================================================================================ part 2
def sharpe_ci(r: np.ndarray, seed: int) -> tuple[float, np.ndarray]:
    idx = boot_idx(len(r), len(r), N, 40, seed)
    x = r[idx]
    return sharpe(r), x.mean(axis=1) / x.std(axis=1, ddof=1) * np.sqrt(252)


def part2(d: dict, sw17: dict) -> dict:
    out = {}
    books = {"0001": d["momentum"], "swing_2017_start": sw17["nav"]}
    for i, (k, nav) in enumerate(books.items()):
        r = guard(win(nav, *FULL_WIN).pct_change().dropna(), k)
        ri, ro = r[(r.index >= IS_WIN[0]) & (r.index <= IS_WIN[1])], r[(r.index >= OOS_WIN[0]) & (r.index <= OOS_WIN[1])]
        si, bi = sharpe_ci(ri.to_numpy(), SEED + 100 + i)
        so, bo = sharpe_ci(ro.to_numpy(), SEED + 200 + i)
        ratio = bo / bi
        lo, hi = np.percentile(ratio, [2.5, 97.5])
        out[k] = {"is": {"window": [str(ri.index[0].date()), str(ri.index[-1].date())], "n_days": int(len(ri)), "sharpe": round(si, 3),
                         "ci95": [round(float(x), 3) for x in np.percentile(bi, [2.5, 97.5])]},
                  "oos": {"window": [str(ro.index[0].date()), str(ro.index[-1].date())], "n_days": int(len(ro)), "sharpe": round(so, 3),
                          "ci95": [round(float(x), 3) for x in np.percentile(bo, [2.5, 97.5])]},
                  "ratio_oos_over_is": round(so / si, 3), "ratio_ci95": [round(float(lo), 3), round(float(hi), 3)],
                  "share_draws_is_sharpe_le_0": round(float((bi <= 0).mean()), 4),
                  "informative": bool(lo > 0 and (hi < 1 or lo > 1) and (hi - lo) < 1.0)}
    rs = guard(win(d["swing"], pd.Timestamp("2019-01-01"), CUT).pct_change().dropna(), "swing live")
    ro = rs[rs.index >= OOS_WIN[0]]
    out["swing_live_book_oos_reference"] = {"sharpe": round(sharpe(ro), 3), "window": [str(ro.index[0].date()), str(ro.index[-1].date())]}
    return out


# ============================================================================================ part 3
def corr_rows(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    am, bm = a - a.mean(axis=1, keepdims=True), b - b.mean(axis=1, keepdims=True)
    return (am * bm).sum(axis=1) / np.sqrt((am ** 2).sum(axis=1) * (bm ** 2).sum(axis=1))


def masked_corrs(a, b, m, spearman=False):
    out = np.full(a.shape[0], np.nan)
    for j in range(a.shape[0]):
        x, y = a[j][m[j]], b[j][m[j]]
        if len(x) < 5:
            continue
        if spearman:
            x, y = rankdata(x), rankdata(y)
        if x.std() > 0 and y.std() > 0:
            out[j] = np.corrcoef(x, y)[0, 1]
    return out


def ci(v) -> list:
    v = v[~np.isnan(v)]
    return [round(float(x), 3) for x in np.percentile(v, [2.5, 97.5])]


def part3(series: dict, n500: pd.Series, mm50: pd.Series) -> dict:
    W = pd.DataFrame({k: C.weekly_returns(guard(win(v, *FULL_WIN), k)) for k, v in series.items()})
    W["_n500"] = C.weekly_returns(win(n500, *FULL_WIN))
    W["_mm50"] = C.weekly_returns(win(mm50, *FULL_WIN))
    W.to_csv(EXPORT / "weekly_returns.csv")
    keys = list(series)
    pairs, out = [(keys[i], keys[j]) for i in range(len(keys)) for j in range(i + 1, len(keys))], {}
    for pi, (ka, kb) in enumerate(pairs):
        df = W[[ka, kb, "_n500", "_mm50"]].dropna()
        a, b = df[ka].to_numpy(), df[kb].to_numpy()
        T = len(df)
        idx = boot_idx(T, T, N, 8, SEED + 300 + pi)
        A, Bm = a[idx], b[idx]
        ra, rb = np.apply_along_axis(rankdata, 1, A), np.apply_along_axis(rankdata, 1, Bm)
        res = {"weeks": [str(df.index[0].date()), str(df.index[-1].date())], "n_weeks": T,
               "pearson": round(float(np.corrcoef(a, b)[0, 1]), 3), "pearson_ci95": ci(corr_rows(A, Bm)),
               "spearman": round(float(np.corrcoef(rankdata(a), rankdata(b))[0, 1]), 3), "spearman_ci95": ci(corr_rows(ra, rb))}
        for dk, col in (("down_n500", "_n500"), ("down_mm50", "_mm50")):
            m0 = df[col].to_numpy() < -0.02
            M = df[col].to_numpy()[idx] < -0.02
            res[dk] = {"n_down_weeks": int(m0.sum()),
                       "pearson": round(float(np.corrcoef(a[m0], b[m0])[0, 1]), 3), "pearson_ci95": ci(masked_corrs(A, Bm, M)),
                       "spearman": round(float(np.corrcoef(rankdata(a[m0]), rankdata(b[m0]))[0, 1]), 3),
                       "spearman_ci95": ci(masked_corrs(A, Bm, M, True))}
            res[dk]["correlation_rises_in_selloffs"] = bool(res[dk]["pearson"] > res["pearson"] and res[dk]["pearson_ci95"][0] > res["pearson"])
        # drawdown reduction, h = 156, same draws
        j156 = boot_idx(T, 156, N, 8, SEED + 400 + pi)
        da, db, dc = (np.percentile(dd_rows(x[j156]), 95) for x in (a, b, 0.5 * a + 0.5 * b))
        sa, sb, rho = a.std(ddof=1), b.std(ddof=1), res["pearson"]
        sc = np.sqrt(0.25 * sa ** 2 + 0.25 * sb ** 2 + 0.5 * rho * sa * sb)
        theo = (0.5 * da + 0.5 * db) * sc / (0.5 * sa + 0.5 * sb)
        verdict = "REAL" if dc < min(da, db) else ("PARTIAL" if dc <= 0.5 * (da + db) - 2 else "NONE")
        res["dd156_p95"] = {ka: round(float(da), 2), kb: round(float(db), 2), "combo_50_50": round(float(dc), 2),
                            f"measured_reduction_vs_{ka}": round(float(da - dc), 2), f"measured_reduction_vs_{kb}": round(float(db - dc), 2),
                            "theoretical_combo": round(float(theo), 2),
                            f"theoretical_reduction_vs_{ka}": round(float(da - theo), 2), f"theoretical_reduction_vs_{kb}": round(float(db - theo), 2),
                            "diversification_ratio": round(float(sc / (0.5 * sa + 0.5 * sb)), 3)}
        res["verdict"] = verdict
        out[f"{ka}|{kb}"] = res
    return out


# ============================================================================================ part 4
def part4(mom_nav: pd.Series) -> dict:
    from nq.data.membership import load_membership
    from nq.lab.runs import cut_universe
    from run_bhanushali_path1 import corrected_universe
    u = cut_universe(corrected_universe(), cut="2024-06-30")
    close = pd.DataFrame({t: df["Close"] for t, df in u.items()}).sort_index()
    opn = pd.DataFrame({t: df["Open"] for t, df in u.items()}).reindex(close.index)
    vol = pd.DataFrame({t: df["Volume"] for t, df in u.items()}).reindex(close.index)
    close.index = opn.index = vol.index = pd.DatetimeIndex(close.index).normalize()
    guard(close, "reversal prices")
    cal = close.index[close.notna().sum(axis=1) >= 100]
    close, opn, vol = close.loc[cal], opn.loc[cal], vol.loc[cal]
    adv = (close * vol).rolling(20, min_periods=10).mean()
    mem = load_membership()
    tick = list(close.columns)
    ranks = rank_pivot_0001()
    cff = close.ffill()
    mom = win(mom_nav, pd.Timestamp("2016-01-01"), CUT)

    def mem_mask(d):
        dd = d.date()
        return np.array([any(a <= dd <= b for a, b in mem.get(t.upper(), [])) for t in tick])

    out = {}
    for hz, freq, ppy in (("1w", "W-FRI", 52), ("1m", "ME", 12)):
        s = pd.Series(cal, index=cal)
        fd = pd.DatetimeIndex(s.groupby(s.dt.to_period("W-FRI" if hz == "1w" else "M")).last().values)
        fd = fd[(fd >= pd.Timestamp("2018-12-01"))]
        rows, prevD = [], {}
        for i in range(1, len(fd) - 1):
            t0, t, t1 = fd[i - 1], fd[i], fd[i + 1]
            if t < pd.Timestamp("2019-01-01"):
                continue
            c0, c, = close.loc[t0], close.loc[t]
            ok = c0.notna() & c.notna() & pd.Series(mem_mask(t), index=tick)
            prior = (c / c0 - 1)[ok]
            nxt_c = cff.loc[t1, prior.index]
            first = cal[cal.get_loc(t) + 1]
            o1 = opn.loc[first, prior.index].where(lambda x: x > 0)
            nxt_gross = nxt_c / c[prior.index] - 1
            nxt_trad = (nxt_c / o1.fillna(c[prior.index])) - 1
            q = pd.qcut(prior.rank(method="first"), 10, labels=False)
            bot, top = set(prior.index[q == 0]), set(prior.index[q == 9])
            tier = adv.loc[t, prior.index].fillna(0).map(lambda a: 0.0005 if a >= 50e7 else (0.0022 if a >= 5e7 else 0.0040)) + LEG_BASE
            r = {"t": t, "t1": t1, "n": int(len(prior))}
            for nm, nx in (("gross", nxt_gross), ("trad", nxt_trad)):
                r[f"bot_{nm}"], r[f"top_{nm}"], r[f"ew_{nm}"] = nx[sorted(bot)].mean(), nx[sorted(top)].mean(), nx.mean()
            r["tau_bot"] = 1 - len(bot & prevD.get("bot", set())) / len(bot) if prevD else np.nan
            r["tau_top"] = 1 - len(top & prevD.get("top", set())) / len(top) if prevD else np.nan
            r["cost_bot"], r["cost_top"] = float(tier[sorted(bot)].mean()), float(tier[sorted(top)].mean())
            prevD = {"bot": bot, "top": top}
            # 0001 book return over (t, t1]
            r["mom_book"] = float(mom[mom.index <= t1].iloc[-1] / mom[mom.index <= t].iloc[-1] - 1)
            rk = ranks[ranks.index <= t]
            if len(rk):
                rr = rk.iloc[-1].dropna()
                rr = rr[rr.index.isin(close.columns)]
                rr = rr[close.loc[t, rr.index].notna().to_numpy()]
                if len(rr) >= 20:
                    qq = pd.qcut(rr.rank(method="first"), 10, labels=False)
                    nx = (cff.loc[t1, rr.index] / close.loc[t, rr.index] - 1)
                    r["nms_spread_gross"] = float(nx[qq == 9].mean() - nx[qq == 0].mean())
            rows.append(r)
        df = pd.DataFrame(rows).set_index("t")
        df.to_csv(EXPORT / f"reversal_{hz}.csv")
        res = {"n_periods": int(len(df)), "first": str(df.index[0].date()), "last_formation": str(df.index[-1].date()),
               "last_period_end": str(df["t1"].iloc[-1].date()), "mean_names": round(float(df["n"].mean()), 1),
               "turnover_bot_mean": round(float(df["tau_bot"].mean()), 3), "turnover_top_mean": round(float(df["tau_top"].mean()), 3),
               "leg_side_cost_bot": round(float(df["cost_bot"].mean()) * 100, 3), "leg_side_cost_top": round(float(df["cost_top"].mean()) * 100, 3)}
        tb, tt = df["tau_bot"].fillna(1.0), df["tau_top"].fillna(1.0)
        cost_spread = (2 * tb * df["cost_bot"] + 2 * tt * df["cost_top"]).mean() * ppy
        cost_long = (2 * tb * df["cost_bot"]).mean() * ppy
        res["annual_turnover_per_leg"] = round(float(tb.mean() * ppy), 2)
        for nm in ("gross", "trad"):
            for reading, ser, cst in (("spread", df[f"bot_{nm}"] - df[f"top_{nm}"], cost_spread),
                                      ("long_only", df[f"bot_{nm}"] - df[f"ew_{nm}"], cost_long)):
                x = ser.to_numpy(float)
                bi = boot_idx(len(x), len(x), N, 8, SEED + 500 + len(res))
                ann = float(x.mean() * ppy)
                net_pre_tax = ann - cst
                tax = STCG * max(net_pre_tax, 0.0)
                res[f"{reading}_{nm}"] = {"mean_per_period_pct": round(float(x.mean()) * 100, 3),
                                          "t": round(float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), 2),
                                          "ci95_mean_pct": [round(float(v) * 100, 3) for v in np.percentile(x[bi].mean(axis=1), [2.5, 97.5])],
                                          "annual_gross_pct": round(ann * 100, 2), "annual_cost_pct": round(float(cst) * 100, 2),
                                          "annual_tax_pct": round(tax * 100, 2), "annual_net_pct": round((net_pre_tax - tax) * 100, 2),
                                          "clears_friction": bool(ann > cst + tax)}
        sp = df["bot_gross"] - df["top_gross"]
        res["corr_spread_vs_0001_book"] = round(float(np.corrcoef(sp, df["mom_book"])[0, 1]), 3)
        ok = df["nms_spread_gross"].notna()
        res["corr_spread_vs_0001_ranker_spread"] = round(float(np.corrcoef(sp[ok], df.loc[ok, "nms_spread_gross"])[0, 1]), 3)
        res["n_ranker_periods"] = int(ok.sum())
        out[hz] = res
    return out


# ============================================================================================ main
def metrics(nav: pd.Series) -> dict:
    r = nav.pct_change().dropna()
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return {"sharpe": round(sharpe(r), 3), "cagr_pct": round(float((nav.iloc[-1] / nav.iloc[0]) ** (1 / yrs) - 1) * 100, 2),
            "maxdd_pct": round(float((nav / nav.cummax() - 1).min() * 100), 2)}


def main() -> int:
    EXPORT.mkdir(parents=True, exist_ok=True)
    d = B.navs()
    lh = pd.read_pickle(CACHE / "lh.pkl")
    sw_m, mo_m = d["swing_metrics"], d["momentum_metrics"]
    anchors = {"swing": {"sharpe": round(sw_m["sharpe"], 3), "maxdd_pct": round(sw_m["maxdd"] * 100, 1)},
               "0001": {"cagr_pct": round(mo_m["cagr_pct"], 2), "sharpe": round(mo_m["sharpe"], 3)}}
    rb = B.blend_daily(d["momentum"], d["swing"], 0.15)
    anchors["blend_vt15_daily_worst_dd"] = round(float((B.to_nav(rb) / B.to_nav(rb).cummax() - 1).min() * 100), 2)
    anchors["long_horizon_full_2017_2026"] = metrics(win(lh["2026-06-30"], pd.Timestamp("2017-01-01"), pd.Timestamp("2026-06-30")))
    sw19 = swing_from("2019-01-01")
    anchors["swing_direct_engine_call_2019"] = round(sharpe(sw19["nav"].pct_change().dropna()), 3)
    print("ANCHORS", anchors, flush=True)
    if anchors["swing"] != {"sharpe": 1.025, "maxdd_pct": -40.1}:
        raise SystemExit("swing anchor mismatch")
    if (anchors["0001"]["cagr_pct"], anchors["0001"]["sharpe"]) != (21.73, 1.13):
        raise SystemExit("0001 anchor mismatch")
    if anchors["blend_vt15_daily_worst_dd"] != -22.85:
        raise SystemExit("blend anchor mismatch")
    if anchors["swing_direct_engine_call_2019"] != 1.025:
        raise SystemExit("direct engine call does not reproduce the live replay: stop")
    lhm = anchors["long_horizon_full_2017_2026"]
    # Amendment A1 (before any result): the pin 0.667/15.46 predates calendar annualisation (ADR-0014). The same harness's
    # published reproduction is 2026-11_system_inventory.md:85 -> 14.52% / 0.647 / -46.26%.
    anchors["long_horizon_matches_inventory_reproduction"] = bool(lhm == {"sharpe": 0.647, "cagr_pct": 14.52, "maxdd_pct": -46.26})
    if not anchors["long_horizon_matches_inventory_reproduction"]:
        raise SystemExit(f"long_horizon pin mismatch {lhm}: stop")
    # end-2024 LH run must equal the 2026 run's slice (no look-ahead from the longer run)
    a, b = win(lh["2024-06-30"], *FULL_WIN), win(lh["2026-06-30"], *FULL_WIN)
    anchors["lh_2024_run_equals_slice_of_2026_run"] = bool(np.allclose(a.to_numpy() / a.iloc[0], b.reindex(a.index).to_numpy() / b.iloc[0], rtol=1e-9))

    res = {"anchors": anchors, "seed": SEED, "n_draws": N}
    print("part 1", flush=True)
    res["part1_reshuffle_vs_bootstrap"] = part1(d)
    print(json.dumps(res["part1_reshuffle_vs_bootstrap"], indent=1), flush=True)
    sw17 = swing_from("2017-01-01")
    print("part 2", flush=True)
    res["part2_is_oos"] = part2(d, sw17)
    from nq.data.membership import load_membership
    mem = load_membership()
    res["part2_is_oos"]["membership_changes_by_year"] = {str(y): int(sum(1 for v in mem.values() for s, e in v if s.year == y) +
                                                                      sum(1 for v in mem.values() for s, e in v if e.year == y))
                                                         for y in range(2016, 2025)}
    print(json.dumps(res["part2_is_oos"], indent=1), flush=True)
    cal = win(d["momentum"], *FULL_WIN).index
    series = {"swing": d["swing"], "0001": d["momentum"], "long_horizon": lh["2024-06-30"],
              "mm50_tri": tri("nifty_midcap150_momentum_50_tri"), "mix_60_40": sixty_forty(cal)}
    print("part 3", flush=True)
    res["part3_correlation_map"] = part3(series, tri("nifty_500_tri"), tri("nifty_midcap150_momentum_50_tri"))
    print(json.dumps(res["part3_correlation_map"], indent=1), flush=True)
    print("part 4", flush=True)
    res["part4_reversal_bound"] = part4(d["momentum"])
    print(json.dumps(res["part4_reversal_bound"], indent=1), flush=True)
    res["inputs_sha256"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in sorted(EXPORT.glob("*.csv"))}
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
