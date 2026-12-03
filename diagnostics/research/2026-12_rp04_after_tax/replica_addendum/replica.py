"""BLIND REPLICA of the RP-04 addendum (2026-12_rp04_addendum_METHOD.md), written from the METHOD docs only.

Not the engine. Does not read or import pipelines/diagnostics/explore_rp04_after_tax_2026_12.py or any rp04 output.
Imports only the books' own engines (0001 rebalance book, the R94 swing engine via nq.lab.runs) for the PRE-TAX
inputs; every tax / lot / bootstrap computation below is written here from the spec.

    python diagnostics/research/2026-12_rp04_after_tax/replica_addendum/replica.py
"""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
CACHE = HERE / "_cache"
TRI = ROOT / "diagnostics/research/benchmarks/tri/long"
AMFI = ROOT / ".cache/rp02_raw/amfi"

CAP = 2_000_000.0                     # Rs 20L, FULL stage
STCG, LTCG, EXEMPT, CESS = 0.20, 0.125, 125_000.0, 0.04
STAMP, STT_MF = 0.00005, 0.00001      # buy stamp 0.005 %, equity-MF redemption STT 0.001 %
TD = {"mom50": -0.0066, "mid150": -0.0047}   # #247 feed as printed in the rp04 METHOD (pp/yr)
TD_EXACT_MOM50 = -0.006561242423361424       # rp08_funds.json td_feed (used; prints as -0.66pp)
CF_YEARS = 8
SEEDS = [20261202 + s for s in range(5)]


# ============================================================================ tax arithmetic (shared)
def fy_of(d: pd.Timestamp) -> int:
    """Indian FY labelled by its starting year: 2017-04-01..2018-03-31 -> 2017."""
    return d.year if d.month >= 4 else d.year - 1


def fy_tax(st: float, lt: float, cf: list, fy: int, *, inc_st=True, inc_lt=True, inc_cess=True,
           surcharge=0.0):
    """One FY. st/lt = net short/long-term gains of the FY (losses negative).
    cf = list of [fy_origin, kind('ST'|'LT'), amount>0] brought forward (mutated).
    Returns (tax, taxable_st, taxable_lt_after_exemption)."""
    # drop expired carry-forward (usable for 8 FYs after the loss year)
    cf[:] = [c for c in cf if fy - c[0] <= CF_YEARS and c[2] > 1e-9]
    # 1. intra-year set-off: STCL vs LTCG (ST net already nets ST gains/losses; LT likewise)
    if st < 0 and lt > 0:
        o = min(-st, lt); st += o; lt -= o
    # 2. brought-forward losses, oldest first: LTCL -> LTCG; STCL -> STCG, then LTCG
    for c in sorted(cf, key=lambda c: c[0]):
        if c[1] == "LT" and lt > 0:
            o = min(c[2], lt); lt -= o; c[2] -= o
    for c in sorted(cf, key=lambda c: c[0]):
        if c[1] == "ST":
            if st > 0:
                o = min(c[2], st); st -= o; c[2] -= o
            if lt > 0 and c[2] > 0:
                o = min(c[2], lt); lt -= o; c[2] -= o
    cf[:] = [c for c in cf if c[2] > 1e-9]
    # 3. this year's unabsorbed losses carry forward
    if st < 0:
        cf.append([fy, "ST", -st]); st = 0.0
    if lt < 0:
        cf.append([fy, "LT", -lt]); lt = 0.0
    lt_tx = max(lt - EXEMPT, 0.0)
    tax = (STCG * st if inc_st else 0.0) + (LTCG * lt_tx if inc_lt else 0.0)
    tax *= (1 + surcharge) * ((1 + CESS) if inc_cess else 1.0)
    return tax, st, lt_tx


# ============================================================================ weekly fund data
def daily_tri(name: str) -> pd.Series:
    s = pd.read_csv(TRI / f"{name}.csv", parse_dates=["date"]).set_index("date")["tri"].astype(float)
    return s[~s.index.duplicated(keep="last")].sort_index()


def daily_amfi(code: int) -> pd.Series:
    d = json.loads((AMFI / f"{code}.json").read_text())["data"]
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in d}).sort_index()
    return s[s > 0]


def on_fridays(s: pd.Series, fr: pd.DatetimeIndex) -> pd.Series:
    """Last daily value on or before each Friday."""
    return s.reindex(s.index.union(fr)).ffill().reindex(fr)


