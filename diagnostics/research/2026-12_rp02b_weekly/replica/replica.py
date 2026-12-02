"""Blind replica of RP-02b (weekly-scale index-sleeve grid).

Written from 2026-12_rp02b_weekly_METHOD.md and 2026-12_index_sleeve_METHOD.md section 3 ONLY.
Imports nothing from the repo. Not the engine. Do not commit.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

R = Path("C:/nifty-satvik")
TRI_DIR = R / "diagnostics/research/benchmarks/tri/long"
AMFI = R / ".cache/rp02_raw/amfi"
OUT = Path(__file__).resolve().parent

START_CAP = 2_000_000.0
LTCG_RATE, STCG_RATE, LTCG_EXEMPT = 0.125, 0.20, 125_000.0
CARRY_YEARS = 8
N_PATHS, PATH_LEN = 10_000, 156
SEEDS = [20261202 + s for s in range(5)]

A = "midcap150_momentum50"
BS = ["midcap150_quality50", "low_volatility50", "alpha_low_volatility30",
      "quality_low_volatility30", "alpha_quality_low_volatility30"]
ALT = {"midcap150": ["147622", "148726", "148807", "149389"],
       "nifty500": ["147625", "152731"],
       "nifty50": ["120716", "119063"]}
SHARES = [round(0.30 + 0.05 * i, 2) for i in range(15)]
SPLITS_AB = [(0.75, 0.25), (0.50, 0.50), (0.25, 0.75), (0.0, 1.0)]


# ---------------------------------------------------------------- data
def load_tri(slug):
    df = pd.read_csv(TRI_DIR / f"{slug}.csv", parse_dates=["date"])
    return df.set_index("date")["tri"].astype(float).sort_index()


def load_nav(code):
    d = json.load(open(AMFI / f"{code}.json"))["data"]
    s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in d}).sort_index()
    return s[s > 0]


def annualised_td(code, slug):
    """Fund CAGR minus TRI CAGR over common dates, first fund NAV to last common date."""
    f, t = load_nav(code), load_tri(slug)
    idx = f.index.intersection(t.index)
    f, t = f[idx], t[idx]
    yrs = (idx[-1] - idx[0]).days / 365.25
    return (f.iloc[-1] / f.iloc[0]) ** (1 / yrs) - (t.iloc[-1] / t.iloc[0]) ** (1 / yrs)


def weekly(series, fridays):
    """Last daily value on or before each Friday."""
    return series.reindex(series.index.union(fridays)).ffill().reindex(fridays)


def cash_price(fridays):
    liq = weekly(load_nav("100868"), fridays)
    kot_daily = load_nav("119771")
    kot = weekly(kot_daily, fridays)
    kot[fridays < kot_daily.index[0]] = np.nan
    p = [1.0]
    n_proxy = 0
    for i in range(1, len(fridays)):
        if not np.isnan(kot.iloc[i - 1]) and not np.isnan(kot.iloc[i]):
            r = kot.iloc[i] / kot.iloc[i - 1] - 1
        else:
            r = liq.iloc[i] / liq.iloc[i - 1] - 1 - 0.003 / 52
            n_proxy += 1
        p.append(p[-1] * (1 + r))
    return np.array(p), n_proxy


def equity_price(slug, fridays, drag):
    """drag: annual return haircut, positive number; applied as -drag/52 per week."""
    w = weekly(load_tri(slug), fridays).values
    assert not np.isnan(w).any(), slug
    r = w[1:] / w[:-1] - 1 - drag / 52
    return np.concatenate([[1.0], np.cumprod(1 + r)])


# ---------------------------------------------------------------- tax
def fy_of(ts):
    return ts.year if ts.month >= 4 else ts.year - 1


class Tax:
    def __init__(self):
        self.cf = []  # list of [fy, kind('S'|'L'), amount>0]

    def compute(self, fy, st, lt, commit):
        """st, lt: net realised short / long gains in FY (signed). Returns tax."""
        cf = [list(x) for x in self.cf if fy - x[0] <= CARRY_YEARS]
        new_losses = []
        # current-year set-off
        if st < 0:
            if lt > 0:
                use = min(-st, lt); lt -= use; st += use
            if st < 0:
                new_losses.append([fy, "S", -st]); st = 0.0
        if lt < 0:
            new_losses.append([fy, "L", -lt]); lt = 0.0
        # brought-forward, oldest first
        cf.sort(key=lambda x: x[0])
        for x in cf:
            if x[1] == "S":
                use = min(x[2], st); st -= use; x[2] -= use
                use = min(x[2], lt); lt -= use; x[2] -= use
            else:
                use = min(x[2], lt); lt -= use; x[2] -= use
        tax = STCG_RATE * st + LTCG_RATE * max(0.0, lt - LTCG_EXEMPT)
        if commit:
            self.cf = [x for x in cf if x[2] > 1e-9] + new_losses
        return tax


def sell_fifo(lots, value, price, date):
    """Return (new_lots, st_gain, lt_gain) after selling `value` rupees FIFO."""
    units_to_sell = value / price
    st = lt = 0.0
    new = []
    for (bd, u, c) in lots:
        if units_to_sell <= 1e-12:
            new.append((bd, u, c)); continue
        take = min(u, units_to_sell)
        g = take * (price - c)
        if (date - bd).days > 365:
            lt += g
        else:
            st += g
        units_to_sell -= take
        if u - take > 1e-12:
            new.append((bd, u - take, c))
    return new, st, lt


# ---------------------------------------------------------------- simulator
def simulate(prices, weights, fridays):
    """prices: dict leg->array; weights: dict leg->target. Returns weekly MTM NAV (last = liquidation)."""
    legs = [k for k, w in weights.items() if w > 0]
    lots = {k: [(fridays[0], weights[k] * START_CAP / prices[k][0], prices[k][0])] for k in legs}
    tax = Tax()
    nav = np.empty(len(fridays))
    is_reb = np.zeros(len(fridays), bool)
    for i, d in enumerate(fridays):
        if d.month == 3 and (i + 1 == len(fridays) or fridays[i + 1].month != 3):
            is_reb[i] = True
    last = len(fridays) - 1
    for i, d in enumerate(fridays):
        px = {k: prices[k][i] for k in legs}
        val = {k: sum(u for _, u, _ in lots[k]) * px[k] for k in legs}
        V = sum(val.values())
        if i == last:
            st = lt = 0.0
            for k in legs:
                _, s, l = sell_fifo(lots[k], val[k], px[k], d)
                st += s; lt += l
            t = tax.compute(fy_of(d), st, lt, commit=True)
            nav[i] = V - t
            break
        if i > 0 and is_reb[i]:
            tg = 0.0
            for _ in range(200):
                st = lt = 0.0
                for k in legs:
                    delta = weights[k] * (V - tg) - val[k]
                    if delta < 0:
                        _, s, l = sell_fifo(lots[k], -delta, px[k], d)
                        st += s; lt += l
                tn = tax.compute(fy_of(d), st, lt, commit=False)
                if abs(tn - tg) < 1e-6:
                    break
                tg = tn
            tax.compute(fy_of(d), st, lt, commit=True)
            for k in legs:
                delta = weights[k] * (V - tg) - val[k]
                if delta < 0:
                    lots[k], _, _ = sell_fifo(lots[k], -delta, px[k], d)
                elif delta > 0:
                    lots[k].append((d, delta / px[k], px[k]))
            V = V - tg
        nav[i] = V
    return nav


def cagr(nav, fridays):
    yrs = (fridays[-1] - fridays[0]).days / 365.25
    return (nav[-1] / START_CAP) ** (1 / yrs) - 1


# ---------------------------------------------------------------- risk
def boot_idx(n, seed, block):
    rng = np.random.default_rng(seed)
    idx = np.empty((N_PATHS, PATH_LEN), np.int64)
    idx[:, 0] = rng.integers(0, n, N_PATHS)
    jump = rng.random((N_PATHS, PATH_LEN)) < 1.0 / block
    fresh = rng.integers(0, n, (N_PATHS, PATH_LEN))
    for t in range(1, PATH_LEN):
        idx[:, t] = np.where(jump[:, t], fresh[:, t], (idx[:, t - 1] + 1) % n)
    return idx


def p95_dd(rets, idx):
    paths = np.cumprod(1 + rets[idx], axis=1)
    paths = np.concatenate([np.ones((paths.shape[0], 1)), paths], axis=1)
    mdd = (1 - paths / np.maximum.accumulate(paths, axis=1)).max(axis=1)
    return 100 * float(np.percentile(mdd, 95))


def replay_dd(nav, fridays, a, b):
    m = (fridays >= pd.Timestamp(a)) & (fridays <= pd.Timestamp(b))
    first = np.argmax(m)
    seg = nav[first - 1: np.where(m)[0][-1] + 1]
    return 100 * float((1 - seg / np.maximum.accumulate(seg)).max())


# ---------------------------------------------------------------- run
def main():
    td_feed = json.load(open(R / "diagnostics/research/2026-12_index_sleeve/rp08_funds.json"))["td_feed"]
    alt_td = {}
    for slug, codes in ALT.items():
        tds = {c: annualised_td(c, slug) for c in codes}
        alt_td[slug] = {"funds": tds, "median": float(np.median(list(tds.values())))}
    tdv = {k: td_feed[k] for k in [A] + BS}
    for slug in ALT:
        tdv[slug] = alt_td[slug]["median"]
    res = {"td": {"feed_used": tdv, "alt_leg_funds": alt_td}}

    # ---- full window
    fr = pd.date_range("2006-04-07", "2026-11-27", freq="W-FRI")
    cash, n_proxy = cash_price(fr)
    eq = {k: equity_price(k, fr, -tdv[k]) for k in tdv}
    res["window"] = {"start": str(fr[0].date()), "end": str(fr[-1].date()), "weeks": len(fr),
                     "proxy_cash_weeks": n_proxy}
    cells = []
    for e in SHARES:
        cells.append({"grid": True, "B": None, "split": "100:0", "e": e, "w": {A: e, "cash": 1 - e}})
        for b in BS:
            for sa, sb in SPLITS_AB:
                w = {"cash": 1 - e, b: e * sb}
                if sa > 0:
                    w[A] = e * sa
                cells.append({"grid": True, "B": b, "split": f"{int(sa*100)}:{int(sb*100)}", "e": e, "w": w})
    for slug in ALT:
        for e in SHARES:
            cells.append({"grid": False, "B": None, "leg": slug, "split": "single", "e": e,
                          "w": {slug: e, "cash": 1 - e}})
    prices = dict(eq); prices["cash"] = cash
    idxs = {s: boot_idx(len(fr) - 1, s, 26) for s in SEEDS}
    for c in cells:
        nav = simulate(prices, c["w"], fr)
        c["cagr"] = 100 * cagr(nav, fr)
        rets = nav[1:] / nav[:-1] - 1
        c["p95"] = [p95_dd(rets, idxs[s]) for s in SEEDS]
        c["replay_2008"] = replay_dd(nav, fr, "2008-01-01", "2009-03-31")
        c["replay_2020"] = replay_dd(nav, fr, "2020-01-01", "2020-06-30")
        c["replay_2024"] = replay_dd(nav, fr, "2024-09-01", "2026-06-30")
    grid = [c for c in cells if c["grid"]]
    res["grid_cells_evaluated"] = len(grid)
    res["all_cells_evaluated"] = len(cells)

    # 60/40 full window (grid cell e=0.60, 100:0)
    c6040 = [c for c in grid if c["split"] == "100:0" and abs(c["e"] - 0.60) < 1e-9][0]
    res["full_6040"] = {"cagr_after_tax": c6040["cagr"], "p95_b26_seeds": c6040["p95"],
                        "p95_min": min(c6040["p95"]), "p95_max": max(c6040["p95"]),
                        "p95_median": float(np.median(c6040["p95"])),
                        "replay_2008": c6040["replay_2008"], "replay_2020": c6040["replay_2020"],
                        "replay_2024": c6040["replay_2024"]}

    # frontier
    front = {}
    for cap in (25, 35, 50):
        per_seed = []
        for j, s in enumerate(SEEDS):
            ok = [c for c in grid if c["p95"][j] <= cap]
            best = max(ok, key=lambda c: c["cagr"]) if ok else None
            per_seed.append({"seed": s, "cagr": best["cagr"] if best else None,
                             "cell": f'{best["B"]}|{best["split"]}|e={best["e"]}' if best else None,
                             "p95": best["p95"][j] if best else None, "n_feasible": len(ok)})
        v = [x["cagr"] for x in per_seed]
        front[cap] = {"min": min(v), "median": float(np.median(v)), "max": max(v), "per_seed": per_seed}
    res["frontier"] = front
    m = {k: front[k]["median"] for k in front}
    res["return_per_dd_point"] = {"25to35": (m[35] - m[25]) / 10, "35to50": (m[50] - m[35]) / 15}

    # head-to-head
    def h2h(leg_cells, cap):
        out = []
        for j in range(len(SEEDS)):
            p = [c["p95"][j] for c in leg_cells]
            g = [c["cagr"] for c in leg_cells]
            e = [c["e"] for c in leg_cells]
            if p[-1] <= cap:
                out.append({"e": 1.0, "cagr": g[-1], "note": "100% equity under cap"}); continue
            if p[0] > cap:
                out.append({"e": None, "cagr": None, "note": "below grid"}); continue
            for i in range(len(p) - 1):
                if p[i] <= cap < p[i + 1]:
                    f = (cap - p[i]) / (p[i + 1] - p[i])
                    out.append({"e": e[i] + f * (e[i + 1] - e[i]), "cagr": g[i] + f * (g[i + 1] - g[i])})
                    break
        vals = [x["cagr"] for x in out if x["cagr"] is not None]
        es = [x["e"] for x in out if x["e"] is not None]
        return {"median_cagr": float(np.median(vals)), "min": min(vals), "max": max(vals),
                "median_e": float(np.median(es)), "per_seed": out}
    legs = {"momentum50": [c for c in grid if c["split"] == "100:0"]}
    for slug in ALT:
        legs[slug] = [c for c in cells if c.get("leg") == slug]
    res["head_to_head"] = {cap: {k: h2h(v, cap) for k, v in legs.items()} for cap in (25, 35)}
    res["single_leg_tables"] = {k: [{"e": c["e"], "cagr": c["cagr"], "p95": c["p95"]} for c in v]
                                for k, v in legs.items()}

    # ---- anchor 2017-01..2026-06
    fa = pd.date_range("2017-01-06", "2026-06-26", freq="W-FRI")
    cash_a, _ = cash_price(fa)
    anc = {}
    for label, drag in (("ter030", 0.003), ("measured_td", -tdv[A])):
        pa = {A: equity_price(A, fa, drag), "cash": cash_a}
        nav = simulate(pa, {A: 0.6, "cash": 0.4}, fa)
        rets = nav[1:] / nav[:-1] - 1
        row = {"cagr_after_tax": 100 * cagr(nav, fa)}
        for blk in (8, 26):
            ps = [p95_dd(rets, boot_idx(len(rets), s, blk)) for s in SEEDS]
            row[f"p95_b{blk}"] = {"seeds": ps, "median": float(np.median(ps)), "min": min(ps), "max": max(ps)}
        anc[label] = row
    res["anchor"] = {"window": [str(fa[0].date()), str(fa[-1].date())], **anc}

    res["cells"] = [{k: v for k, v in c.items() if k != "w"} for c in cells]
    json.dump(res, open(OUT / "replica_results.json", "w"), indent=1, default=str)
    s = {k: v for k, v in res.items() if k not in ("cells", "single_leg_tables")}
    print(json.dumps(s, indent=1, default=str))


if __name__ == "__main__":
    main()
