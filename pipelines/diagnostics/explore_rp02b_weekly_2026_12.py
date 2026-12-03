"""EXPLORATION: RP-02b — the index-sleeve grid on the WEEKLY 156-week p95 scale (owner rule 2026-12-02).

Method, committed before any result: diagnostics/research/2026-12_rp02b_weekly_METHOD.md. No rule, no trial, no screen.
Reuses #246's lot-level fund-wrapper tax book (explore_index_sleeve_2026_12.Book) with a calendar-day lot rule.

    python pipelines/diagnostics/explore_rp02b_weekly_2026_12.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "pipelines" / "diagnostics")]
import explore_index_sleeve_2026_12 as S  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_rp02b_weekly"
WIN = ("2006-04-07", "2026-11-27")
N_BOOT, BLOCK, H = 10_000, 26, 156
SEEDS = [20261202 + s for s in range(5)]
ALT_LEGS = {"midcap150": [147622, 148726, 148807, 149389], "nifty500": [147625, 152731], "nifty50": [120716, 119063]}
REPLAYS = {"2008-01..2009-03": ("2008-01-01", "2009-03-31"), "2020-01..2020-06": ("2020-01-01", "2020-06-30"),
           "2024-09..2026-06": ("2024-09-01", "2026-06-30")}
CAPS = [25.0, 35.0, 50.0]


def weekly(s: pd.Series) -> pd.Series:
    return s.resample("W-FRI").last().dropna()


def td_of(codes: list, slug: str) -> dict:
    """#246 RP-08 formula: fund CAGR - TRI CAGR on common dates, per fund; the index feed is the median."""
    t = S.tri(slug)
    out = {}
    for c in codes:
        j = pd.concat([S.nav(c), t], axis=1, join="inner").dropna()
        j.columns = ["nav", "tri"]
        y = (j.index[-1] - j.index[0]).days / 365.25
        out[c] = float((j.nav.iloc[-1] / j.nav.iloc[0]) ** (1 / y) - (j.tri.iloc[-1] / j.tri.iloc[0]) ** (1 / y))
    return {"funds": out, "median": float(np.median(list(out.values())))}


def cash_weekly() -> pd.Series:
    arb = weekly(S.nav(S.ARB_CODE)).pct_change()
    liq = weekly(S.nav(S.LIQUID_CODE)).pct_change() - S.LIQUID_MINUS / 52
    first = arb.dropna().index[0]
    return pd.concat([liq[liq.index < first], arb[arb.index >= first]]).dropna()


def returns(feed: dict, slugs: list) -> pd.DataFrame:
    cols = {s: weekly(S.tri(s)).pct_change() + feed.get(s, 0.0) / 52 for s in slugs}
    cols["cash"] = cash_weekly()
    df = pd.DataFrame(cols)
    return df[(df.index > pd.Timestamp(WIN[0])) & (df.index <= pd.Timestamp(WIN[1]))].dropna()


class WBook(S.Book):
    """#246's book; t is a calendar ordinal, and a lot is long-term when held > 365 days."""

    def _sell(self, k, amount):
        units = amount / self.px[k]
        L = self.lots[k]
        while units > 1e-12 and L:
            u = min(units, L[0][0])
            self.real["lt" if self.t - L[0][2] > 365 else "st"] += u * (self.px[k] - L[0][1])
            L[0][0] -= u
            units -= u
            if L[0][0] <= 1e-12:
                L.pop(0)


def simulate(w: dict, R: pd.DataFrame) -> dict:
    b = WBook(w)
    b.t = (R.index[0] - pd.Timedelta(days=7)).toordinal()
    for L in b.lots.values():
        for l in L:
            l[2] = b.t
    navs, idx = [b.value()], [R.index[0] - pd.Timedelta(days=7)]
    dates = list(R.index)
    for i, (d, r) in enumerate(R.iterrows()):
        b.t = d.toordinal()
        for k in b.px:
            b.px[k] *= 1.0 + float(r[k])
        nxt = dates[i + 1] if i + 1 < len(dates) else None
        if d.month == 3 and (nxt is None or nxt.month != 3):        # last Friday of March
            b.rebalance(fy=d.year)
        navs.append(b.value())
        idx.append(d)
    d_last = R.index[-1]
    b.rebalance(fy=d_last.year + (1 if d_last.month > 3 else 0), final=True)
    nav = pd.Series(navs, index=pd.DatetimeIndex(idx))
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    return {"nav": nav, "at_cagr": ((b.liq / S.START_CAP) ** (1 / yrs) - 1) * 100,
            "maxdd_hist": float((nav / nav.cummax() - 1).min() * 100)}