def weekly_inputs(lo: str, hi: str):
    fr = pd.date_range(lo, hi, freq="W-FRI")
    mom = on_fridays(daily_tri("midcap150_momentum50"), fr)
    mid = on_fridays(daily_tri("midcap150"), fr)
    liq_d, kot_d = daily_amfi(100868), daily_amfi(119771)
    liq, kot = on_fridays(liq_d, fr), on_fridays(kot_d, fr)
    kot[fr < kot_d.index[0]] = np.nan
    # cash leg: Kotak arbitrage direct where it exists at both ends of the week, else liquid - 0.30 %/yr
    r_liq = liq.pct_change() - 0.003 / 52
    r_kot = kot.pct_change()
    r_cash = r_kot.where(r_kot.notna(), r_liq)
    return fr, mom.pct_change(), mid.pct_change(), r_cash


# ============================================================================ D1 / D0 lot-level fund book
def fund_book(fr, rets: dict, weights: dict, td: dict, *, costs=True, inc_st=True, inc_lt=True,
              inc_cess=True, tax=True, surcharge=0.0):
    """rets: fund -> weekly return Series on fr (first NaN). td: fund -> annual TD (applied r + td/52).
    Annual rebalance to `weights` at the last Friday of March, FY tax paid there out of the portfolio,
    terminal liquidation. Returns dict(mtm=Series, final, realised list)."""
    funds = list(weights)
    nav = {}
    for f in funds:
        r = rets[f].fillna(0.0).copy()
        if costs and f in td:
            r = r + td[f] / 52.0
        r.iloc[0] = 0.0
        nav[f] = (1 + r).cumprod().to_numpy()
    stamp = STAMP if costs else 0.0
    stt = STT_MF if costs else 0.0
    dates = list(fr)
    march = {i for i, d in enumerate(dates) if d.month == 3 and (i + 1 == len(dates) or dates[i + 1].month != 3)}
    lots = {f: [] for f in funds}              # [buy_date, units, cost]
    realised = []                              # (date, fy, pnl, is_lt)
    cf: list = []
    paid = []
    # initial buy
    for f in funds:
        amt = CAP * weights[f]
        lots[f].append([dates[0], amt * (1 - stamp) / nav[f][0], amt])

    def sell_value(f, i, value, rec):
        """Sell `value` rupees (gross) of fund f FIFO at week i. Returns net proceeds."""
        units_need = value / nav[f][i]
        proceeds = 0.0
        while units_need > 1e-12 and lots[f]:
            lot = lots[f][0]
            u = min(lot[1], units_need)
            c = lot[2] * u / lot[1]
            p = u * nav[f][i] * (1 - stt)
            rec.append((dates[i], fy_of(dates[i]), p - c, (dates[i] - lot[0]).days > 365))
            proceeds += p
            lot[1] -= u; lot[2] -= c; units_need -= u
            if lot[1] <= 1e-12:
                lots[f].pop(0)
        return proceeds

    def holdings(i):
        return {f: sum(l[1] for l in lots[f]) * nav[f][i] for f in funds}

    mtm = np.zeros(len(dates))
    for i, d in enumerate(dates):
        if i > 0 and i in march and i < len(dates) - 1:
            fy = fy_of(d)
            base_lots = {f: [l[:] for l in lots[f]] for f in funds}
            T = 0.0
            for _ in range(50):
                lots = {f: [l[:] for l in base_lots[f]] for f in funds}
                rec = []
                h = holdings(i)
                V = sum(h.values())
                tgt = {f: weights[f] * (V - T) for f in funds}
                cash = 0.0
                for f in funds:
                    if h[f] > tgt[f] + 1e-6:
                        cash += sell_value(f, i, h[f] - tgt[f], rec)
                if T > cash:                          # tax exceeds sales: raise the rest pro rata
                    extra = T - cash
                    h2 = holdings(i)
                    tot = sum(h2.values())
                    for f in funds:
                        cash += sell_value(f, i, extra * h2[f] / tot / (1 - stt), rec)
                buy_cash = cash - T
                need = {f: max(tgt[f] - holdings(i)[f], 0.0) for f in funds}
                ns = sum(need.values())
                if ns > 0 and buy_cash > 0:
                    for f in funds:
                        amt = buy_cash * need[f] / ns
                        if amt > 0:
                            lots[f].append([d, amt * (1 - stamp) / nav[f][i], amt])
                fy_rec = [x for x in realised if x[1] == fy] + rec
                st = sum(x[2] for x in fy_rec if not x[3]); lt = sum(x[2] for x in fy_rec if x[3])
                cf_try = [c[:] for c in cf]
                T_new = fy_tax(st, lt, cf_try, fy, inc_st=inc_st, inc_lt=inc_lt, inc_cess=inc_cess,
                               surcharge=surcharge)[0] if tax else 0.0
                if abs(T_new - T) < 0.01:
                    T = T_new
                    break
                T = T_new
            realised += rec
            cf = cf_try
            paid.append((d, T))
        mtm[i] = sum(holdings(i).values())
    # terminal liquidation
    i = len(dates) - 1
    rec = []
    cash = sum(sell_value(f, i, holdings(i)[f], rec) for f in funds)
    realised += rec
    fy = fy_of(dates[i])
    fy_rec = [x for x in realised if x[1] == fy]
    st = sum(x[2] for x in fy_rec if not x[3]); lt = sum(x[2] for x in fy_rec if x[3])
    T = fy_tax(st, lt, cf, fy, inc_st=inc_st, inc_lt=inc_lt, inc_cess=inc_cess, surcharge=surcharge)[0] if tax else 0.0
    paid.append((dates[i], T))
    final = cash - T
    mtm[i] = final
    return {"mtm": pd.Series(mtm, index=fr), "final": final, "realised": realised, "tax_paid": paid}


