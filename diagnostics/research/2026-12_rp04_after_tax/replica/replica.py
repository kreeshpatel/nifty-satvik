"""BLIND REPLICA of RP-04 (after-tax by design) — written from 2026-12_rp04_after_tax_METHOD.md only.

Not the engine. Not the study script. Plain lot-level code; see RESULT.md for every ambiguity resolved.
Run:  python diagnostics/research/2026-12_rp04_after_tax/replica/replica.py
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
TRI_DIR = ROOT / "diagnostics/research/benchmarks/tri/long"
AMFI = ROOT / ".cache/rp02_raw/amfi"

START_CAP = 2_000_000.0
STAMP = 0.00005          # buy stamp 0.005%
STT_MF = 0.00001         # equity-MF redemption STT 0.001%
LT_DAYS = 365            # long-term when held > 365 days
EXEMPT = 125_000.0
CF_YEARS = 8
ST_RATE, LT_RATE, CESS = 0.20, 0.125, 0.04


# ----------------------------------------------------------------------------- data
def amfi_nav(code: int) -> pd.Series:
    d = json.loads((AMFI / f"{code}.json").read_text())["data"]
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in d}).sort_index()
    return s[s > 0]


def tri(name: str) -> pd.Series:
    return pd.read_csv(TRI_DIR / f"{name}.csv", parse_dates=["date"]).set_index("date")["tri"].sort_index()


def midcap150_td() -> dict:
    t = tri("midcap150")
    per = {}
    for c in (147622, 148726, 148807, 149389):
        s = amfi_nav(c)
        com = s.index.intersection(t.index)
        a, b = com[0], com[-1]
        y = (b - a).days / 365.25
        per[c] = (s[b] / s[a]) ** (1 / y) - (t[b] / t[a]) ** (1 / y)
    return {"per_fund": per, "median": float(np.median(list(per.values())))}


def mom50_td() -> float:
    j = json.loads((ROOT / "diagnostics/research/2026-12_index_sleeve/rp08_funds.json").read_text())
    return float(j["td_feed"]["midcap150_momentum50"])


def cash_leg_daily() -> pd.Series:
    """HDFC Liquid regular x (1-0.30%/yr) up to the first Kotak arbitrage NAV, then Kotak arbitrage direct."""
    liq = amfi_nav(100868)
    kot = amfi_nav(119771)
    link = kot.index[0]
    t0 = liq.index[0]
    proxy = liq * (1 - 0.003) ** ((liq.index - t0).days / 365.25)
    proxy = proxy[proxy.index <= link]
    if link not in proxy.index:                    # last proxy value on/before link
        proxy.loc[link] = proxy.iloc[-1]
    base = proxy.loc[link]
    k = kot[kot.index > link] / kot.loc[link] * base
    return pd.concat([proxy.sort_index(), k]).sort_index()


def weekly(s: pd.Series, fridays: pd.DatetimeIndex) -> pd.Series:
    """Last value on or before each Friday."""
    return s.reindex(s.index.union(fridays)).ffill().reindex(fridays)


def fridays(start: str, end: str) -> pd.DatetimeIndex:
    return pd.date_range(start, end, freq="W-FRI")


def last_fri_march(fr: pd.DatetimeIndex) -> set:
    out = set()
    for y in sorted(set(fr.year)):
        m = fr[(fr.year == y) & (fr.month == 3)]
        if len(m):
            out.add(m[-1])
    return out


def fy_of(d: pd.Timestamp) -> int:
    """FY labelled by its starting year (Apr y .. Mar y+1)."""
    return d.year if d.month >= 4 else d.year - 1


# ----------------------------------------------------------------------------- tax
class Tax:
    """FY tax with set-off and 8-year carry-forward. Rates parametrised so the waterfall can switch heads on."""

    def __init__(self, st_rate=ST_RATE, lt_rate=LT_RATE, mult=1.0):
        self.st_rate, self.lt_rate, self.mult = st_rate, lt_rate, mult
        self.cf_st: list[list] = []  # [fy, amount]
        self.cf_lt: list[list] = []

    def compute(self, fy: int, real: list[tuple], commit: bool):
        """real = [(gain, is_lt)]. Returns tax. commit=True updates carry-forwards."""
        stg = sum(g for g, lt in real if not lt and g > 0)
        stl = -sum(g for g, lt in real if not lt and g < 0)
        ltg = sum(g for g, lt in real if lt and g > 0)
        ltl = -sum(g for g, lt in real if lt and g < 0)
        st, lt = stg - stl, ltg - ltl
        new_stcl = new_ltcl = 0.0
        if lt < 0:
            new_ltcl, lt = -lt, 0.0
        if st < 0:
            stcl = -st
            st = 0.0
            use = min(stcl, lt)
            lt -= use
            new_stcl = stcl - use
        cf_st = [[f, a] for f, a in copy.deepcopy(self.cf_st) if fy - f <= CF_YEARS and a > 0]
        cf_lt = [[f, a] for f, a in copy.deepcopy(self.cf_lt) if fy - f <= CF_YEARS and a > 0]
        for e in cf_st:                    # brought-forward STCL: against STCG then LTCG
            u = min(e[1], st); st -= u; e[1] -= u
            u = min(e[1], lt); lt -= u; e[1] -= u
        for e in cf_lt:                    # brought-forward LTCL: against LTCG only
            u = min(e[1], lt); lt -= u; e[1] -= u
        lt_tax_base = max(0.0, lt - EXEMPT)
        tax = (self.st_rate * st + self.lt_rate * lt_tax_base) * self.mult
        if commit:
            cf_st = [e for e in cf_st if e[1] > 1e-9]
            cf_lt = [e for e in cf_lt if e[1] > 1e-9]
            if new_stcl > 0:
                cf_st.append([fy, new_stcl])
            if new_ltcl > 0:
                cf_lt.append([fy, new_ltcl])
            self.cf_st, self.cf_lt = cf_st, cf_lt
        return tax


# ----------------------------------------------------------------------------- D1 fund book
class Book:
    def __init__(self, costs: bool, tax: Tax | None):
        self.lots: dict[str, list[list]] = {}   # asset -> [[units, basis_per_unit, buy_date]]
        self.parked: list[dict] = []             # L3 gap: {'arb_lots':[...], 'target':asset, 'due':date}
        self.costs, self.tax = costs, tax
        self.real: list[tuple] = []              # current FY realisations (gain, lt)
        self.log: list[tuple] = []               # all realisations (date, gain, lt, days, proceeds)

    def value(self, p, a=None):
        assets = [a] if a else list(self.lots)
        v = sum(u * p[x] for x in assets for u, _, _ in self.lots.get(x, []))
        if a is None:
            v += sum(u * p["arb"] for pk in self.parked for u, _, _ in pk["lots"])
        return v

    def buy(self, a, cash, p, d, into=None):
        if cash <= 0:
            return
        st = STAMP if self.costs else 0.0
        units = cash / (p[a] * (1 + st))
        (into if into is not None else self.lots.setdefault(a, [])).append([units, cash / units, d])

    def _sell_lot(self, lot, units, price, d):
        stt = STT_MF if self.costs else 0.0
        proceeds = units * price * (1 - stt)
        gain = units * price - units * lot[1]   # STT not deductible
        days = (d - lot[2]).days
        lt = days > LT_DAYS
        self.real.append((gain, lt))
        self.log.append((d, gain, lt, days, units * price))
        lot[0] -= units
        return proceeds

    def sell_value(self, a, val, p, d, lt_only=False, lots=None):
        """Sell `val` (gross) of asset a FIFO. Returns net proceeds."""
        lots = self.lots.get(a, []) if lots is None else lots
        need = val / p[a]
        got = 0.0
        for lot in lots:
            if need <= 1e-12:
                break
            if lt_only and (d - lot[2]).days <= LT_DAYS:
                break                               # FIFO: later lots are younger
            u = min(lot[0], need)
            got += self._sell_lot(lot, u, p[a], d)
            need -= u
        lots[:] = [l for l in lots if l[0] > 1e-12]
        return got

    def lt_value(self, a, p, d):
        return sum(u * p[a] for u, _, bd in self.lots.get(a, []) if (d - bd).days > LT_DAYS)

    # ---------------------------------------------------------------- rebalance with tax fixed point
    def rebalance(self, w, p, d, close_fy: bool, l1=False):
        fy = fy_of(d)
        snap = copy.deepcopy((self.lots, self.real, self.log))
        T = 0.0
        for _ in range(60):
            self.lots, self.real, self.log = copy.deepcopy(snap)
            self._retarget(w, p, d, T, l1)
            T_new = self.tax.compute(fy, self.real, commit=False) if (self.tax and close_fy) else 0.0
            if abs(T_new - T) < 0.01:
                break
            T = T_new
        if self.tax and close_fy:
            self.tax.compute(fy, self.real, commit=True)
            self.real = []
        return T

    def _retarget(self, w, p, d, T, l1):
        V = self.value(p)
        base = V - T
        parked_val = {a: 0.0 for a in w}
        for pk in self.parked:
            parked_val[pk["target"]] += sum(u * p["arb"] for u, _, _ in pk["lots"])
        cur = {a: self.value(p, a) + parked_val[a] for a in w}
        tgt = {a: w[a] * base for a in w}
        cash = 0.0
        for a in w:                                   # sells
            ex = cur[a] - tgt[a]
            if ex > 0:
                sellable = self.value(p, a) if not l1 else self.lt_value(a, p, d)
                cash += self.sell_value(a, min(ex, sellable), p, d, lt_only=l1)
        cash -= T
        if cash < 0:                                  # L1 only: tax shortfall
            order = sorted(w, key=lambda a: -(self.value(p, a) + parked_val[a] - tgt[a]))
            for a in order:
                if cash >= 0:
                    break
                cash += self.sell_value(a, min(-cash, self.lt_value(a, p, d)), p, d, lt_only=True)
            for a in order:
                if cash >= 0:
                    break
                cash += self.sell_value(a, min(-cash, self.value(p, a)), p, d)
        cur = {a: self.value(p, a) + parked_val[a] for a in w}
        deficit = {a: max(0.0, tgt[a] - cur[a]) for a in w}
        tot = sum(deficit.values())
        if cash > 0 and tot > 0:
            for a in w:
                self.buy(a, cash * deficit[a] / tot, p, d)
        elif cash > 0:
            for a in w:
                self.buy(a, cash * w[a], p, d)

    def harvest(self, p, d, same_day: bool):
        """L3: sell every lot in loss; same_day rebuy, or park in arbitrage for 4 weeks."""
        for a in list(self.lots):
            keep = []
            for lot in self.lots[a]:
                if p[a] < lot[1] and lot[0] > 0:
                    u = lot[0]
                    proceeds = self._sell_lot(lot, u, p[a], d)
                    if same_day or a == "arb":
                        self.buy(a, proceeds, p, d, into=keep)
                    else:
                        pk = {"target": a, "lots": [], "due": d + pd.Timedelta(days=28)}
                        self.buy("arb", proceeds, p, d, into=pk["lots"])
                        self.parked.append(pk)
                else:
                    keep.append(lot)
            self.lots[a] = sorted([l for l in keep if l[0] > 1e-12], key=lambda l: l[2])

    def unpark(self, p, d):
        rest = []
        for pk in self.parked:
            if d >= pk["due"]:
                cash = 0.0
                for lot in pk["lots"]:
                    cash += self._sell_lot(lot, lot[0], p["arb"], d)
                self.buy(pk["target"], cash, p, d)
            else:
                rest.append(pk)
        self.parked = rest


def d1_prices(start, end, gross: bool, td_mom: float, td_mid: float, ter_only=None):
    fr = fridays(start, end)
    fr = fr[(fr >= pd.Timestamp(start)) & (fr <= pd.Timestamp(end))]
    mom = weekly(tri("midcap150_momentum50"), fr)
    mid = weekly(tri("midcap150"), fr)
    arb = weekly(cash_leg_daily(), fr)
    yrs = (fr - fr[0]).days / 365.25
    if not gross:
        mom = mom * (1 + td_mom) ** yrs
        mid = mid * (1 + td_mid) ** yrs
    return pd.DataFrame({"mom": mom.values, "mid": mid.values, "arb": arb.values}, index=fr)


def run_d1(px: pd.DataFrame, w: dict, *, costs: bool, tax: Tax | None, l1=False, l3=None):
    """l3 None / 'same_day' / 'gap'. Returns dict with liquidation value, MTM series, realisation log."""
    book = Book(costs, tax)
    dates = px.index
    marches = last_fri_march(dates)
    d0 = dates[0]
    p0 = px.iloc[0].to_dict()
    for a in w:
        book.buy(a, START_CAP * w[a], p0, d0)
    mtm = [book.value(p0)]
    taxes = []
    for d in dates[1:]:
        p = px.loc[d].to_dict()
        if book.parked:
            book.unpark(p, d)
        if d in marches:
            if l3:
                book.harvest(p, d, same_day=(l3 == "same_day"))
            T = book.rebalance(w, p, d, close_fy=True, l1=l1)
            taxes.append((str(d.date()), T))
        mtm.append(book.value(p))
    # terminal liquidation
    d = dates[-1]
    p = px.iloc[-1].to_dict()
    gross_v = book.value(p)
    proceeds = 0.0
    for pk in book.parked:
        for lot in pk["lots"]:
            proceeds += book._sell_lot(lot, lot[0], p["arb"], d)
    book.parked = []
    for a in list(book.lots):
        for lot in book.lots[a]:
            proceeds += book._sell_lot(lot, lot[0], p[a], d)
        book.lots[a] = []
    Tend = book.tax.compute(fy_of(d), book.real, commit=True) if book.tax else 0.0
    liq = proceeds - Tend
    yrs = (dates[-1] - dates[0]).days / 365.25
    return {"liq": liq, "cagr": (liq / START_CAP) ** (1 / yrs) - 1, "mtm": pd.Series(mtm, index=dates),
            "log": book.log, "taxes": taxes + [(str(d.date()), Tend)], "pre_liq_value": gross_v}


def real_stats(log):
    pos = [(g, lt) for _, g, lt, _, _ in log if g > 0]
    tot = sum(g for g, _ in pos)
    st = sum(g for g, lt in pos if not lt)
    procs = sum(pr for *_, pr in log)
    return {"pct_gains_short_term": st / tot if tot else float("nan"),
            "avg_hold_days_count": float(np.mean([dd for _, _, _, dd, _ in log])) if log else float("nan"),
            "avg_hold_days_value_wtd": sum(dd * pr for _, _, _, dd, pr in log) / procs if procs else float("nan"),
            "n_realisations": len(log)}


def d1_waterfall(start, end, e, td_mom, td_mid, surcharge=0.0):
    w = {"mom": e / 2, "mid": e / 2, "arb": 1 - e}
    pxg = d1_prices(start, end, True, td_mom, td_mid)
    pxn = d1_prices(start, end, False, td_mom, td_mid)
    r1 = run_d1(pxg, w, costs=False, tax=None)
    r2 = run_d1(pxn, w, costs=True, tax=None)
    r3 = run_d1(pxn, w, costs=True, tax=Tax(ST_RATE, 0.0, 1.0))
    r4 = run_d1(pxn, w, costs=True, tax=Tax(ST_RATE, LT_RATE, 1.0))
    m = (1 + surcharge) * (1 + CESS)
    r5 = run_d1(pxn, w, costs=True, tax=Tax(ST_RATE, LT_RATE, m))
    out = {"window": [str(pxn.index[0].date()), str(pxn.index[-1].date())], "weights": w,
           "gross_cagr": r1["cagr"], "after_costs_cagr": r2["cagr"], "after_stcg_cagr": r3["cagr"],
           "after_ltcg_cagr": r4["cagr"], "after_tax_cagr": r5["cagr"],
           "step_costs_pp": 100 * (r2["cagr"] - r1["cagr"]), "step_stcg_pp": 100 * (r3["cagr"] - r2["cagr"]),
           "step_ltcg_pp": 100 * (r4["cagr"] - r3["cagr"]), "step_cess_pp": 100 * (r5["cagr"] - r4["cagr"]),
           **real_stats(r5["log"]),
           "realisation_stats_excl_terminal": real_stats([x for x in r5["log"] if x[0] != pxn.index[-1]])}
    lev = {}
    for name, kw in {"L1": {"l1": True}, "L3_gap": {"l3": "gap"}, "L3_same_day": {"l3": "same_day"}}.items():
        r = run_d1(pxn, w, costs=True, tax=Tax(ST_RATE, LT_RATE, m), **kw)
        lev[name] = {"after_tax_cagr": r["cagr"], "pp_per_yr": 100 * (r["cagr"] - r5["cagr"])}
    out["levers"] = lev
    return out, r5


# ----------------------------------------------------------------------------- bootstrap p95
def stationary_idx(n, n_paths, L, block, rng):
    idx = np.empty((n_paths, L), dtype=np.int64)
    idx[:, 0] = rng.integers(0, n, n_paths)
    for t in range(1, L):
        new = rng.random(n_paths) < 1.0 / block
        idx[:, t] = np.where(new, rng.integers(0, n, n_paths), (idx[:, t - 1] + 1) % n)
    return idx


def p95_mdd(r: np.ndarray, idx: np.ndarray) -> float:
    paths = r[idx]
    w = np.cumprod(1 + paths, axis=1)
    w = np.concatenate([np.ones((w.shape[0], 1)), w], axis=1)
    dd = 1 - w / np.maximum.accumulate(w, axis=1)
    return float(np.percentile(dd.max(axis=1), 95))


def d1_equity_share(td_mom, td_mid, start="2006-04-07", end="2026-11-27", block=8):
    px = d1_prices(start, end, False, td_mom, td_mid)
    grid = np.round(np.arange(0.30, 1.0001, 0.05), 2)
    rets = {}
    for e in grid:
        w = {"mom": e / 2, "mid": e / 2, "arb": 1 - e}
        r = run_d1(px, w, costs=True, tax=Tax(ST_RATE, LT_RATE, 1 + CESS))
        rets[e] = r["mtm"].pct_change().dropna().values
    n = len(next(iter(rets.values())))
    per_seed = []
    table = {}
    for s in range(5):
        rng = np.random.default_rng(20261202 + s)
        idx = stationary_idx(n, 10_000, 156, block, rng)
        p = np.array([p95_mdd(rets[e], idx) for e in grid])
        table[20261202 + s] = dict(zip([float(x) for x in grid], p.tolist()))
        estar = None
        if p[-1] <= 0.25:
            estar = 1.0
        else:
            for i in range(len(grid) - 1):
                if p[i] <= 0.25 < p[i + 1]:
                    estar = grid[i] + (0.25 - p[i]) / (p[i + 1] - p[i]) * (grid[i + 1] - grid[i])
                    break
            if estar is None and p[0] > 0.25:
                estar = float("nan")
        per_seed.append(float(estar))
    med = float(np.median(per_seed))
    return {"per_seed_estar": per_seed, "median_estar": med, "rounded_5pct": round(med * 20) / 20,
            "p95_table": table, "n_weeks": n}


def anchor_6040(td=-0.003):
    px = d1_prices("2017-01-06", "2026-06-26", False, td, td)
    w = {"mom": 0.60, "arb": 0.40}
    px = px[["mom", "arb"]]
    r = run_d1(px, w, costs=True, tax=Tax(ST_RATE, LT_RATE, 1 + CESS))
    return {"after_tax_cagr": r["cagr"], "target": 0.1575}


# ----------------------------------------------------------------------------- D4 swing book
def d4_runs():
    sys.path.insert(0, str(ROOT))
    from nq.lab.runs import replay, _engine, cut_universe, assert_within_cut, engine_kwargs
    from nq.data.membership import load_membership
    net = replay({})
    R94, live, load_demerger_rows, corrected_universe = _engine()
    cut = cut_universe(corrected_universe())
    assert_within_cut(cut)
    P = R94.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None)
    events = R94.build_demerger_events(cut, load_demerger_rows(), **{**live["LIVE_PREP"], "as_of": as_of})
    mem = load_membership()
    kw = engine_kwargs({})
    led, plog, elog = [], [], []
    out = R94.backtest(P, mem, cost_off=True, ledger=led, a_grade=R94.grade_a_entries(P), **kw,
                       demerger_events=events, position_log=plog, event_log=elog)
    g = pd.Series(out["curve"], dtype=float)
    g.index = pd.DatetimeIndex(g.index).normalize()
    g = g[~g.index.duplicated(keep="last")].sort_index()
    g = g[g.index >= pd.Timestamp("2019-01-01")]
    return net, g, P


def d4_tax_path(nav: pd.Series, events: list[tuple], tax: Tax | None, scale: float, extra=None):
    """events = [(date, pnl_engine_rupees, hold_days)]. Tax at FY end as a fraction of NAV.
    extra = Series of engine-rupee NAV adjustments (cumulative, indexed by date) for L3."""
    nav = nav.copy()
    if extra is not None:
        nav = nav + extra.reindex(nav.index).ffill().fillna(0.0)
    ev = pd.DataFrame(events, columns=["date", "pnl", "days"])
    ev["fy"] = ev["date"].map(fy_of)
    f = 1.0
    fys = sorted(set(nav.index.map(fy_of)))
    last_fy = fy_of(nav.index[-1])
    for fy in fys:
        if tax is None:
            break
        sub = ev[ev.fy == fy]
        real = [(r.pnl * scale * f, r.days > LT_DAYS) for r in sub.itertuples()]
        T = tax.compute(fy, real, commit=True)
        dts = nav.index[nav.index.map(fy_of) == fy]
        v_end = nav.loc[dts[-1]] * scale * f
        f *= (1 - T / v_end)
    liq = nav.iloc[-1] * scale * f
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return (liq / (nav.iloc[0] * scale)) ** (1 / yrs) - 1


def d4_events(L: pd.DataFrame):
    return [(pd.Timestamp(r.exit_date), float(r.net_pnl), (pd.Timestamp(r.exit_date) - pd.Timestamp(r.entry_date)).days)
            for r in L.itertuples()]


def d4_l3_events(net, P, same_day: bool):
    """March harvest of open losers from the daily position log."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_bhanushali_sixstep import _cost_leg
    L = net["ledger"].copy()
    pl = net["position_log"].copy()
    pl["date"] = pd.to_datetime(pl["date"])
    days = sorted(pl["date"].unique())
    nav = net["nav"]
    marches = []
    for y in range(2019, 2025):
        m = [d for d in nav.index if d.year == y and d.month == 3]
        if m:
            marches.append(m[-1])
    events = []
    adj = pd.Series(0.0, index=nav.index)
    detail = []
    for r in L.itertuples():
        ent, ex = pd.Timestamp(r.entry_date), pd.Timestamp(r.exit_date)
        clock = ent
        basis = None
        pnl_left = float(r.net_pnl)
        for m in marches:
            if not (ent < m < ex):
                continue
            row = pl[(pl.date == m) & (pl.tkr == r.tkr)]
            if row.empty:
                continue
            row = row.iloc[0]
            # basis: entry, raised/lowered by prior harvest (tracked through `basis`)
            basis = float(row.entry) if basis is None else basis
            loss = float(row.shares) * (float(row.mark_px) - basis)
            if loss >= 0:
                continue
            s = P.get(r.tkr)
            adv = np.nan
            if s is not None:
                di = pd.DatetimeIndex(s["dates"])
                k = di.searchsorted(m, side="right") - 1
                if k >= 0:
                    adv = float(s["adv20"][k])
            notion = float(row.shares) * float(row.mark_px)
            rt_cost = notion * (2 * _cost_leg(adv, notion))
            missed = 0.0
            rebuy = m
            if not same_day:
                rebuy = m + pd.Timedelta(days=30)
                if rebuy >= ex:
                    after = ex
                    # out for the rest of its life: miss the move to exit (approx with exit px)
                    missed = float(row.shares) * (float(r.exit_px) - float(row.mark_px))
                    rt_cost = notion * _cost_leg(adv, notion)        # no rebuy leg
                else:
                    later = pl[(pl.tkr == r.tkr) & (pl.date <= rebuy) & (pl.date > m)]
                    if not later.empty:
                        missed = float(row.shares) * (float(later.iloc[-1].mark_px) - float(row.mark_px))
                    basis = float(row.mark_px) + missed / float(row.shares)
            if same_day:
                basis = float(row.mark_px)
            events.append((m, loss, (m - clock).days))
            pnl_left -= loss
            delta = -rt_cost - missed
            pnl_left += delta
            adj.loc[adj.index >= rebuy] += delta
            clock = rebuy
            detail.append({"tkr": r.tkr, "march": str(m.date()), "loss": loss, "cost": rt_cost, "missed": missed})
        events.append((ex, pnl_left, (ex - clock).days))
    return events, adj, detail


