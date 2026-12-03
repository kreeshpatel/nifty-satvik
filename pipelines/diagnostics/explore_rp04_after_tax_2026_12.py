"""MEASUREMENT: RP-04 after-tax by design (D1 fund core, D2 25-name proxy, D3 0001, D4 swing), waterfalls, levers, CA
branches. Method, committed before any compute: diagnostics/research/2026-12_rp04_after_tax_METHOD.md.

    python pipelines/diagnostics/explore_rp04_after_tax_2026_12.py
"""
from __future__ import annotations

import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics"), str(ROOT / "pipelines" / "research")]
import explore_index_sleeve_2026_12 as S  # noqa: E402
import explore_rp02b_weekly_2026_12 as W  # noqa: E402
import explore_rp02c_blocks_2026_12 as C  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_rp04_after_tax"
CACHE = ROOT / ".cache" / "rp04"
CAP0 = 2_000_000.0
STCG, LTCG, EXEMPT, CESS, SLAB = 0.20, 0.125, 125_000.0, 0.04, 0.30
STAMP_BUY, STT_MF_SELL = 0.00005, 0.00001
BRANCHES = list(itertools.product(["same_day", "gap30"], ["equity", "debt"], [0.0, 0.10, 0.15]))   # Q5, Q6, Q9
BASE = ("gap30", "equity", 0.0)
LEVERS = {"none": set(), "L1": {"L1"}, "L2": {"L2"}, "L3": {"L3"}, "all": {"L1", "L2", "L3"}}


def fy_of(d) -> int:
    d = pd.Timestamp(d)
    return d.year + 1 if d.month >= 4 else d.year


class Tax:
    """FY tax with set-off and 8-year carry-forward. Components kept apart for the waterfall."""

    def __init__(self):
        self.cf_st, self.cf_lt = [], []

    def compute(self, fy, st, lt, slab_gain=0.0, mode="full", sur=0.0, commit=True):
        cf_st, cf_lt = [list(c) for c in self.cf_st if fy - c[1] <= 8], [list(c) for c in self.cf_lt if fy - c[1] <= 8]
        if st < 0:
            u = min(-st, max(lt, 0)); lt -= u; st += u
        if lt < 0:
            cf_lt.append([-lt, fy]); lt = 0.0
        if st < 0:
            cf_st.append([-st, fy]); st = 0.0
        for c in cf_st:
            u = min(c[0], st); st -= u; c[0] -= u
            u = min(c[0], lt); lt -= u; c[0] -= u
        for c in cf_lt:
            u = min(c[0], lt); lt -= u; c[0] -= u
        st_tax = STCG * st
        lt_tax = LTCG * max(0.0, lt - EXEMPT)
        slab_tax = SLAB * max(0.0, slab_gain)
        if commit:
            self.cf_st = [c for c in cf_st if c[0] > 1e-9]
            self.cf_lt = [c for c in cf_lt if c[0] > 1e-9]
        base = {"st": st_tax, "slab": slab_tax, "lt": lt_tax}
        if mode == "none":
            return 0.0
        if mode == "st":
            return base["st"] + base["slab"]
        if mode == "stlt":
            return base["st"] + base["slab"] + base["lt"]
        return (base["st"] + base["slab"] + base["lt"]) * (1 + sur) * (1 + CESS)


# ================================================================================================ D1 fund book
def d1_prices(gross: bool) -> pd.DataFrame:
    feed = json.loads((S.OUT_DIR / "rp08_funds.json").read_text())["td_feed"]
    for s, c in W.ALT_LEGS.items():
        feed[s] = W.td_of(c, s)["median"]
    if gross:
        feed = {k: 0.0 for k in feed}
    R = W.returns(feed, ["midcap150_momentum50", "midcap150"])
    return R