def cagr(v0, v1, d0, d1):
    yrs = (pd.Timestamp(d1) - pd.Timestamp(d0)).days / 365.25
    return (v1 / v0) ** (1 / yrs) - 1


def fund_waterfall(fr, rets, weights, td):
    out = {}
    runs = {
        "gross": dict(costs=False, tax=False),
        "net": dict(costs=True, tax=False),
        "st": dict(costs=True, inc_st=True, inc_lt=False, inc_cess=False),
        "stlt": dict(costs=True, inc_st=True, inc_lt=True, inc_cess=False),
        "after": dict(costs=True),
    }
    res = {k: fund_book(fr, rets, weights, td, **kw) for k, kw in runs.items()}
    c = {k: cagr(CAP, r["final"], fr[0], fr[-1]) * 100 for k, r in res.items()}
    out = {"gross_cagr": c["gross"], "costs_pp": c["gross"] - c["net"], "stcg_pp": c["net"] - c["st"],
           "ltcg_pp": c["st"] - c["stlt"], "cess_pp": c["stlt"] - c["after"], "after_tax_cagr": c["after"]}
    gains = [x for x in res["after"]["realised"] if x[2] > 0]
    tot = sum(x[2] for x in gains)
    out["pct_gains_short_term"] = 100 * sum(x[2] for x in gains if not x[3]) / tot if tot else None
    return out, res["after"]


# ============================================================================ risk
def stationary_idx(n, n_paths, length, mean_block, rng):
    p = 1.0 / mean_block
    idx = np.empty((n_paths, length), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, n_paths)
    for t in range(1, length):
        jump = rng.random(n_paths) < p
        idx[:, t] = np.where(jump, rng.integers(0, n, n_paths), (idx[:, t - 1] + 1) % n)
    return idx


def p95_dd(weekly_ret: np.ndarray, seed: int, mean_block=8, n_paths=10_000, length=156) -> float:
    rng = np.random.default_rng(seed)
    idx = stationary_idx(len(weekly_ret), n_paths, length, mean_block, rng)
    path = np.cumprod(1 + weekly_ret[idx], axis=1)
    path = np.concatenate([np.ones((n_paths, 1)), path], axis=1)
    dd = 1 - path / np.maximum.accumulate(path, axis=1)
    return float(np.percentile(dd.max(axis=1), 95) * 100)


def p95_5seed(weekly_ret):
    v = [p95_dd(weekly_ret, s) for s in SEEDS]
    return {"median": float(np.median(v)), "by_seed": v}


def replay_dd(mtm: pd.Series, lo: str, hi: str):
    base = mtm[mtm.index < pd.Timestamp(lo)]
    if base.empty:
        return None
    w = pd.concat([base.iloc[-1:], mtm[(mtm.index >= pd.Timestamp(lo)) & (mtm.index <= pd.Timestamp(hi))]])
    return float((w / w.cummax() - 1).min() * 100)