def d4_all(scale=20.0):
    net, gross_nav, P = d4_runs()
    nav = net["nav"]
    L = net["ledger"]
    ev = d4_events(L)
    s = START_CAP / float(nav.iloc[0])
    m = 1 + CESS
    g = d4_tax_path(gross_nav, [], None, START_CAP / float(gross_nav.iloc[0]))
    c = d4_tax_path(nav, ev, None, s)
    t3 = d4_tax_path(nav, ev, Tax(ST_RATE, 0.0, 1.0), s)
    t4 = d4_tax_path(nav, ev, Tax(ST_RATE, LT_RATE, 1.0), s)
    t5 = d4_tax_path(nav, ev, Tax(ST_RATE, LT_RATE, m), s)
    pos = [(p * s, d > LT_DAYS) for _, p, d in ev if p > 0]
    tot = sum(x for x, _ in pos)
    out = {"window": [str(nav.index[0].date()), str(nav.index[-1].date())], "scale_factor": s,
           "net_sharpe": net["sharpe"], "engine_cagr": net["cagr"],
           "gross_cagr": g, "after_costs_cagr": c, "after_stcg_cagr": t3, "after_ltcg_cagr": t4,
           "after_tax_cagr": t5,
           "step_costs_pp": 100 * (c - g), "step_stcg_pp": 100 * (t3 - c), "step_ltcg_pp": 100 * (t4 - t3),
           "step_cess_pp": 100 * (t5 - t4),
           "pct_gains_short_term": sum(x for x, lt in pos if not lt) / tot,
           "avg_hold_days_count": float(np.mean([d for _, _, d in ev])),
           "ledger_pnl_sum": float(L.net_pnl.sum()), "nav_gain": float(nav.iloc[-1] - nav.iloc[0]),
           "n_trades": len(L)}
    for name, sd in (("L3_gap", False), ("L3_same_day", True)):
        e3, adj, det = d4_l3_events(net, P, sd)
        r = d4_tax_path(nav, e3, Tax(ST_RATE, LT_RATE, m), s, extra=adj)
        out[name] = {"after_tax_cagr": r, "pp_per_yr": 100 * (r - t5), "harvests": det}
    return out


def main():
    res = {}
    tdm = mom50_td()
    tdmid = midcap150_td()
    res["td"] = {"mom50": tdm, "midcap150": tdmid}
    res["anchor_6040_2017_26_ter030"] = anchor_6040()
    print("anchor", res["anchor_6040_2017_26_ter030"], flush=True)
    es = d1_equity_share(tdm, tdmid["median"])
    res["d1_equity_share"] = es
    print("equity share", es["per_seed_estar"], es["median_estar"], es["rounded_5pct"], flush=True)
    e = es["rounded_5pct"]
    res["d1"] = {}
    for lab, (a, b) in {"2006-04..2026-11": ("2006-04-07", "2026-11-27"),
                        "2017-01..2026-06": ("2017-01-06", "2026-06-26")}.items():
        o, r5 = d1_waterfall(a, b, e, tdm, tdmid["median"])
        res["d1"][lab] = o
        print(lab, json.dumps(o, default=str, indent=1), flush=True)
    res["d4"] = d4_all()
    print(json.dumps({k: v for k, v in res["d4"].items() if not k.startswith("L3")}, indent=1, default=str))
    print({k: res["d4"][k]["pp_per_yr"] for k in ("L3_gap", "L3_same_day")})
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
