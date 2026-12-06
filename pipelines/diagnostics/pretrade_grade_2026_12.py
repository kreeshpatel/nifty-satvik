"""Pre-trade grade (IDEA-27): factors on the uncapped Grade-A ledger, grade -> P(win) fit, reliability and Brier.

Method, committed before any outcome was read: diagnostics/research/2026-12_pretrade_grade/METHOD.md.

    NQ_ROOT=C:/nifty-satvik python pipelines/diagnostics/pretrade_grade_2026_12.py factors   # no outcome read
    NQ_ROOT=C:/nifty-satvik python pipelines/diagnostics/pretrade_grade_2026_12.py report    # labels, fit, Brier
    NQ_ROOT=C:/nifty-satvik python pipelines/diagnostics/pretrade_grade_2026_12.py snapshot  # live cluster snapshot

HOLDOUT: trades with entry after 2024-06-30 are dropped at load; prices, ASM events and PR zips are cut at
2024-06-30; a trade still open at the cut has its R and exit price dropped at load and is marked at the cut.
Only derived figures are committed, never raw prices.
"""
from __future__ import annotations

import json
import os
import pickle
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
DATA_ROOT = Path(os.environ.get("NQ_ROOT") or ROOT)

from nq.risk import pretrade_grade as PG  # noqa: E402
import pretrade_grade as LG  # noqa: E402

LEDGER = ROOT / "research" / "substrate" / "tv_review" / "all_trades_uncapped.csv"
OUT = ROOT / "diagnostics" / "research" / "2026-12_pretrade_grade"
CUT = pd.Timestamp("2024-06-30")
LAST_SESSION = pd.Timestamp("2024-06-28")
FIT = (pd.Timestamp("2017-01-01"), pd.Timestamp("2023-12-31"))
REL = (pd.Timestamp("2024-01-01"), pd.Timestamp("2024-06-30"))
ANCHOR_ROWS = 971


def load_ledger() -> pd.DataFrame:
    """The ledger, cut at the holdout: the anchor count first, then rows with entry > 2024-06-30 dropped, then the R
    and exit of every trade still open at the cut dropped (open_at_cut = True)."""
    t = pd.read_csv(LEDGER)
    assert len(t) == ANCHOR_ROWS, f"anchor: ledger has {len(t)} rows, expected {ANCHOR_ROWS}"
    t["entry_date"] = pd.to_datetime(t["entry_date"])
    t = t[t["entry_date"] <= CUT].copy()
    t["signal_week"] = pd.to_datetime(t["signal_week"])
    t["exit_date"] = pd.to_datetime(t["exit_date"])
    t["open_at_cut"] = t["exit_date"].isna() | (t["exit_date"] > CUT)
    t.loc[t["open_at_cut"], ["R", "exit_px", "exit_date", "reason", "pct_move", "mfe_pct", "mfe_R", "mae_pct",
                             "weeks_held"]] = np.nan
    t["ticker"] = t["tv_symbol"].str.replace("NSE:", "", regex=False)
    t["window"] = np.where(t["entry_date"] <= FIT[1], "fit", "reliability")
    t = t[t["entry_date"] >= FIT[0]].reset_index(drop=True)
    t["tid"] = t["ticker"] + ":" + t["entry_date"].dt.strftime("%Y-%m-%d")
    return t


def load_prices() -> dict:
    """ohlcv.pkl, then the backfill for names it lacks, then the delisted alias map (run_bhanushali_path1.
    corrected_universe); every series cut at 2024-06-30."""
    px = dict(pd.read_pickle(DATA_ROOT / "data" / "ohlcv.pkl"))
    bf = pickle.load(open(DATA_ROOT / "data" / "ohlcv_backfill.pkl", "rb"))
    for k, v in bf.items():
        px.setdefault(k, v)
    amap = json.load(open(DATA_ROOT / "data" / "delisted_alias_map.json"))["aliases"]
    for old, spec in amap.items():
        src = px.get(spec["to"])
        if src is None:
            continue
        px[old] = src[src.index <= pd.Timestamp(spec["valid_until"])] if "valid_until" in spec else src
    return {k: v[pd.DatetimeIndex(v.index) <= CUT] for k, v in px.items() if v is not None and len(v)}