# ============================================================================ trade-level FY engine (D3, D4)
def trade_after_tax(nav: pd.Series, trades: pd.DataFrame, scale: float, *, inc_st=True, inc_lt=True,
                    inc_cess=True, tax=True, surcharge=0.0, terminal_unrealised=0.0, terminal_lt=False):
    """nav: pre-tax daily NAV (rupees, unscaled); trades: entry_date, exit_date, pnl (unscaled rupees).
    Tax per FY paid at the last NAV date of the FY as a fraction T / (scaled pre-tax NAV) of the after-tax NAV.
    terminal_unrealised: open-position gain at the end (unscaled), realised at the last date."""
    nav = nav.sort_index()
    d = list(nav.index)
    N = nav.to_numpy() * scale
    tr = trades.copy()
    tr["exit_date"] = pd.to_datetime(tr["exit_date"]); tr["entry_date"] = pd.to_datetime(tr["entry_date"])
    tr["fy"] = tr["exit_date"].map(fy_of)
    tr["lt"] = (tr["exit_date"] - tr["entry_date"]).dt.days > 365
    tr["p"] = tr["pnl"] * scale
    cf: list = []
    A = np.empty(len(d)); A[0] = N[0]
    paid = []
    for i in range(1, len(d)):
        A[i] = A[i - 1] * N[i] / N[i - 1]
        last = i == len(d) - 1
        if last or fy_of(d[i + 1]) != fy_of(d[i]):
            fy = fy_of(d[i])
            g = tr[tr["fy"] == fy]
            st = float(g.loc[~g["lt"], "p"].sum()); lt = float(g.loc[g["lt"], "p"].sum())
            if last and terminal_unrealised:
                if terminal_lt:
                    lt += terminal_unrealised * scale
                else:
                    st += terminal_unrealised * scale
            T = fy_tax(st, lt, cf, fy, inc_st=inc_st, inc_lt=inc_lt, inc_cess=inc_cess, surcharge=surcharge)[0] if tax else 0.0
            A[i] *= (1 - T / N[i])
            paid.append((str(d[i].date()), T))
    return pd.Series(A, index=nav.index), paid


def trade_waterfall(nav_gross, tr_gross, nav_net, tr_net, scale, unreal_gross=0.0, unreal_net=0.0, terminal_lt=False):
    d0, d1 = nav_net.index[0], nav_net.index[-1]
    g = cagr(nav_gross.iloc[0], nav_gross.iloc[-1], nav_gross.index[0], nav_gross.index[-1]) * 100
    n = cagr(nav_net.iloc[0], nav_net.iloc[-1], d0, d1) * 100
    kw = dict(terminal_unrealised=unreal_net, terminal_lt=terminal_lt)
    a_st, _ = trade_after_tax(nav_net, tr_net, scale, inc_lt=False, inc_cess=False, **kw)
    a_stlt, _ = trade_after_tax(nav_net, tr_net, scale, inc_cess=False, **kw)
    a_all, paid = trade_after_tax(nav_net, tr_net, scale, **kw)
    c = lambda a: cagr(a.iloc[0], a.iloc[-1], d0, d1) * 100
    out = {"gross_cagr": g, "costs_pp": g - n, "net_pretax_cagr": n, "stcg_pp": n - c(a_st),
           "ltcg_pp": c(a_st) - c(a_stlt), "cess_pp": c(a_stlt) - c(a_all), "after_tax_cagr": c(a_all)}
    p = tr_net.copy()
    p["lt"] = (pd.to_datetime(p["exit_date"]) - pd.to_datetime(p["entry_date"])).dt.days > 365
    pos = p[p["pnl"] > 0]
    out["pct_gains_short_term"] = float(100 * pos.loc[~pos["lt"], "pnl"].sum() / pos["pnl"].sum())
    out["avg_hold_days"] = float((pd.to_datetime(p["exit_date"]) - pd.to_datetime(p["entry_date"])).dt.days.mean())
    out["n_trades"] = int(len(p))
    out["tax_paid_by_fy"] = paid
    return out, a_all


# ============================================================================ engines (pre-tax inputs only)
def cached(name, fn):
    CACHE.mkdir(exist_ok=True)
    f = CACHE / f"{name}.pkl"
    if f.exists():
        return pickle.loads(f.read_bytes())
    v = fn()
    f.write_bytes(pickle.dumps(v))
    return v


