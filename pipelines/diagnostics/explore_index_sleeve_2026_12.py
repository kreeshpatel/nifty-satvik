"""EXPLORATION / MEASUREMENT: RP-08 fund check, RP-02 index-sleeve grid, RP-03 correlations, sizing run 2 (equal p95).

Method, committed before any result: diagnostics/research/2026-12_index_sleeve_METHOD.md. No rule, no trial, no screen.

    python pipelines/diagnostics/explore_index_sleeve_2026_12.py rp08
    python pipelines/diagnostics/explore_index_sleeve_2026_12.py rp02      # needs rp08 output (tracking differences)
    python pipelines/diagnostics/explore_index_sleeve_2026_12.py rp03
    python pipelines/diagnostics/explore_index_sleeve_2026_12.py sizing2   # needs the sizing_cluster engine runs
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]
TRI_DIR = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "long"
OUT_DIR = ROOT / "diagnostics" / "research" / "2026-12_index_sleeve"
INPUTS = OUT_DIR / "inputs"
RAW = ROOT / ".cache" / "rp02_raw"

INDEX = {  # slug: (label, launch date)
    "midcap150_momentum50": ("Midcap150 Momentum 50", "2022-08-16"),
    "midcap150_quality50": ("Midcap150 Quality 50", "2019-10-24"),
    "low_volatility50": ("Low Volatility 50", "2012-11-19"),
    "alpha_low_volatility30": ("Alpha Low-Volatility 30", "2017-07-10"),
    "quality_low_volatility30": ("Quality Low-Volatility 30", "2017-07-10"),
    "alpha_quality_low_volatility30": ("Alpha Quality Low-Volatility 30", "2017-07-10"),
    "midcap150": ("Midcap 150", "2016-04-01"),
}
B_CHOICES = ["midcap150_quality50", "low_volatility50", "alpha_low_volatility30", "quality_low_volatility30",
             "alpha_quality_low_volatility30"]
FUNDS = {  # AMFI code: (index slug or 'arbitrage')
    150902: "midcap150_momentum50", 150738: "midcap150_momentum50", 152916: "midcap150_momentum50",
    150428: "midcap150_quality50", 150313: "midcap150_quality50",
    150487: "alpha_low_volatility30", 153086: "alpha_low_volatility30", 152616: "alpha_low_volatility30",
    149158: "alpha_low_volatility30",
    119771: "arbitrage", 120364: "arbitrage",
}
ARB_CODE, LIQUID_CODE = 119771, 100868
LIQUID_MINUS = 0.003                         # config/tax_india_fy2627.yaml instruments.arbitrage.liquid_minus
START_CAP = 2_000_000.0
STCG, LTCG, LTCG_EXEMPT = 0.20, 0.125, 125_000.0
N_BOOT, BLOCK, H = 10_000, 12, 36
SEED = 20261202
WINDOW = ("2006-04-30", "2026-11-30")
REPLAYS = {"2008-01..2009-03": ("2008-01", "2009-03"), "2020-01..2020-06": ("2020-01", "2020-06"),
           "2024-09..2026-06": ("2024-09", "2026-06")}
EQUITY = [round(x / 100, 2) for x in range(30, 101, 5)]
SPLITS = [1.0, 0.75, 0.5, 0.25, 0.0]           # share of the equity in A (Momentum 50)
CAPS = [25.0, 35.0, 50.0]


# ================================================================================================ data
def tri(slug: str) -> pd.Series:
    d = pd.read_csv(TRI_DIR / f"{slug}.csv", parse_dates=["date"]).set_index("date")["tri"].astype(float)
    return d[~d.index.duplicated(keep="last")].sort_index()


def nav(code: int) -> pd.Series:
    j = json.loads((RAW / "amfi" / f"{code}.json").read_text())
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in j["data"]}).sort_index()
    return s[s > 0]


def scheme_name(code: int) -> str:
    return json.loads((RAW / "amfi" / f"{code}.json").read_text())["meta"]["scheme_name"]


def month_end(s: pd.Series) -> pd.Series:
    return s.resample("ME").last().dropna()


def ter_table() -> pd.DataFrame:
    t = pd.read_excel(RAW / "ter_2026-11.bin")
    t["TER Date"] = pd.to_datetime(t["TER Date"])
    return t.sort_values("TER Date").groupby("Scheme Name").tail(1)


def _norm(x: str) -> str:
    import re
    x = x.lower().split(" - direct")[0].split("-direct")[0]
    return re.sub(r"[^a-z0-9]", "", x.replace("midcap 150", "midcap150").replace("low - volatility", "low volatility"))


# ================================================================================================ RP-08
def rp08() -> dict:
    ter = ter_table()
    ter["k"] = ter["Scheme Name"].map(_norm)
    rows = []
    for code, slug in FUNDS.items():
        n = nav(code)
        name = scheme_name(code)
        k = _norm(name)
        m = ter[ter["k"] == k]
        if m.empty:                                       # FOF / ETF-FOF naming differs: prefix match
            m = ter[ter["k"].str.startswith(k[:30])]
        row = {"code": code, "name": name, "index": slug, "inception": str(n.index[0].date()), "aum": None,
               "ter_direct_ber": float(m["Direct Plan - Base Expense Ratio (BER) (%)"].iloc[0]) if len(m) else None,
               "ter_direct_total": float(m["Direct Plan - Total TER (%)"].iloc[0]) if len(m) else None,
               "ter_scheme_matched": m["Scheme Name"].iloc[0] if len(m) else None,
               "nav_last": str(n.index[-1].date())}
        yrs = (n.index[-1] - n.index[0]).days / 365.25
        row["cagr"] = float((n.iloc[-1] / n.iloc[0]) ** (1 / yrs) - 1) if yrs > 0 else None
        if slug != "arbitrage":
            t = tri(slug)
            j = pd.concat([n, t], axis=1, join="inner").dropna()
            j.columns = ["nav", "tri"]
            yrs = (j.index[-1] - j.index[0]).days / 365.25
            row["td_annualised"] = float((j.nav.iloc[-1] / j.nav.iloc[0]) ** (1 / yrs) - (j.tri.iloc[-1] / j.tri.iloc[0]) ** (1 / yrs))
            d = j.pct_change().dropna()
            row["te_annualised"] = float((d.nav - d.tri).std() * np.sqrt(252))
            cy = {}
            for y in range(j.index[0].year + 1, j.index[-1].year + 1):
                a = j[j.index.year == y - 1]
                b = j[j.index.year == y]
                if len(a) and len(b) and (y < j.index[-1].year):
                    cy[y] = float(b.nav.iloc[-1] / a.nav.iloc[-1] - b.tri.iloc[-1] / a.tri.iloc[-1])
            row["td_by_year"] = cy
            row["common_days"] = int(len(j))
        rows.append(row)
    df = pd.DataFrame(rows)
    eq = df[df["index"] != "arbitrage"]
    td = {s: float(g["td_annualised"].median()) for s, g in eq.groupby("index")}
    fallback = float(eq["td_annualised"].median())
    feed = {s: td.get(s, fallback) for s in INDEX}
    out = {"funds": rows, "td_feed": feed, "td_fallback_all_funds_median": fallback,
           "no_fund_indices": [s for s in INDEX if s not in td]}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "rp08_funds.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    df.drop(columns=["td_by_year"], errors="ignore").to_csv(OUT_DIR / "rp08_funds.csv", index=False)
    print(df[["code", "index", "inception", "ter_direct_total", "cagr", "td_annualised", "te_annualised"]].to_string())
    print("TD feed", feed)
    return out


# ================================================================================================ RP-02 simulator
def cash_monthly() -> pd.Series:
    arb = month_end(nav(ARB_CODE)).pct_change()
    liq = month_end(nav(LIQUID_CODE)).pct_change() - LIQUID_MINUS / 12
    first_arb = arb.dropna().index[0]
    s = pd.concat([liq[liq.index < first_arb], arb[arb.index >= first_arb]]).dropna()
    s.attrs["first_arb_month"] = str(first_arb.date())
    return s


def monthly_returns(td_feed: dict) -> pd.DataFrame:
    cols = {}
    for slug in INDEX:
        cols[slug] = month_end(tri(slug)).pct_change() + td_feed.get(slug, 0.0) / 12
    cols["cash"] = cash_monthly()
    df = pd.DataFrame(cols)
    df = df[(df.index > pd.Timestamp(WINDOW[0])) & (df.index <= pd.Timestamp(WINDOW[1]))]
    return df.dropna()


class Book:
    """Lot-level, FIFO, annual March rebalance, Indian equity tax with set-off and 8-year carry-forward."""

    def __init__(self, w: dict, cap: float = START_CAP):
        self.w = w
        self.lots = {k: [] for k in w}               # [units, cost/unit, buy month index]
        self.px = {k: 1.0 for k in w}
        self.cf_st, self.cf_lt = [], []              # carried losses: [amount, fy]
        self.real = {"st": 0.0, "lt": 0.0}
        self.taxes = 0.0
        self.t = 0
        for k, x in w.items():
            if x > 0:
                self.lots[k].append([cap * x / 1.0, 1.0, 0])

    def value(self) -> float:
        return sum(sum(l[0] for l in L) * self.px[k] for k, L in self.lots.items())

    def _sell(self, k, amount):
        """Sell `amount` rupees of k FIFO; book gains by holding period (> 12 months = long-term)."""
        units = amount / self.px[k]
        L = self.lots[k]
        while units > 1e-12 and L:
            u = min(units, L[0][0])
            g = u * (self.px[k] - L[0][1])
            self.real["lt" if self.t - L[0][2] > 12 else "st"] += g
            L[0][0] -= u
            units -= u
            if L[0][0] <= 1e-12:
                L.pop(0)

    def _buy(self, k, amount):
        if amount > 0:
            self.lots[k].append([amount / self.px[k], self.px[k], self.t])

    def fy_tax(self, fy: int) -> float:
        st, lt = self.real["st"], self.real["lt"]
        self.cf_st = [c for c in self.cf_st if fy - c[1] <= 8]
        self.cf_lt = [c for c in self.cf_lt if fy - c[1] <= 8]
        # current-year set-off
        if st < 0:
            use = min(-st, max(lt, 0)); lt -= use; st += use
        if lt < 0:
            self.cf_lt.append([-lt, fy]); lt = 0.0
        if st < 0:
            self.cf_st.append([-st, fy]); st = 0.0
        # carried losses: ST carry against ST then LT; LT carry against LT
        for c in self.cf_st:
            u = min(c[0], st); st -= u; c[0] -= u
            u = min(c[0], lt); lt -= u; c[0] -= u
        for c in self.cf_lt:
            u = min(c[0], lt); lt -= u; c[0] -= u
        self.cf_st = [c for c in self.cf_st if c[0] > 1e-9]
        self.cf_lt = [c for c in self.cf_lt if c[0] > 1e-9]
        tax = STCG * st + LTCG * max(0.0, lt - LTCG_EXEMPT)
        self.real = {"st": 0.0, "lt": 0.0}
        return tax

    def rebalance(self, fy: int, final: bool = False) -> None:
        V = self.value()
        if final:
            for k in self.lots:
                self._sell(k, sum(l[0] for l in self.lots[k]) * self.px[k])
            tax = self.fy_tax(fy)
            self.taxes += tax
            self.liq = V - tax
            return
        snap = (json.dumps(self.lots), dict(self.real), json.dumps(self.cf_st), json.dumps(self.cf_lt))
        T = 0.0
        for _ in range(6):                           # fixed point: targets on V - T, T on the gains those trades realise
            self.lots, self.real = json.loads(snap[0]), dict(snap[1])
            self.cf_st, self.cf_lt = json.loads(snap[2]), json.loads(snap[3])
            tgt = {k: (V - T) * x for k, x in self.w.items()}
            cur = {k: sum(l[0] for l in L) * self.px[k] for k, L in self.lots.items()}
            for k in self.lots:
                if cur[k] > tgt[k]:
                    self._sell(k, cur[k] - tgt[k])
            for k in self.lots:
                if cur[k] < tgt[k]:
                    self._buy(k, tgt[k] - cur[k])
            T_new = self.fy_tax(fy)
            if abs(T_new - T) < 1.0:
                T = T_new
                break
            T = T_new
        self.taxes += T


def simulate(w: dict, R: pd.DataFrame) -> dict:
    """Monthly run. Returns MTM after-tax NAV (taxes paid at each March), liquidation value and CAGR."""
    b = Book(w)
    navs = [b.value()]
    idx = [R.index[0] - pd.offsets.MonthEnd(1)]
    for i, (d, r) in enumerate(R.iterrows(), start=1):
        b.t = i
        for k in b.px:
            b.px[k] *= 1.0 + float(r[k])
        if d.month == 3:
            b.rebalance(fy=d.year)
        navs.append(b.value())
        idx.append(d)
    d_last = R.index[-1]
    b.rebalance(fy=d_last.year + (1 if d_last.month > 3 else 0), final=True)
    nav_s = pd.Series(navs, index=pd.DatetimeIndex(idx))
    yrs = (nav_s.index[-1] - nav_s.index[0]).days / 365.25
    return {"nav": nav_s, "liq": b.liq, "taxes": b.taxes,
            "at_cagr": (b.liq / START_CAP) ** (1 / yrs) - 1,
            "mtm_cagr": (nav_s.iloc[-1] / START_CAP) ** (1 / yrs) - 1}


def boot_indices(T: int, seed: int = SEED) -> np.ndarray:
    """Stationary bootstrap (Politis-Romano), mean block BLOCK, N_BOOT paths of H months, as index arrays."""
    rng = np.random.default_rng(seed)
    idx = np.empty((N_BOOT, H), dtype=int)
    idx[:, 0] = rng.integers(0, T, N_BOOT)
    new = rng.random((N_BOOT, H)) < 1.0 / BLOCK
    jumps = rng.integers(0, T, (N_BOOT, H))
    for h in range(1, H):
        idx[:, h] = np.where(new[:, h], jumps[:, h], (idx[:, h - 1] + 1) % T)
    return idx


def p95_worst_dd(r: np.ndarray, idx: np.ndarray) -> float:
    paths = np.cumprod(1.0 + r[idx], axis=1)
    paths = np.concatenate([np.ones((paths.shape[0], 1)), paths], axis=1)
    dd = (paths / np.maximum.accumulate(paths, axis=1) - 1.0).min(axis=1)
    return float(-np.percentile(dd, 5) * 100)        # p95 of drawdown depth, positive %


def replay_dd(nav: pd.Series, a: str, b: str) -> float:
    s = nav[(nav.index >= pd.Timestamp(a) - pd.offsets.MonthEnd(1)) & (nav.index <= pd.Timestamp(b) + pd.offsets.MonthEnd(0))]
    return float((s / s.cummax() - 1).min() * 100)


def weights(e: float, split: float, B: str) -> dict:
    return {"midcap150_momentum50": e * split, B: e * (1 - split), "cash": 1 - e}


def rp02() -> dict:
    feed = json.loads((OUT_DIR / "rp08_funds.json").read_text())["td_feed"]
    R = monthly_returns(feed)
    idx = boot_indices(len(R))
    cells, seen = [], {}
    for B in B_CHOICES:
        for e in EQUITY:
            for sp in SPLITS:
                key = ("A", e) if sp == 1.0 else (B, e, sp)
                if key in seen:
                    res = seen[key]
                else:
                    w = weights(e, sp, B)
                    w = {k: v for k, v in w.items() if v > 0 or k == "cash"}
                    sim = simulate(w, R[list(w)])
                    r = sim["nav"].pct_change().dropna().to_numpy()
                    res = {"at_cagr": sim["at_cagr"] * 100, "mtm_cagr": sim["mtm_cagr"] * 100,
                           "p95_dd36": p95_worst_dd(r, idx), "taxes": sim["taxes"],
                           "replays": {k: replay_dd(sim["nav"], a, b) for k, (a, b) in REPLAYS.items()},
                           "maxdd_hist": float((sim["nav"] / sim["nav"].cummax() - 1).min() * 100)}
                    seen[key] = res
                cells.append({"B": B, "equity": e, "a_share": sp, **res})
    n_distinct = len(seen)
    df = pd.DataFrame(cells)
    best = {}
    for c in CAPS:
        best[str(c)] = {}
        for B in B_CHOICES + ["overall"]:
            d = df if B == "overall" else df[df.B == B]
            ok = d[d.p95_dd36 <= c]
            if len(ok):
                r = ok.sort_values("at_cagr", ascending=False).iloc[0]
                best[str(c)][B] = {k: (r[k] if not isinstance(r[k], (np.floating, np.integer)) else float(r[k]))
                                   for k in ("B", "equity", "a_share", "at_cagr", "p95_dd36", "replays", "maxdd_hist")}
    rpp = {}
    for B in B_CHOICES + ["overall"]:
        rows = []
        for c1, c2 in zip(CAPS[:-1], CAPS[1:]):
            a, b = best[str(c1)].get(B), best[str(c2)].get(B)
            if a and b and b["p95_dd36"] > a["p95_dd36"]:
                rows.append({"from": c1, "to": c2, "d_cagr_pp": b["at_cagr"] - a["at_cagr"],
                             "d_p95_pp": b["p95_dd36"] - a["p95_dd36"],
                             "cagr_per_dd_point": (b["at_cagr"] - a["at_cagr"]) / (b["p95_dd36"] - a["p95_dd36"])})
        rpp[B] = rows
    # anchor: 60/40 Momentum 50 / arbitrage, 2017-01..2026-06, same model (TD as fed, and with TD = -0.30% TER only)
    anchor = {}
    for tag, fd in (("td_measured", feed), ("ter_0.30_only", {**feed, "midcap150_momentum50": -0.003})):
        Ra = monthly_returns(fd)
        Ra = Ra[(Ra.index >= pd.Timestamp("2017-01-31")) & (Ra.index <= pd.Timestamp("2026-06-30"))]
        sim = simulate({"midcap150_momentum50": 0.6, "cash": 0.4}, Ra[["midcap150_momentum50", "cash"]])
        r = sim["nav"].pct_change().dropna().to_numpy()
        anchor[tag] = {"at_cagr": sim["at_cagr"] * 100, "p95_dd36": p95_worst_dd(r, boot_indices(len(r))),
                       "maxdd_hist": float((sim["nav"] / sim["nav"].cummax() - 1).min() * 100)}
    # artifact 1: each index, pre-launch vs post-launch CAGR (pre-tax TRI)
    pre_post = {}
    for slug, (lab, launch) in INDEX.items():
        t = month_end(tri(slug))
        t = t[(t.index >= pd.Timestamp(WINDOW[0])) & (t.index <= pd.Timestamp(WINDOW[1]))]
        L = pd.Timestamp(launch)
        a, b = t[t.index < L], t[t.index >= L]
        f = lambda s: float((s.iloc[-1] / s.iloc[0]) ** (365.25 / (s.index[-1] - s.index[0]).days) - 1) * 100 if len(s) > 12 else None
        pre_post[slug] = {"launch": launch, "pre_launch_cagr": f(a), "post_launch_cagr": f(b),
                          "pre_launch_months": int(len(a)), "post_launch_months": int(len(b))}
    out = {"window": [str(R.index[0].date()), str(R.index[-1].date())], "months": int(len(R)),
           "cash_first_arb_month": cash_monthly().attrs.get("first_arb_month"),
           "n_distinct_cells": n_distinct, "n_table_entries": int(len(df)), "td_feed": feed,
           "best_by_cap": best, "return_per_dd_point": rpp, "anchor_60_40_2017_2026": anchor,
           "pre_post_launch": pre_post}
    df.to_csv(OUT_DIR / "rp02_grid.csv", index=False)
    (OUT_DIR / "rp02.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("window", "months", "n_distinct_cells", "anchor_60_40_2017_2026")}, indent=1))
    return out


# ================================================================================================ RP-03
def rp03() -> dict:
    m = pd.DataFrame({s: month_end(tri(s)).pct_change() for s in INDEX}).dropna()
    m = m[m.index <= pd.Timestamp(WINDOW[1])]
    d = pd.DataFrame({s: tri(s).pct_change() for s in INDEX}).dropna()
    pairs = {}
    names = list(INDEX)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            roll = m[a].rolling(36).corr(m[b]).dropna()
            pairs[f"{a}|{b}"] = {"full": float(m[a].corr(m[b])), "roll36_median": float(roll.median()),
                                 "roll36_min": float(roll.min()), "roll36_max": float(roll.max()),
                                 "roll36_min_date": str(roll.idxmin().date())}
    wins = {"2008-01..2009-03": ("2008-01-01", "2009-03-31"), "2018": ("2018-01-01", "2018-12-31"),
            "2020-01..2020-06": ("2020-01-01", "2020-06-30"), "2024-09..2026-06": ("2024-09-01", "2026-06-30")}
    crash = {}
    for w, (a, b) in wins.items():
        x = d[(d.index >= pd.Timestamp(a)) & (d.index <= pd.Timestamp(b))]
        crash[w] = {s: float(x["midcap150_momentum50"].corr(x[s])) for s in names if s != "midcap150_momentum50"}
        crash[w]["_days"] = int(len(x))
    calm = d[~np.any([(d.index >= pd.Timestamp(a)) & (d.index <= pd.Timestamp(b)) for a, b in wins.values()], axis=0)]
    crash["outside_windows"] = {s: float(calm["midcap150_momentum50"].corr(calm[s])) for s in names if s != "midcap150_momentum50"}
    out = {"pairs": pairs, "crash_daily_corr_vs_momentum50": crash}
    (OUT_DIR / "rp03.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    roll = pd.DataFrame({s: m["midcap150_momentum50"].rolling(36).corr(m[s]) for s in names if s != "midcap150_momentum50"}).dropna()
    roll.to_csv(OUT_DIR / "rp03_roll36_vs_momentum50.csv")
    print(json.dumps(crash, indent=1))
    return out


# ================================================================================================ sizing run 2
def sizing2() -> dict:
    import diag_sizing_cluster_2026_12 as D
    from nq.runner.research import after_tax_curve
    import explore_blend_drawdown_sizing as BD
    cache = D.CACHE
    arb = nav(ARB_CODE).pct_change().dropna()

    def series(name, k):
        r = pd.read_pickle(cache / f"{name}__p{k}.pkl")
        base = pd.read_pickle(cache / f"{name}__base.pkl")
        pl = base["plog"].copy()
        pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
        inv = pl.groupby("date")["notional"].sum() / pl.groupby("date")["equity"].last()
        nav_s = r["nav"]
        cash = (1 - inv.reindex(nav_s.index).ffill().fillna(0)).clip(0, 1).shift(1).fillna(1.0)
        a = arb.reindex(nav_s.index).fillna(0.0)
        trades = [{"exit_date": str(pd.Timestamp(x).date()), "pnl": float(p)} for x, p in zip(r["ledger"]["exit_date"], r["ledger"]["net_pnl"]) if pd.notna(x)]
        at = after_tax_curve({"equity_curve": [{"date": str(d.date()), "equity": float(v)} for d, v in nav_s.items()], "trades": trades})
        at = pd.Series({pd.Timestamp(e["date"]): e["equity"] for e in at})
        pre = nav_s.pct_change().fillna(0) + cash * a
        post = at.pct_change().fillna(0) + cash * a * (1 - LTCG)
        win = lambda s: s[(s.index >= pd.Timestamp(D.WIN[0])) & (s.index <= pd.Timestamp(D.WIN[1]))]
        return win(pre), win(post), win(a), float(win(cash).mean())

    def metrics(pre, post, a, k_scale):
        p = k_scale * pre + (1 - k_scale) * a
        q = k_scale * post + (1 - k_scale) * a * (1 - LTCG)
        wk = (1 + p).cumprod().resample("W-FRI").last().pct_change().dropna().to_numpy()
        yrs = (q.index[-1] - q.index[0]).days / 365.25
        return {"sharpe": float(p.mean() / p.std() * np.sqrt(252)),
                "at_cagr": float((1 + q).prod() ** (1 / yrs) - 1), "wk": wk}

    names = ["cap_a", "cap_bf100", "cap_bf125", "cap_bf150"]
    S = {n: [series(n, k) for k in range(D.N_PATHS)] for n in names}

    def med_p95(n, kk):
        return float(np.median([np.percentile(BD.boot_dd(metrics(pre, post, a, kk)["wk"], 156, 8, seed=20261202 + i), 95)
                                for i, (pre, post, a, _c) in enumerate(S[n])]))
    base_p95 = {n: med_p95(n, 1.0) for n in names}
    out = {"p95_unscaled": base_p95, "pairs": {}}
    for n in names[1:]:
        hi, lo = (n, "cap_a") if base_p95[n] > base_p95["cap_a"] else ("cap_a", n)
        target = base_p95[lo]
        a_, b_ = 0.2, 1.0
        for _ in range(25):
            mid = (a_ + b_) / 2
            a_, b_ = (mid, b_) if med_p95(hi, mid) < target else (a_, mid)
        k_hi = (a_ + b_) / 2
        rows = {}
        for nm, kk in ((hi, k_hi), (lo, 1.0)):
            ms = [metrics(pre, post, a, kk) for pre, post, a, _c in S[nm]]
            rows[nm] = {"k": kk, "sharpe": [m["sharpe"] for m in ms], "at_cagr": [m["at_cagr"] for m in ms]}
        d_sh = [x - y for x, y in zip(rows[n]["sharpe"], rows["cap_a"]["sharpe"])]
        d_cg = [x - y for x, y in zip(rows[n]["at_cagr"], rows["cap_a"]["at_cagr"])]
        band = lambda v: {"median": float(np.median(v)), "p5": float(np.percentile(v, 5)), "p95": float(np.percentile(v, 95))}
        out["pairs"][n] = {"scaled_book": hi, "k": k_hi, "target_p95": target, "p95_check": med_p95(hi, k_hi),
                           "b": {"sharpe": band(rows[n]["sharpe"]), "at_cagr": band(rows[n]["at_cagr"]), "k": rows[n]["k"]},
                           "a": {"sharpe": band(rows["cap_a"]["sharpe"]), "at_cagr": band(rows["cap_a"]["at_cagr"]), "k": rows["cap_a"]["k"]},
                           "d_sharpe": band(d_sh), "d_at_cagr": band(d_cg),
                           "paths_b_better_cagr": int(sum(v > 0 for v in d_cg))}
    # base-path trade facts: who binds, seats, idle cash
    out["base"] = {}
    for n in names:
        res = pd.read_pickle(cache / f"{n}__base.pkl")
        tm = D.trade_metrics(res, "cap")
        led, P = res["ledger"], None
        out["base"][n] = {k: tm[k] for k in ("positions_mean", "idle_cash_mean", "skipped_cash", "notional_cap_binding_share",
                                             "risk_at_entry_mean", "stop_loss_inr", "n_trades")}
        out["base"][n]["budget_binding_share"] = (1 - tm["notional_cap_binding_share"]) if n != "cap_a" else 0.0
    (OUT_DIR / "sizing2.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "base"}, indent=1, default=str)[:3000])
    return out


# ================================================================================================ RP-01
def _date(x: str, end: bool) -> pd.Timestamp:
    x = str(x).strip()
    if len(x) == 4:                                   # year only: Jan 1 / Dec 31; 2026 ends at the harness cut 2026-06-30
        return pd.Timestamp(f"{x}-06-30") if (end and x == "2026") else pd.Timestamp(f"{x}-{'12-31' if end else '01-01'}")
    return pd.Timestamp(x)


def rp01() -> dict:
    from nq.validation.dsr import deflated_sharpe_ratio, lifetime_n_trials
    ex = pd.read_csv(OUT_DIR / "rp01_extraction.csv", dtype=str)
    sc = ex[ex["scorable"].str.strip().str.lower() == "yes"].copy()
    sc["sr"] = sc["sharpe_candidate"].astype(float)
    sc["sr_base"] = pd.to_numeric(sc["sharpe_baseline"], errors="coerce")
    sc["yrs"] = [(_date(b, True) - _date(a, False)).days / 365.25 for a, b in zip(sc.window_start, sc.window_end)]
    sc["n_obs"] = (sc["yrs"] * 252).round().astype(int)
    sc["sr_pp"] = sc["sr"] / np.sqrt(252)
    var = float(sc["sr_pp"].var(ddof=1))
    sc["sr_h"] = np.where(sc["sr_base"].notna(), sc["sr_base"] + 0.5 * (sc["sr"] - sc["sr_base"]), 0.5 * sc["sr"])
    N = {"ledger_lifetime": lifetime_n_trials(), "ledger_family": 80, "file_count_preregs": 111}
    for tag, n in N.items():
        sc[f"dsr_{tag}"] = [deflated_sharpe_ratio(r / np.sqrt(252), int(k), n_trials=n, sharpe_variance=var,
                                                  skewness=float(sk) if str(sk) not in ("", "nan") else 0.0)
                            for r, k, sk in zip(sc.sr, sc.n_obs, sc["skew"].fillna(""))]
        sc[f"dsr_h_{tag}"] = [deflated_sharpe_ratio(r / np.sqrt(252), int(k), n_trials=n, sharpe_variance=var)
                              for r, k in zip(sc.sr_h, sc.n_obs)]
    sc["t_stat"] = sc["sr"] * np.sqrt(sc["yrs"])
    sc["t_gt3"] = sc["t_stat"] > 3
    out = {"n_candidates": int(len(ex)), "n_scorable": int(len(sc)), "n_not_scorable": int(len(ex) - len(sc)),
           "trial_counts": N, "sharpe_variance_per_period": var, "pass_mark": "DSR > 0.95",
           "pass": {tag: {"raw": int((sc[f"dsr_{tag}"] > 0.95).sum()), "haircut": int((sc[f"dsr_h_{tag}"] > 0.95).sum())}
                    for tag in N},
           "t_gt3": int(sc["t_gt3"].sum()),
           "passers_lifetime": sc.loc[sc["dsr_ledger_lifetime"] > 0.95, ["id", "candidate", "sr", "yrs", "dsr_ledger_lifetime",
                                                                         "dsr_h_ledger_lifetime", "verdict_as_reported"]].to_dict("records")}
    sc.to_csv(OUT_DIR / "rp01_scored.csv", index=False)
    (OUT_DIR / "rp01.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    cmd = sys.argv[1]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    {"rp08": rp08, "rp02": rp02, "rp03": rp03, "sizing2": sizing2, "rp01": rp01}[cmd]()