def d1_run(R: pd.DataFrame, e: float, levers: set, branch: tuple, mode: str = "full", costs: bool = True) -> dict:
    """Weekly lot-level fund book. Weights: e/2 Momentum 50, e/2 Midcap 150, 1-e arbitrage. Annual March rebalance."""
    q5, q6, sur = branch
    w = {"midcap150_momentum50": e / 2, "midcap150": e / 2, "cash": 1 - e}
    px = {k: 1.0 for k in w}
    lots = {k: [] for k in w}                         # [units, cost, buy_date]
    tax = Tax()
    real = {"st": 0.0, "lt": 0.0, "slab": 0.0}
    gains_pos = {"st": 0.0, "lt": 0.0}
    hold_days = []
    parked = []                                        # (release_date, key, value) for 30-day gap
    t0 = R.index[0] - pd.Timedelta(days=7)

    def buy(k, v, d):
        if v <= 0:
            return 0.0
        c = v * STAMP_BUY if costs else 0.0
        lots[k].append([(v - c) / px[k], px[k], d])
        return v

    def sell(k, v, d, only_lt=False):
        """Sell v rupees FIFO; returns proceeds actually raised."""
        units, got = v / px[k], 0.0
        L = lots[k]
        i = 0
        while units > 1e-12 and i < len(L):
            if only_lt and (d - L[i][2]).days <= 365:
                i += 1
                continue
            u = min(units, L[i][0])
            g = u * (px[k] - L[i][1])
            lt = (d - L[i][2]).days > 365
            if k == "cash" and q6 == "debt":
                real["slab"] += g
            else:
                real["lt" if lt else "st"] += g
            if g > 0:
                gains_pos["lt" if lt else "st"] += g
            hold_days.append((d - L[i][2]).days)
            L[i][0] -= u
            units -= u
            got += u * px[k]
            if L[i][0] <= 1e-12:
                L.pop(i)
        if costs and k != "cash":
            got *= 1 - STT_MF_SELL
        return got

    for k, x in w.items():
        buy(k, CAP0 * x, t0)
    nav, idx = [CAP0], [t0]
    dates = list(R.index)
    for i, (d, r) in enumerate(R.iterrows()):
        for k in px:
            px[k] *= 1 + float(r[k])
        for item in list(parked):                      # 30-day gap: re-enter the equity fund
            if d >= item[0]:
                v = sell("cash", item[2], d)
                buy(item[1], v, d)
                parked.remove(item)
        nxt = dates[i + 1] if i + 1 < len(dates) else None
        if d.month == 3 and (nxt is None or nxt.month != 3):
            fy = fy_of(d)
            # L3: harvest losses; L2: realise LT gains up to the exemption (sell and rebuy)
            for k in ("midcap150_momentum50", "midcap150"):
                if "L3" in levers:
                    for L in list(lots[k]):
                        if L[1] > px[k]:
                            v = L[0] * px[k]
                            lots[k].remove(L)
                            real["lt" if (d - L[2]).days > 365 else "st"] += L[0] * (px[k] - L[1])
                            hold_days.append((d - L[2]).days)
                            if q5 == "same_day":
                                lots[k].append([L[0], px[k], d])
                            else:
                                lots["cash"].append([v / px["cash"], px["cash"], d])
                                parked.append((d + pd.Timedelta(days=28), k, v))
                if "L2" in levers:
                    room = EXEMPT - max(0.0, real["lt"])
                    for L in list(lots[k]):
                        if room <= 0:
                            break
                        if (d - L[2]).days > 365 and px[k] > L[1]:
                            g_per = px[k] - L[1]
                            u = min(L[0], room / g_per)
                            real["lt"] += u * g_per
                            gains_pos["lt"] += u * g_per
                            hold_days.append((d - L[2]).days)
                            room -= u * g_per
                            L[0] -= u
                            if L[0] <= 1e-12:
                                lots[k].remove(L)
                            if q5 == "same_day":
                                lots[k].append([u, px[k], d])
                            else:
                                lots["cash"].append([u * px[k] / px["cash"], px["cash"], d])
                                parked.append((d + pd.Timedelta(days=28), k, u * px[k]))
            # rebalance to targets (L1: sell only lots > 365 days)
            V = sum(sum(l[0] for l in lots[k]) * px[k] for k in w)
            cur = {k: sum(l[0] for l in lots[k]) * px[k] for k in w}
            freed = 0.0
            for k in w:
                if cur[k] > V * w[k]:
                    freed += sell(k, cur[k] - V * w[k], d, only_lt="L1" in levers)
            short = {k: max(0.0, V * w[k] - cur[k]) for k in w}
            tot = sum(short.values())
            for k in w:
                if tot > 0:
                    buy(k, freed * short[k] / tot, d)
            t = tax.compute(fy, real["st"], real["lt"], real["slab"], mode, sur)
            real = {"st": 0.0, "lt": 0.0, "slab": 0.0}
            if t > 0:                                 # pay tax pro rata (the sale itself is next FY's realisation)
                V2 = sum(sum(l[0] for l in lots[k]) * px[k] for k in w)
                for k in w:
                    share = sum(l[0] for l in lots[k]) * px[k] / V2
                    sell(k, t * share, d)
        nav.append(sum(sum(l[0] for l in lots[k]) * px[k] for k in w))
        idx.append(d)
    d = R.index[-1]
    for k in w:
        sell(k, sum(l[0] for l in lots[k]) * px[k], d)
    t = tax.compute(fy_of(d), real["st"], real["lt"], real["slab"], mode, sur)
    liq = nav[-1] - t
    yrs = (d - t0).days / 365.25
    gp = gains_pos["st"] + gains_pos["lt"]
    return {"cagr": ((liq / CAP0) ** (1 / yrs) - 1) * 100, "nav": pd.Series(nav, index=pd.DatetimeIndex(idx)),
            "st_share": gains_pos["st"] / gp if gp > 0 else None, "avg_hold_days": float(np.mean(hold_days)) if hold_days else None}