def run_0001(cost_mult):
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "pipelines/research"))
    from run_0001_xsec_momentum import add_signals, BOOK, BAND, START, END
    from nq.engine.rebalance_book import RebalanceConfig, simulate_rebalance_book
    from nq.universe import build_universe
    from nq.data.membership import load_membership
    from run_bhanushali_path1 import corrected_universe
    u = build_universe(corrected_universe(), load_membership(), start=START, end=END)
    p = add_signals(u)
    keep = p["ticker"].isin(p.loc[p["size_band"] == BAND, "ticker"].unique())
    band = p[keep].copy()
    band["rank"] = np.where(band["eligible"] & (band["size_band"] == BAND) & band["nms"].notna(), band["nms"], np.nan)
    bt = simulate_rebalance_book(band, cfg=RebalanceConfig(**{**BOOK, "cost_mult": cost_mult}),
                                 start=START, end=END, initial_capital=1_000_000.0)
    return {"equity_curve": bt["equity_curve"], "trades": bt["trades"], "metrics": bt["metrics"]}


def run_d4(cost_off: bool):
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
    from nq.lab import runs
    if not cost_off:
        r = runs.replay({}, runs_path=CACHE / "lab_runs_replica.jsonl")
        return {"nav": r["nav"], "ledger": r["ledger"], "sharpe": r["sharpe"], "cagr": r["cagr"]}
    # replay() has no cost switch: same steps as replay with the engine's own cost_off flag
    R94, live, load_demerger_rows, corrected_universe = runs._engine()
    from nq.data.membership import load_membership
    cfg = runs.normalize_config({})
    cut = runs.cut_universe(corrected_universe())
    P = R94.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None)
    events = R94.build_demerger_events(cut, load_demerger_rows(), **{**live["LIVE_PREP"], "as_of": as_of})
    ledger: list = []
    out = R94.backtest(P, load_membership(), cost_off=True, ledger=ledger, a_grade=R94.grade_a_entries(P),
                       **runs.engine_kwargs(cfg), demerger_events=events)
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[nav.index >= pd.Timestamp(cfg["start"])]
    return {"nav": nav, "ledger": pd.DataFrame(ledger)}


def curve_to_series(ec):
    s = pd.Series({pd.Timestamp(e["date"]): float(e["equity"]) for e in ec}).sort_index()
    return s


# ============================================================================ main
def d1_block(lo, hi, weights, td, label):
    fr, r_mom, r_mid, r_cash = weekly_inputs(lo, hi)
    rets = {"mom50": r_mom, "mid150": r_mid, "arb": r_cash}
    wf, after = fund_waterfall(fr, rets, weights, td)
    wr = after["mtm"].pct_change().dropna().to_numpy()
    wf["p95_weekly_156_block8"] = p95_5seed(wr)
    wf["window"] = [str(fr[0].date()), str(fr[-1].date())]
    wf["after_tax_sharpe_weekly"] = float(wr.mean() / wr.std() * np.sqrt(52))
    for nm, a, b in (("2008", "2008-01-01", "2009-03-31"), ("2020", "2020-01-01", "2020-06-30"),
                     ("2024_26", "2024-09-01", "2026-06-30")):
        wf[f"replay_{nm}_pct"] = replay_dd(after["mtm"], a, b)
    print(f"  {label}: {json.dumps({k: v for k, v in wf.items() if k != 'p95_weekly_156_block8'}, default=str)}")
    print(f"     p95 {wf['p95_weekly_156_block8']}")
    return wf, after