def compute_factors() -> pd.DataFrame:
    t = load_ledger()
    px = load_prices()
    bm, days = LG.load_bm("2018-10-01", CUT)
    asm = LG.load_asm()
    asm = asm[asm["date"] <= CUT] if asm is not None else None
    cl = LG.load_clusters()
    cons = LG.load_constituents()
    open_book = t[["ticker", "entry_date", "exit_date"]]
    recs = []
    for r in t.itertuples(index=False):
        d = r.signal_week
        o = open_book[(open_book["entry_date"] <= d) & (open_book["exit_date"].isna() | (open_book["exit_date"] > d))
                      & ~((open_book["ticker"] == r.ticker) & (open_book["entry_date"] == r.entry_date))]
        res = PG.grade_signal(r.ticker, d, px.get(r.ticker), bm_rows=bm.get(r.ticker), bm_covered=LG.bm_covered(d, days),
                              surv_flag=LG.asm_flag(asm, r.ticker, d), cluster=cl.of(r.ticker, d),
                              open_clusters=[cl.of(x, d) for x in o["ticker"]], constituents=cons)
        f = res["factors"]
        recs.append({"tid": r.tid, "ticker": r.ticker, "signal_date": d.date(), "entry_date": r.entry_date.date(),
                     "window": r.window, "has_prices": r.ticker in px,
                     **{f"s_{k}": res["scores"][k] for k in PG.FACTORS},
                     **{f"known_{k}": bool(f[k].get("known")) for k in PG.FACTORS},
                     "ext_pct": f["ext"].get("pct"), "gap_count": f["gap_through"].get("count"),
                     "liq_ratio": f["liquidity"].get("ratio"), "locks": f["crash"].get("locks"),
                     "surv_flag": f["crash"].get("surv_flag"), "n_open_same": f["cluster"].get("n_open_same"),
                     "results_in_window": f["event"].get("results_in_window"), "in_index": f["index_overlap"].get("in_index"),
                     "score": res["score"], "grade": res["grade"]})
    return pd.DataFrame(recs)


def bhav_lock_check(fac: pd.DataFrame, px: dict) -> dict:
    """Cross-check of F5 locks: vendor bars vs the NSE bhavcopy (EQ/BE), for signals whose 252-session window lies in
    2019-01-01..2023-12-31 (signal dates 2020-01-15..2023-12-31)."""
    bh = pd.read_parquet(DATA_ROOT / "data" / "bhavcopy.parquet", columns=["date", "symbol", "series", "high", "low",
                                                                           "close", "prev_close", "open", "volume"])
    bh = bh[(bh["date"] <= CUT) & bh["series"].isin(["EQ", "BE"])]
    sub = fac[(pd.to_datetime(fac["signal_date"]) >= "2020-01-15") & (pd.to_datetime(fac["signal_date"]) <= "2023-12-31")]
    g = {s: x.set_index("date").sort_index() for s, x in bh[bh["symbol"].isin(set(sub["ticker"]))].groupby("symbol")}
    agree = n = 0
    rows = []
    for r in sub.itertuples(index=False):
        b = g.get(r.ticker)
        if b is None or r.locks is None or pd.isna(r.locks):
            continue
        b = b[b.index <= pd.Timestamp(r.signal_date)].iloc[-252:]
        tol = PG.LOCK_TOL * b["close"].abs()
        lk = int((((b["high"] - b["low"]).abs() <= tol) & ((b["close"] - b["high"]).abs() <= tol)
                  & (b["close"] <= b["prev_close"] * (1 - PG.LOCK_MIN_DROP))).sum()) if len(b) else 0
        cat = lambda v: 0 if v == 0 else (1 if v == 1 else 2)  # noqa: E731
        n += 1
        agree += cat(lk) == cat(int(r.locks))
        if cat(lk) != cat(int(r.locks)):
            rows.append({"tid": r.tid, "vendor_locks": int(r.locks), "bhav_locks": lk})
    return {"n": n, "category_agreement": agree / n if n else None, "disagreements": rows[:30],
            "n_disagree": len(rows)}


