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


def d1_run(R: pd.DataFrame, e: float, levers: set, branch: tuple, mode: str = "full", costs: bool = True,
           weights: dict | None = None) -> dict:
    """Weekly lot-level fund book. Weights: e/2 Momentum 50, e/2 Midcap 150, 1-e arbitrage. Annual March rebalance."""
    q5, q6, sur = branch
    w = weights or {"midcap150_momentum50": e / 2, "midcap150": e / 2, "cash": 1 - e}
    w = {**{"midcap150_momentum50": 0.0, "midcap150": 0.0, "cash": 0.0}, **w}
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
    idx = list(nav_s.index)
    for j, (d, v) in enumerate(nav_s.items()):
        vals.append(v * drag)
        f = fy_of(d)
        last_of_fy = (j + 1 == len(idx)) or (fy_of(idx[j + 1]) != f)    # ADDENDUM §0: the last NAV date of the FY
        if last_of_fy and j + 1 < len(idx) and f in tax_by and v > 0:   # (the terminal FY is paid at liquidation)
            drag *= max(0.0, 1 - tax_by[f] / (v * drag))
            tax_by[f] = 0.0
    out = pd.Series(vals, index=nav_s.index)
    final = out.iloc[-1] - tax_by.get(fy_of(end), 0.0)          # terminal FY's tax at liquidation
    yrs = (end - nav.index[0]).days / 365.25
    pos = tr[tr.pnl > 0]
    return {"cagr": ((final / nav_s.iloc[0]) ** (1 / yrs) - 1) * 100, "series": out,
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


# ================================================================================================ ADDENDUM (2026-12-03)
SEEDS5 = [20261202 + i for i in range(5)]


def p95_med(r: np.ndarray, block: int = 8, n: int = 10_000) -> float:
    X = np.asarray(r, float)[:, None]
    return float(np.median([C.p95_matrix(X, C.sb_idx(len(r), n, 156, block, np.random.default_rng(s)))[0] for s in SEEDS5]))


def wk(series: pd.Series) -> pd.Series:
    return series.resample("W-FRI").last().dropna().pct_change().dropna()


def d1_waterfall(Rg, Rn, e, weights=None) -> dict:
    br = BASE
    g = d1_run(Rg, e, set(), br, "none", costs=False, weights=weights)["cagr"]
    n = d1_run(Rn, e, set(), br, "none", weights=weights)["cagr"]
    st = d1_run(Rn, e, set(), br, "st", weights=weights)["cagr"]
    stlt = d1_run(Rn, e, set(), br, "stlt", weights=weights)["cagr"]
    full = d1_run(Rn, e, set(), br, "full", weights=weights)
    return {"gross": g, "costs": g - n, "stcg": n - st, "ltcg": st - stlt, "cess_surcharge": stlt - full["cagr"],
            "after_tax": full["cagr"], "st_share": full["st_share"], "avg_hold_days": full["avg_hold_days"], "_nav": full["nav"]}


def paired_gap(ra: pd.Series, rb: pd.Series, n: int = 2000, block: int = 8, seed: int = 20261203) -> dict:
    j = pd.concat([ra, rb], axis=1, join="inner").dropna()
    a, b = j.iloc[:, 0].to_numpy(), j.iloc[:, 1].to_numpy()
    T = len(j)
    idx = C.sb_idx(T, n, T, block, np.random.default_rng(seed))
    ga = np.prod(1 + a[idx], axis=1) ** (52 / T) - 1
    gb = np.prod(1 + b[idx], axis=1) ** (52 / T) - 1
    d = (ga - gb) * 100
    pt = ((np.prod(1 + a) ** (52 / T)) - (np.prod(1 + b) ** (52 / T))) * 100
    return {"weeks": T, "gap_mtm_pp": float(pt), "ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]}


def sharpe_w(r: pd.Series) -> float:
    return float(r.mean() / r.std() * np.sqrt(52))


def addendum() -> int:
    t0 = time.time()
    main_out = json.loads((OUT / "rp04.json").read_text())
    e = main_out["d1_equity_share"]["e_round"]
    Rg_full, Rn_full = d1_prices(True), d1_prices(False)
    W_ = {"2006_2026": (Rn_full.index[0], Rn_full.index[-1]), "2017_2026": (pd.Timestamp("2017-01-06"), pd.Timestamp("2026-06-26")),
          "2019_2024": (pd.Timestamp("2019-01-04"), pd.Timestamp("2024-06-28"))}
    sl = lambda R, w: R[(R.index >= W_[w][0]) & (R.index <= W_[w][1])]
    out = {"d1_equity": e}
    # §1 D1 risk
    d1 = {}
    for w in W_:
        res = d1_run(sl(Rn_full, w), e, set(), BASE)
        r = res["nav"].pct_change().dropna()
        d1[w] = {"after_tax": res["cagr"], "p95_block8": p95_med(r.to_numpy()), "sharpe_after_tax": sharpe_w(r),
                 "replays": {k: W.replay(res["nav"], a, b) for k, (a, b) in W.REPLAYS.items()
                             if pd.Timestamp(a) >= res["nav"].index[0] and pd.Timestamp(b) <= res["nav"].index[-1] + pd.Timedelta(days=7)},
                 "_r": r}
    for w in d1:
        d1[w]["meets_minus25"] = bool(d1[w]["p95_block8"] <= 25.0)
    out["D1_risk"] = {w: {k: v for k, v in d.items() if k != "_r"} for w, d in d1.items()}
    print("D1 risk", out["D1_risk"], round(time.time() - t0), flush=True)
    # §2 D0 / D0b
    d0 = {}
    for name, wts in (("D0", {"midcap150_momentum50": 1.0}), ("D0b", {"midcap150_momentum50": 0.5, "midcap150": 0.5})):
        d0[name] = {}
        for w in ("2017_2026", "2019_2024"):
            wf = d1_waterfall(sl(Rg_full, w), sl(Rn_full, w), 1.0, weights=wts)
            r = wf.pop("_nav").pct_change().dropna()
            wf.update(p95_block8=p95_med(r.to_numpy()), sharpe_after_tax=sharpe_w(r))
            wf["_r"] = r
            d0[name][w] = wf
    out["D0"] = {n: {w: {k: v for k, v in d.items() if k != "_r"} for w, d in x.items()} for n, x in d0.items()}
    print("D0", {n: {w: round(d['after_tax'], 2) for w, d in x.items()} for n, x in out["D0"].items()}, round(time.time() - t0), flush=True)
    # D3 / D4 after-tax weekly series (corrected engine)
    n3, t3 = bt_series(run_0001(30, 1.0))
    n3, t3 = window(n3, t3, "2017-01-01", "2026-06-30")
    a3 = trade_after_tax(n3, t3, 2.0, "full", 0.0)
    from nq.lab import runs as L
    rep = L.replay({}, use_cache=True)
    nav4 = rep["nav"]; nav4.index = pd.DatetimeIndex(nav4.index).normalize()
    led = pd.DataFrame(rep["ledger"])
    t4 = pd.DataFrame({"ticker": led.tkr, "entry_date": pd.to_datetime(led.entry_date), "exit_date": pd.to_datetime(led.exit_date),
                       "pnl": led.net_pnl})
    t4 = t4[t4.exit_date.notna()]
    a4 = trade_after_tax(nav4, t4, 2.0, "full", 0.0)
    r3, r4 = wk(a3["series"]), wk(a4["series"])
    arb_w = W.weekly(S.nav(S.ARB_CODE)).pct_change().dropna()
    # §3 equal exposure
    eq = {}
    for book, rb, a_cg, w in (("D3", r3, a3["cagr"], "2017_2026"), ("D4", r4, a4["cagr"], "2019_2024")):
        r0 = d0["D0"][w]["_r"]
        eq[f"{book}_vs_D0_{w}"] = {"book_after_tax": a_cg, "D0_after_tax": d0["D0"][w]["after_tax"],
                                   "gap_liquidation_pp": a_cg - d0["D0"][w]["after_tax"],
                                   "book_sharpe_after_tax": sharpe_w(rb), "D0_sharpe_after_tax": d0["D0"][w]["sharpe_after_tax"],
                                   "book_p95_block8": p95_med(rb.to_numpy()), "D0_p95_block8": d0["D0"][w]["p95_block8"],
                                   **paired_gap(rb, r0)}
    out["equal_exposure"] = eq
    print("equal exposure", {k: (round(v['gap_liquidation_pp'], 2), [round(x, 2) for x in v['ci95']]) for k, v in eq.items()}, round(time.time() - t0), flush=True)
    # §4 equal risk: scale D3 / D4 with arbitrage to D1's p95 on the same window
    er = {}
    for book, rb, w in (("D3", r3, "2017_2026"), ("D4", r4, "2019_2024")):
        tgt = d1[w]["p95_block8"]
        a_ = arb_w.reindex(rb.index).fillna(0) * (1 - LTCG)
        lo, hi = 0.0, 1.0
        for _ in range(18):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if p95_med((mid * rb + (1 - mid) * a_).to_numpy(), n=4000) < tgt else (lo, mid)
        k = (lo + hi) / 2
        rs = k * rb + (1 - k) * a_
        T = len(rs)
        cg = (np.prod(1 + rs) ** (52 / T) - 1) * 100
        d1r = d1[w]["_r"]
        d1cg = (np.prod(1 + d1r) ** (52 / len(d1r)) - 1) * 100
        er[f"{book}_at_D1_risk_{w}"] = {"target_p95": tgt, "k_equity_book": k, "scaled_after_tax_cagr_mtm": cg,
                                        "D1_after_tax_cagr_mtm": d1cg, "gap_pp": cg - d1cg, **paired_gap(rs, d1r)}
    out["equal_risk"] = er
    print("equal risk", {k: (round(v['k_equity_book'], 3), round(v['gap_pp'], 2)) for k, v in er.items()}, round(time.time() - t0), flush=True)
    out["D4_corrected_waterfall_base"] = json.loads((OUT / "rp04.json").read_text())["D4"]["2019_2024"].get("gap30|equity|0.0")
    (OUT / "rp04_addendum.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print("wrote addendum", round(time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":
    main()
    raise SystemExit(addendum())