def main():
    res = {}
    td = {"mom50": TD_EXACT_MOM50, "mid150": TD["mid150"]}
    print("=== anchor: 60/40 Mom50 / arbitrage 2017-01..2026-06, TER 0.30 % (target 15.75 % +-0.3pp)")
    res["anchor_6040_ter030"], _ = d1_block("2017-01-01", "2026-06-30", {"mom50": 0.6, "arb": 0.4},
                                            {"mom50": -0.003}, "anchor")

    w_d1 = {"mom50": 0.20, "mid150": 0.20, "arb": 0.60}
    print("=== D1 40 % equity (50/50 Mom50+Mid150), arbitrage ballast")
    res["D1_2006_2026"], _ = d1_block("2006-04-07", "2026-11-27", w_d1, td, "D1 2006-26")
    res["D1_2017_2026"], _ = d1_block("2017-01-01", "2026-06-30", w_d1, td, "D1 2017-26")
    res["D1_meets_25"] = {k: res[k]["p95_weekly_156_block8"]["median"] <= 25.0 for k in ("D1_2006_2026", "D1_2017_2026")}

    print("=== D0 100 % Mom50 fund")
    res["D0_2017_2026"], d0 = d1_block("2017-01-01", "2026-06-30", {"mom50": 1.0}, td, "D0 2017-26")

    print("=== D3 0001 as run")
    g = cached("d3_cm0", lambda: run_0001(0.0))
    n = cached("d3_cm1", lambda: run_0001(1.0))
    res["D3_anchor_net_pretax"] = {"cagr_pct": n["metrics"]["cagr_pct"], "sharpe": n["metrics"]["sharpe"],
                                   "target": "21.73 / 1.130"}
    print("  anchor", res["D3_anchor_net_pretax"])
    nav_g, nav_n = curve_to_series(g["equity_curve"]), curve_to_series(n["equity_curve"])
    tg, tn = pd.DataFrame(g["trades"]), pd.DataFrame(n["trades"])
    unreal_n = nav_n.iloc[-1] - 1_000_000.0 - tn["pnl"].sum()
    unreal_g = nav_g.iloc[-1] - 1_000_000.0 - tg["pnl"].sum()
    scale = CAP / 1_000_000.0
    wf3, a3 = trade_waterfall(nav_g, tg, nav_n, tn, scale, unreal_g, unreal_n)
    wf3["terminal_unrealised_net_rs_at_20L"] = float(unreal_n * scale)
    wf3["variant_terminal_as_LT"] = trade_waterfall(nav_g, tg, nav_n, tn, scale, unreal_g, unreal_n, terminal_lt=True)[0]["after_tax_cagr"]
    wf3["variant_terminal_untaxed"] = trade_waterfall(nav_g, tg, nav_n, tn, scale, 0, 0)[0]["after_tax_cagr"]
    a3_old, _ = None, None
    res["D3_2017_2026"] = wf3
    print("  D3", json.dumps({k: v for k, v in wf3.items() if k != "tax_paid_by_fy"}, default=str))

    # D3 vs D0 paired gap
    d0m = d0["mtm"]
    fr = d0m.index
    d3w = a3.reindex(a3.index.union(fr)).ffill().reindex(fr)
    d3w.iloc[-1] = a3.iloc[-1]                 # carry D3's terminal (2026-06-30, liquidation tax) onto the last Friday
    r3, r0 = d3w.pct_change().dropna().to_numpy(), d0m.pct_change().dropna().to_numpy()
    c3 = wf3["after_tax_cagr"]; c0 = res["D0_2017_2026"]["after_tax_cagr"]
    rng = np.random.default_rng(20261202)
    idx = stationary_idx(len(r3), 2000, len(r3), 8, rng)
    yrs = len(r3) * 7 / 365.25
    b3 = (np.prod(1 + r3[idx], axis=1) ** (1 / yrs) - 1) * 100
    b0 = (np.prod(1 + r0[idx], axis=1) ** (1 / yrs) - 1) * 100
    diff = b3 - b0
    res["D3_vs_D0"] = {
        "gap_pp": c3 - c0, "gap_pp_on_weekly_grid": ((np.prod(1 + r3) ** (1 / yrs)) - (np.prod(1 + r0) ** (1 / yrs))) * 100,
        "ci95": [float(np.percentile(diff, 2.5)), float(np.percentile(diff, 97.5))],
        "boot_median": float(np.median(diff)), "p_gap_le_0": float((diff <= 0).mean()),
        "D3_after_tax_sharpe": float(r3.mean() / r3.std() * np.sqrt(52)),
        "D0_after_tax_sharpe": float(r0.mean() / r0.std() * np.sqrt(52)),
        "D3_p95": p95_5seed(r3), "D0_p95": res["D0_2017_2026"]["p95_weekly_156_block8"],
    }
    print("  D3 vs D0", res["D3_vs_D0"])

    print("=== D4 live swing book 2019-01..2024-06")
    g4 = cached("d4_gross", lambda: run_d4(True))
    n4 = cached("d4_net", lambda: run_d4(False))
    res["D4_anchor_sharpe"] = {"sharpe": n4["sharpe"], "target": 1.025}
    tr = lambda L: L.rename(columns={"net_pnl": "pnl"})[["entry_date", "exit_date", "pnl"]]
    sc4 = CAP / float(n4["nav"].iloc[0])
    recon = float(n4["nav"].iloc[-1] - n4["nav"].iloc[0] - n4["ledger"]["net_pnl"].sum())
    wf4, a4 = trade_waterfall(g4["nav"], tr(g4["ledger"]), n4["nav"], tr(n4["ledger"]), sc4)
    wf4["ledger_vs_nav_reconciliation_rs_unscaled"] = recon
    res["D4_2019_2024"] = wf4
    print("  D4", json.dumps(wf4, default=str))

    (HERE / "replica_results.json").write_text(json.dumps(res, indent=1, default=str))
    print("wrote", HERE / "replica_results.json")


if __name__ == "__main__":
    main()