def d1_equity_share() -> dict:
    """Weekly p95 = 25% (block 8, 5 seeds) point for the 50/50 mix, rounded to the nearest 5% (rec. G)."""
    R = d1_prices(False)
    rows = []
    rets = []
    for e in S.EQUITY:
        res = d1_run(R, e, set(), BASE)
        rets.append(res["nav"].pct_change().dropna().to_numpy())
        rows.append((e, res["cagr"]))
    X = np.array(rets).T
    p = np.median([C.p95_matrix(X, C.sb_idx(X.shape[0], 10_000, 156, 8, np.random.default_rng(s))) for s in W.SEEDS], axis=0)
    pts = [(e, float(pp), cg) for (e, cg), pp in zip(rows, p)]
    star = W.interp_at_cap(pts, 25.0)
    return {"grid": pts, "e_star": star["e_star"], "e_round": round(round(star["e_star"] / 0.05) * 0.05, 2)}


# ================================================================================================ trade-level engine (D2-D4)
def trade_after_tax(nav: pd.Series, trades: pd.DataFrame, scale: float, mode: str, sur: float, extra_st=None,
                    sleeve_gain: float = 0.0, sleeve_debt: bool = False) -> dict:
    """trades: entry_date, exit_date, pnl (rupees, after costs). FY tax paid out of NAV as a fraction of NAV at FY end.
    Unrealised gain at the end is liquidated as short-term. `extra_st`: {fy: rupees} added to ST realisations (L3)."""
    tr = trades.copy()
    tr["pnl"] = tr["pnl"] * scale
    tr["days"] = (pd.to_datetime(tr.exit_date) - pd.to_datetime(tr.entry_date)).dt.days
    tr["fy"] = pd.to_datetime(tr.exit_date).map(fy_of)
    tr["cls"] = np.where(tr["days"] > 365, "lt", "st")
    end = nav.index[-1]
    unreal = (nav.iloc[-1] - nav.iloc[0]) * scale - tr["pnl"].sum() - sleeve_gain
    by = {}
    for fy, g in tr.groupby("fy"):
        by[int(fy)] = {"st": float(g.loc[g.cls == "st", "pnl"].sum()), "lt": float(g.loc[g.cls == "lt", "pnl"].sum())}
    by.setdefault(fy_of(end), {"st": 0.0, "lt": 0.0})
    by[fy_of(end)]["st"] += unreal
    for fy, v in (extra_st or {}).items():
        by.setdefault(fy, {"st": 0.0, "lt": 0.0})["st"] += v
    # D2 arbitrage sleeve: held throughout, realised at liquidation (method §2): LT if taxed as equity, slab if debt
    slab_end = 0.0
    if sleeve_gain:
        if sleeve_debt:
            slab_end = sleeve_gain
        else:
            by[fy_of(end)]["lt"] += sleeve_gain
        unreal -= 0.0
    tax = Tax()
    nav_s = nav * scale
    drag, out = 1.0, nav_s.copy()
    fys = sorted(by)
    tax_by = {}
    for fy in fys:
        t = tax.compute(fy, by[fy]["st"], by[fy]["lt"], slab_end if fy == fy_of(end) else 0.0, mode, sur)
        tax_by[fy] = t
    vals = []
    for d, v in nav_s.items():
        vals.append(v * drag)
        f = fy_of(d)
        nxt = d + pd.Timedelta(days=1)
        if fy_of(nxt) != f and f in tax_by and v > 0:     # FY boundary: pay that FY's tax
            drag *= max(0.0, 1 - tax_by[f] / (v * drag))       # tax as a fraction of the after-tax NAV
            tax_by[f] = 0.0
    out = pd.Series(vals, index=nav_s.index)
    final = out.iloc[-1] - tax_by.get(fy_of(end), 0.0)          # terminal FY's tax at liquidation
    yrs = (end - nav.index[0]).days / 365.25
    pos = tr[tr.pnl > 0]
    return {"cagr": ((final / nav_s.iloc[0]) ** (1 / yrs) - 1) * 100,
            "st_share": float(pos.loc[pos.cls == "st", "pnl"].sum() / pos.pnl.sum()) if len(pos) else None,
            "avg_hold_days": float(tr["days"].mean()), "n_trades": int(len(tr))}