def cmd_factors() -> None:
    fac = compute_factors()
    OUT.mkdir(parents=True, exist_ok=True)
    fac.to_csv(OUT / "factors_per_trade.csv", index=False)
    fit = fac[fac["window"] == "fit"]
    fac["year"] = pd.to_datetime(fac["signal_date"]).dt.year
    summ = {"n_trades": {"fit": int(len(fit)), "reliability": int((fac["window"] == "reliability").sum())},
            "no_prices": int((~fac["has_prices"]).sum()),
            "max_share_one_score_fit": {k: float(fit[f"s_{k}"].value_counts(normalize=True).max()) for k in PG.FACTORS},
            "unknown_share_by_year": {k: {str(y): float(1 - g[f"known_{k}"].mean()) for y, g in fac.groupby("year")}
                                      for k in PG.FACTORS},
            "grade_dist": {w: {g: int(n) for g, n in x["grade"].value_counts().sort_index().items()}
                           for w, x in fac.groupby("window")},
            "score_dist_fit": {str(s): int(n) for s, n in fit["score"].value_counts().sort_index().items()},
            "factor_score_dist_fit": {k: {str(s): int(n) for s, n in fit[f"s_{k}"].value_counts().sort_index().items()}
                                      for k in PG.FACTORS}}
    try:
        summ["lock_cross_check_bhavcopy"] = bhav_lock_check(fac, None)
    except Exception as exc:  # noqa: BLE001 - reported, not hidden
        summ["lock_cross_check_bhavcopy"] = {"error": f"{type(exc).__name__}: {exc}"}
    (OUT / "factors_summary.json").write_text(json.dumps(summ, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(summ, indent=1, default=str))


def labels(fac: pd.DataFrame) -> pd.DataFrame:
    """y = 1 if R > 0 (sign of hybrid R = sign of R); trades open at the cut: last close <= 2024-06-28 > entry."""
    t = load_ledger().set_index("tid")
    px = load_prices()
    out = fac.copy()
    ys, marked = [], []
    for r in out.itertuples(index=False):
        x = t.loc[r.tid]
        if bool(x["open_at_cut"]):
            df = px.get(r.ticker)
            c = df[pd.DatetimeIndex(df.index) <= LAST_SESSION]["Close"] if df is not None else pd.Series(dtype=float)
            ys.append(int(len(c) > 0 and float(c.iloc[-1]) > float(x["entry"])))
            marked.append(True)
        else:
            ys.append(int(float(x["R"]) > 0))
            marked.append(False)
    out["y"], out["marked_at_cut"] = ys, marked
    return out


def block_boot(rel: pd.DataFrame, p: np.ndarray, b: float, n_draw: int = 2000, seed: int = 0) -> list:
    rng = np.random.default_rng(seed)
    wk = rel["signal_date"].astype(str).to_numpy()
    weeks = np.unique(wk)
    idx = {w: np.where(wk == w)[0] for w in weeks}
    y = rel["y"].to_numpy(float)
    diffs = []
    for _ in range(n_draw):
        pick = np.concatenate([idx[w] for w in rng.choice(weeks, size=len(weeks), replace=True)])
        diffs.append(np.mean((p[pick] - y[pick]) ** 2) - np.mean((b - y[pick]) ** 2))
    return [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]


def reliability(rel: pd.DataFrame, table: dict) -> dict:
    p = np.array([table["grades"][g]["p"] for g in rel["grade"]])
    b = table["base_rate"]
    bs, bs0 = PG.brier(p, rel["y"]), PG.brier([b] * len(rel), rel["y"])
    rows = {g: {"n": int((rel["grade"] == g).sum()), "predicted_p": round(table["grades"][g]["p"], 4),
                "observed": (float(rel.loc[rel["grade"] == g, "y"].mean()) if (rel["grade"] == g).any() else None)}
            for g in ("A", "B", "C", "D")}
    return {"n": int(len(rel)), "observed_base": float(rel["y"].mean()) if len(rel) else None, "table": rows,
            "brier": bs, "brier_base_rate": bs0, "brier_skill": 1 - bs / bs0 if bs0 else None,
            "brier_minus_base_ci95_block_bootstrap": block_boot(rel.reset_index(drop=True), p, b) if len(rel) else None}


def cmd_report() -> None:
    fac = pd.read_csv(OUT / "factors_per_trade.csv")
    lab = labels(fac)
    fit, rel = lab[lab["window"] == "fit"], lab[lab["window"] == "reliability"]
    table = PG.fit_table(fit["grade"], fit["y"])
    table.update({"fit_window": "entry 2017-01-01..2023-12-31", "formula": "p_g = (wins_g + 2 b) / (n_g + 2)",
                  "source": "pipelines/diagnostics/pretrade_grade_2026_12.py report; METHOD.md section 4"})
    (OUT / "grade_table.json").write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")
    res = {"fit_in_sample": reliability(fit, table), "reliability_2024H1": reliability(rel, table),
           "reliability_2024H1_closed_only": reliability(rel[~rel["marked_at_cut"]], table),
           "marked_at_cut": {"fit": int(fit["marked_at_cut"].sum()), "reliability": int(rel["marked_at_cut"].sum())},
           "per_factor_fit_win_rate": {k: {str(s): {"n": int(len(g)), "win": float(g["y"].mean())}
                                           for s, g in fit.groupby(f"s_{k}")} for k in PG.FACTORS},
           "per_factor_rel_win_rate": {k: {str(s): {"n": int(len(g)), "win": float(g["y"].mean())}
                                           for s, g in rel.groupby(f"s_{k}")} for k in PG.FACTORS},
           "grade_table": table}
    lab[["tid", "window", "grade", "score", "y", "marked_at_cut"]].to_csv(OUT / "labels_per_trade.csv", index=False)
    (OUT / "report.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))


def cmd_snapshot() -> None:
    c = pd.read_parquet(DATA_ROOT / "data" / "peer_clusters.parquet")
    c["month_end"] = pd.to_datetime(c["month_end"])
    m = c["month_end"].max()
    x = c[c["month_end"] == m]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "peer_clusters_latest.json").write_text(json.dumps(
        {"_doc": "Derived: the latest month_end of data/peer_clusters.parquet (symbol -> PIT peer cluster), for the "
                 "live shadow grade's F6 where the parquet is absent (Actions). Valid for any date after month_end.",
         "month_end": str(m.date()), "k": int(x["k"].iloc[0]),
         "clusters": {s: int(v) for s, v in sorted(zip(x["symbol"], x["cluster"]))}}, indent=1) + "\n", encoding="utf-8")
    print(f"snapshot {m.date()}: {len(x)} names")


if __name__ == "__main__":
    {"factors": cmd_factors, "report": cmd_report, "snapshot": cmd_snapshot}[sys.argv[1]]()