def boot_idx(T: int, seed: int, block: int = BLOCK) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idx = np.empty((N_BOOT, H), dtype=np.int32)
    idx[:, 0] = rng.integers(0, T, N_BOOT)
    new = rng.random((N_BOOT, H)) < 1.0 / block
    jumps = rng.integers(0, T, (N_BOOT, H))
    for h in range(1, H):
        idx[:, h] = np.where(new[:, h], jumps[:, h], (idx[:, h - 1] + 1) % T)
    return idx


def p95(r: np.ndarray, idx: np.ndarray) -> float:
    p = np.cumprod(1.0 + r[idx], axis=1)
    p = np.concatenate([np.ones((p.shape[0], 1)), p], axis=1)
    return float(-np.percentile((p / np.maximum.accumulate(p, axis=1) - 1).min(axis=1), 5) * 100)


def replay(nav: pd.Series, a: str, b: str) -> float:
    s = nav[(nav.index >= nav.index[nav.index < pd.Timestamp(a)].max()) & (nav.index <= pd.Timestamp(b))]
    return float((s / s.cummax() - 1).min() * 100)


def interp_at_cap(rows: list, cap: float) -> dict:
    """rows: [(e, p95, cagr)] sorted by e. Linear interpolation to the e* where p95 = cap."""
    rows = sorted(rows)
    if rows[-1][1] <= cap:
        return {"e_star": 1.0, "cagr": rows[-1][2], "cap_binding": False}
    if rows[0][1] > cap:
        return {"e_star": None, "cagr": None, "cap_binding": True, "note": "even the lowest equity share exceeds the cap"}
    for (e0, p0, c0), (e1, p1, c1) in zip(rows[:-1], rows[1:]):
        if p0 <= cap < p1:
            f = (cap - p0) / (p1 - p0)
            return {"e_star": e0 + f * (e1 - e0), "cagr": c0 + f * (c1 - c0), "cap_binding": True}
    return {"e_star": None, "cagr": None}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    feed = json.loads((S.OUT_DIR / "rp08_funds.json").read_text())["td_feed"]          # #246 RP-08 feed
    alt_td = {s: td_of(c, s) for s, c in ALT_LEGS.items()}
    for s, v in alt_td.items():
        feed[s] = v["median"]
    slugs = ["midcap150_momentum50"] + S.B_CHOICES + ["midcap150", "nifty500", "nifty50"]
    R = returns(feed, slugs)
    T = len(R)
    IDX = {s: boot_idx(T, s) for s in SEEDS}
    cells, seen = [], {}

    def run_cell(key, w):
        if key in seen:
            return seen[key]
        sim = simulate(w, R[list(w)])
        r = sim["nav"].pct_change().dropna().to_numpy()
        res = {"at_cagr": sim["at_cagr"], "maxdd_hist": sim["maxdd_hist"],
               "p95": {str(s): p95(r, IDX[s]) for s in SEEDS},
               "replays": {k: replay(sim["nav"], a, b) for k, (a, b) in REPLAYS.items()}}
        seen[key] = res
        return res

    for B in S.B_CHOICES:
        for e in S.EQUITY:
            for sp in S.SPLITS:
                key = ("A", e) if sp == 1.0 else (B, e, sp)
                w = {k: v for k, v in S.weights(e, sp, B).items() if v > 0 or k == "cash"}
                cells.append({"table": B, "leg": "midcap150_momentum50" if sp == 1.0 else f"mom50+{B}",
                              "equity": e, "a_share": sp, **run_cell(key, w)})
    for L in ("midcap150", "nifty500", "nifty50"):
        for e in S.EQUITY:
            cells.append({"table": f"single_{L}", "leg": L, "equity": e, "a_share": 1.0,
                          **run_cell((L, e), {L: e, "cash": 1 - e})})
    df = pd.DataFrame(cells)
    for s in SEEDS:
        df[f"p95_{s}"] = df["p95"].map(lambda d, s=s: d[str(s)])
    grid = df[~df.table.str.startswith("single_")]

    # (i) frontier level per cap: per seed, the max after-tax CAGR among cells with p95 <= cap
    frontier = {}
    for c in CAPS:
        frontier[str(c)] = {}
        for tb in ["overall"] + S.B_CHOICES:
            d = grid if tb == "overall" else grid[grid.table == tb]
            lv, att = [], []
            for s in SEEDS:
                ok = d[d[f"p95_{s}"] <= c]
                if len(ok):
                    r = ok.loc[ok.at_cagr.idxmax()]
                    lv.append(float(r.at_cagr))
                    att.append((float(r.equity), float(r.a_share), r.leg))
            frontier[str(c)][tb] = {"cagr_min": min(lv), "cagr_median": float(np.median(lv)), "cagr_max": max(lv),
                                    "attaining_cells": sorted(set(att))} if lv else None
    rpp = []
    o = frontier
    for c1, c2 in zip(CAPS[:-1], CAPS[1:]):
        a, b = o[str(c1)]["overall"], o[str(c2)]["overall"]
        rpp.append({"from": c1, "to": c2, "d_cagr_pp": b["cagr_median"] - a["cagr_median"],
                    "cagr_per_dd_point": (b["cagr_median"] - a["cagr_median"]) / (c2 - c1)})
    # (iii) head-to-head of single equity legs at equal p95
    h2h = {}
    legs = {"midcap150_momentum50": grid[(grid.a_share == 1.0)].drop_duplicates("equity"),
            **{L: df[df.table == f"single_{L}"] for L in ("midcap150", "nifty500", "nifty50")}}
    for cap in (25.0, 35.0):
        h2h[str(cap)] = {}
        for L, d in legs.items():
            per = [interp_at_cap([(float(x.equity), float(getattr(x, f"p95_{s}")), float(x.at_cagr)) for x in d.itertuples()], cap)
                   for s in SEEDS]
            cg = [p["cagr"] for p in per if p["cagr"] is not None]
            es = [p["e_star"] for p in per if p["e_star"] is not None]
            h2h[str(cap)][L] = {"cagr_median": float(np.median(cg)) if cg else None, "cagr_min": min(cg) if cg else None,
                                "cagr_max": max(cg) if cg else None, "e_star_median": float(np.median(es)) if es else None,
                                "cap_binding": all(p.get("cap_binding", True) for p in per)}
    # (iv) anchors
    anch = {}
    Ra = returns({**feed, "midcap150_momentum50": -0.003}, ["midcap150_momentum50"])
    Ra = Ra[(Ra.index >= pd.Timestamp("2017-01-06")) & (Ra.index <= pd.Timestamp("2026-06-26"))]
    sim = simulate({"midcap150_momentum50": 0.6, "cash": 0.4}, Ra)
    r = sim["nav"].pct_change().dropna().to_numpy()
    anch["2017_2026_ter030"] = {"at_cagr": sim["at_cagr"], "p95_block8": p95(r, boot_idx(len(r), SEEDS[0], 8)),
                                "p95_block26": p95(r, boot_idx(len(r), SEEDS[0], 26)), "maxdd_hist": sim["maxdd_hist"]}
    Rb = returns(feed, ["midcap150_momentum50"])
    Rb2 = Rb[(Rb.index >= pd.Timestamp("2017-01-06")) & (Rb.index <= pd.Timestamp("2026-06-26"))]
    sim = simulate({"midcap150_momentum50": 0.6, "cash": 0.4}, Rb2)
    r = sim["nav"].pct_change().dropna().to_numpy()
    anch["2017_2026_td_measured"] = {"at_cagr": sim["at_cagr"], "p95_block8": p95(r, boot_idx(len(r), SEEDS[0], 8)),
                                     "p95_block26": p95(r, boot_idx(len(r), SEEDS[0], 26)), "maxdd_hist": sim["maxdd_hist"]}
    full = seen[("A", 0.6)]
    anch["2006_2026_td_measured"] = {"at_cagr": full["at_cagr"], "p95_by_seed": full["p95"], "replays": full["replays"],
                                     "maxdd_hist": full["maxdd_hist"]}
    pre_post = {}
    for slug in ("midcap150", "nifty500", "nifty50"):
        pre_post[slug] = {"td_funds": alt_td[slug]["funds"], "td_median": alt_td[slug]["median"]}
    out = {"window": [str(R.index[0].date()), str(R.index[-1].date())], "weeks": T, "n_distinct_cells": len(seen),
           "n_table_entries": int(len(df)), "seeds": SEEDS, "block": BLOCK, "td_feed": feed, "alt_leg_td": pre_post,
           "frontier": frontier, "return_per_dd_point": rpp, "head_to_head": h2h, "anchor": anch}
    df.drop(columns=["p95"]).to_csv(OUT / "grid.csv", index=False)
    (OUT / "rp02b.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("window", "weeks", "n_distinct_cells", "anchor")}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