def run_0001(top_n: int, cost_mult: float):
    import run_0001_xsec_momentum as M
    from nq.engine.rebalance_book import RebalanceConfig, simulate_rebalance_book
    from nq.data.membership import load_membership
    from nq.universe import build_universe
    from run_bhanushali_path1 import corrected_universe
    f = CACHE / f"m0001_n{top_n}_c{cost_mult}.pkl"
    if f.exists():
        return pd.read_pickle(f)
    ohlcv, mem = corrected_universe(), load_membership()
    p = M.add_signals(build_universe(ohlcv, mem, start=M.START, end=M.END))
    keep = p["ticker"].isin(p.loc[p["size_band"] == M.BAND, "ticker"].unique())
    b = p[keep].copy()
    b["rank"] = np.where(b["eligible"] & (b["size_band"] == M.BAND) & b["nms"].notna(), b["nms"], np.nan)
    bt = simulate_rebalance_book(b, cfg=RebalanceConfig(**{**M.BOOK, "top_n": top_n, "cost_mult": cost_mult}),
                                 start=M.START, end=M.END, initial_capital=1_000_000.0)
    pd.to_pickle(bt, f)
    return bt


def bt_series(bt) -> tuple[pd.Series, pd.DataFrame]:
    ec = pd.DataFrame(bt["equity_curve"])
    nav = pd.Series(ec["equity"].astype(float).values, index=pd.to_datetime(ec["date"]))
    tr = pd.DataFrame(bt["trades"])
    tr = tr.assign(pnl=(tr["exit"] - tr["entry"]) * tr["qty"], entry_date=pd.to_datetime(tr["entry_date"]),
                   exit_date=pd.to_datetime(tr["exit_date"]))
    return nav, tr[["ticker", "entry_date", "exit_date", "pnl", "qty", "exit"]]


def window(nav, tr, a, b):
    n = nav[(nav.index >= pd.Timestamp(a)) & (nav.index <= pd.Timestamp(b))]
    t = tr[(pd.to_datetime(tr.exit_date) >= n.index[0]) & (pd.to_datetime(tr.exit_date) <= n.index[-1])]
    return n, t


def l1_defer(tr: pd.DataFrame, px: dict, last_day) -> tuple[pd.DataFrame, int]:
    """Exits in holding days 335-365 deferred to day 366's close (if inside the data)."""
    tr = tr.copy()
    days = (pd.to_datetime(tr.exit_date) - pd.to_datetime(tr.entry_date)).dt.days
    n = 0
    for i in tr.index[(days >= 335) & (days <= 365)]:
        r = tr.loc[i]
        d366 = pd.Timestamp(r.entry_date) + pd.Timedelta(days=366)
        s = px.get(r.ticker)
        if s is None or d366 > pd.Timestamp(last_day):
            continue
        c = s["Close"][s.index >= d366]
        if not len(c):
            continue
        tr.loc[i, "pnl"] = r.pnl + r.qty * (float(c.iloc[0]) - float(r.exit))
        tr.loc[i, "exit_date"] = c.index[0]
        n += 1
    return tr, n


def waterfall_trade(nav_g, nav_n, tr_n, scale, sur, sg=0.0, sd=False):
    yrs = (nav_n.index[-1] - nav_n.index[0]).days / 365.25
    g = ((nav_g.iloc[-1] / nav_g.iloc[0]) ** (1 / yrs) - 1) * 100
    n = ((nav_n.iloc[-1] / nav_n.iloc[0]) ** (1 / yrs) - 1) * 100
    st = trade_after_tax(nav_n, tr_n, scale, "st", sur, sleeve_gain=sg, sleeve_debt=sd)
    stlt = trade_after_tax(nav_n, tr_n, scale, "stlt", sur, sleeve_gain=sg, sleeve_debt=sd)
    full = trade_after_tax(nav_n, tr_n, scale, "full", sur, sleeve_gain=sg, sleeve_debt=sd)
    return {"gross": g, "costs": g - n, "stcg": n - st["cagr"], "ltcg": st["cagr"] - stlt["cagr"],
            "cess_surcharge": stlt["cagr"] - full["cagr"], "after_tax": full["cagr"],
            "st_share": full["st_share"], "avg_hold_days": full["avg_hold_days"], "n_trades": full["n_trades"]}


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True); CACHE.mkdir(parents=True, exist_ok=True)
    out = {"base_branch": list(BASE)}
    # ---- anchors
    d3n = run_0001(30, 1.0)
    m = d3n["metrics"]
    out["anchor_0001"] = {"cagr_pct": m.get("cagr_pct"), "sharpe": m.get("sharpe")}
    print("anchor 0001", out["anchor_0001"], flush=True)
    R_ter = W.returns({"midcap150_momentum50": -0.003}, ["midcap150_momentum50"])
    R_ter = R_ter[(R_ter.index >= pd.Timestamp("2017-01-06")) & (R_ter.index <= pd.Timestamp("2026-06-26"))]
    out["anchor_6040_2017_2026"] = W.simulate({"midcap150_momentum50": 0.6, "cash": 0.4}, R_ter)["at_cagr"]
    print("anchor 6040", out["anchor_6040_2017_2026"], flush=True)

    # ---- D1
    eq = d1_equity_share()
    e = eq["e_round"]
    out["d1_equity_share"] = eq
    print("D1 e*", eq["e_star"], "->", e, round(time.time() - t0), flush=True)
    Rg_full, Rn_full = d1_prices(True), d1_prices(False)
    wins = {"2006_2026": (Rn_full.index[0], Rn_full.index[-1]), "2017_2026": (pd.Timestamp("2017-01-06"), pd.Timestamp("2026-06-26"))}
    d1 = {}
    for wn, (a, b) in wins.items():
        Rg = Rg_full[(Rg_full.index >= a) & (Rg_full.index <= b)]
        Rn = Rn_full[(Rn_full.index >= a) & (Rn_full.index <= b)]
        res = {}
        for (q5, q6, sur) in BRANCHES:
            br = (q5, q6, sur)
            g = d1_run(Rg, e, set(), br, "none", costs=False)["cagr"]
            n = d1_run(Rn, e, set(), br, "none")["cagr"]
            st = d1_run(Rn, e, set(), br, "st")["cagr"]
            stlt = d1_run(Rn, e, set(), br, "stlt")["cagr"]
            full = d1_run(Rn, e, set(), br, "full")
            lev = {ln: d1_run(Rn, e, ls, br, "full")["cagr"] - full["cagr"] for ln, ls in LEVERS.items() if ln != "none"}
            res["|".join(map(str, br))] = {"gross": g, "costs": g - n, "stcg": n - st, "ltcg": st - stlt,
                                           "cess_surcharge": stlt - full["cagr"], "after_tax": full["cagr"],
                                           "st_share": full["st_share"], "avg_hold_days": full["avg_hold_days"], "levers_pp": lev}
        d1[wn] = res
        print("D1", wn, round(time.time() - t0), flush=True)
    out["D1"] = d1

    # ---- D2 / D3 (0001 engine) and D4 (swing)
    arb = W.weekly(S.nav(S.ARB_CODE))
    arb_d = S.nav(S.ARB_CODE).pct_change().dropna()
    from run_bhanushali_path1 import corrected_universe
    px_all = corrected_universe()
    px_all = {t: v.copy() for t, v in px_all.items()}
    for v in px_all.values():
        v.index = pd.DatetimeIndex(v.index).normalize()
    designs = {}
    for name, top_n in (("D2", 25), ("D3", 30)):
        g_nav, _ = bt_series(run_0001(top_n, 0.0))
        n_nav, n_tr = bt_series(run_0001(top_n, 1.0))
        if name == "D2":                                 # equity sleeve at D1's share, arbitrage ballast mixed daily
            def mix(nv):
                r = nv.pct_change().fillna(0)
                a = arb_d.reindex(r.index).fillna(0)
                return (1 + e * r + (1 - e) * a).cumprod() * nv.iloc[0]
            g_nav, n_nav = mix(g_nav), mix(n_nav)
            n_tr = n_tr.assign(pnl=n_tr.pnl * e)
        res = {}
        for wn, (a, b) in {"2017_2026": ("2017-01-01", "2026-06-30")}.items():
            gn, _ = window(g_nav, n_tr, a, b)
            nn, tt = window(n_nav, n_tr, a, b)
            for (q5, q6, sur) in BRANCHES:
                if q5 != "gap30":
                    continue                                  # Q5 only moves L2/L3, which are bounds / n.a. here
                sg = 0.0
                if name == "D2":                          # arbitrage sleeve gain over the window, at Rs 20L scale
                    aw = arb_d[(arb_d.index > nn.index[0]) & (arb_d.index <= nn.index[-1])]
                    sg = (1 - e) * float(nn.iloc[0]) * 2.0 * (float(np.prod(1 + aw)) - 1)
                sd = q6 == "debt"
                wf = waterfall_trade(gn, nn, tt, 2.0, sur, sg, sd)
                tl1, nl1 = l1_defer(tt, px_all, nn.index[-1])
                base = trade_after_tax(nn, tt, 2.0, "full", sur, sleeve_gain=sg, sleeve_debt=sd)["cagr"]
                l1 = trade_after_tax(nn, tl1, 2.0, "full", sur, sleeve_gain=sg, sleeve_debt=sd)["cagr"] - base
                l2_bound = 100 * (EXEMPT * LTCG * (1 + sur) * (1 + CESS)) / (nn.mean() * 2.0)
                wf["levers_pp"] = {"L1": l1, "L1_trades_deferred": nl1, "L2_upper_bound": l2_bound, "L3": None,
                                   "L3_note": "n/a: the 0001 engine exposes no holdings snapshot"}
                res[f"{q5}|{q6}|{sur}"] = wf
        designs[name] = res
        print(name, round(time.time() - t0), flush=True)
    # D4 swing
    from nq.lab import runs as L
    from nq.lab import ensemble as E
    rep = L.replay({}, use_cache=True)
    R94 = L._engine()[0]
    ctx = E.prepare_context()
    led_g = []
    outg = R94.backtest(ctx.P, ctx.mem, ledger=led_g, a_grade=ctx.a_grade("default"), **L.engine_kwargs({}),
                        demerger_events=ctx.events, cost_off=True)
    nav_g = pd.Series(outg["curve"], dtype=float); nav_g.index = pd.DatetimeIndex(nav_g.index).normalize()
    nav_n = rep["nav"]; nav_n.index = pd.DatetimeIndex(nav_n.index).normalize()
    led = pd.DataFrame(rep["ledger"])
    pl = pd.DataFrame(rep["position_log"]); pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    shares_last = {}
    for r in led.itertuples():
        x = pl[(pl.tkr == r.tkr) & (pl.date < pd.Timestamp(r.exit_date))]
        shares_last[(r.tkr, str(r.entry_date))] = float(x.shares.iloc[-1]) if len(x) else np.nan
    d4tr = pd.DataFrame({"ticker": led.tkr, "entry_date": led.entry_date, "exit_date": led.exit_date, "pnl": led.net_pnl,
                         "qty": [shares_last[(t, str(e_))] for t, e_ in zip(led.tkr, led.entry_date)], "exit": led.exit_px})
    d4tr["entry_date"], d4tr["exit_date"] = pd.to_datetime(d4tr.entry_date), pd.to_datetime(d4tr.exit_date)
    d4tr = d4tr[d4tr.exit_date.notna()]
    cut = L.cut_universe(L._engine()[3]())
    px_cut = {t: v.copy() for t, v in cut.items()}
    for v in px_cut.values():
        v.index = pd.DatetimeIndex(v.index).normalize()
    res = {}
    for (q5, q6, sur) in BRANCHES:
        if q6 != "equity":
            continue                                          # the swing book holds no arbitrage leg
        wf = waterfall_trade(nav_g, nav_n, d4tr, 2.0, sur)
        base = trade_after_tax(nav_n, d4tr, 2.0, "full", sur)["cagr"]
        tl1, nl1 = l1_defer(d4tr, px_cut, nav_n.index[-1])
        l1 = trade_after_tax(nav_n, tl1, 2.0, "full", sur)["cagr"] - base
        # L3: March harvest from the position log (open positions in loss at the last March session)
        extra, add_back = {}, []
        marches = pl[pl.date.dt.month == 3].groupby(pl.date.dt.year)["date"].max()
        tr_l3 = d4tr.copy()
        for y, dlast in marches.items():
            snap = pl[pl.date == dlast]
            for s_ in snap.itertuples():
                loss = s_.shares * (s_.mark_px - s_.entry) * 2.0
                if loss < 0:
                    extra[fy_of(dlast)] = extra.get(fy_of(dlast), 0.0) + loss
                    m_ = (tr_l3.ticker == s_.tkr) & (pd.to_datetime(tr_l3.exit_date) > dlast) & (pd.to_datetime(tr_l3.entry_date) <= dlast)
                    if m_.any():
                        j = tr_l3.index[m_][0]
                        gap_cost = 0.0
                        if q5 == "gap30":
                            ser = px_cut.get(s_.tkr)
                            if ser is not None:
                                c0 = ser["Close"][ser.index <= dlast]
                                c1 = ser["Close"][ser.index <= dlast + pd.Timedelta(days=30)]
                                if len(c0) and len(c1):
                                    gap_cost = -s_.shares * (float(c1.iloc[-1]) - float(c0.iloc[-1]))
                        tr_l3.loc[j, "pnl"] = tr_l3.loc[j, "pnl"] - loss / 2.0 + gap_cost
                        tr_l3.loc[j, "entry_date"] = dlast            # the rebought lot restarts its clock
        l3 = trade_after_tax(nav_n, tr_l3, 2.0, "full", sur, extra_st=extra)["cagr"] - base
        l2_bound = 100 * (EXEMPT * LTCG * (1 + sur) * (1 + CESS)) / (nav_n.mean() * 2.0)
        wf["levers_pp"] = {"L1": l1, "L1_trades_deferred": nl1, "L2_upper_bound": l2_bound, "L3": l3}
        res[f"{q5}|{q6}|{sur}"] = wf
    designs["D4"] = {"2019_2024": res, "anchor_sharpe_live_book": float(rep["sharpe"])}
    out["D2"], out["D3"] = {"2017_2026": designs["D2"]}, {"2017_2026": designs["D3"]}
    out["D4"] = designs["D4"]
    out["seconds"] = round(time.time() - t0)
    (OUT / "rp04.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print("wrote", round(time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
