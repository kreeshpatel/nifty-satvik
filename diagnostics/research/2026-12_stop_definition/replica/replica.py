"""Blind replica — stop-definition mismatch (engine stop S_e vs card stop S_c vs record stop S_r).

Written from diagnostics/research/2026-12_stop_definition_METHOD.md only (commit 0eb0858). Does not read
pipelines/diagnostics/diag_stop_definition_2026_12.py or the original outputs. Writes only
replica_results.json (+ per-fill CSVs) beside this file. No raw prices are written.

Run:  python diagnostics/research/2026-12_stop_definition/replica/replica.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
LIVE_PKL = Path("C:/ns-techm/data/ohlcv.pkl")
EPS = 0.01          # "equal within Rs 0.01"
MRP = 0.10          # max_risk_pct


# ----------------------------------------------------------------------------- helpers
def weekly_closes(dates: pd.DatetimeIndex, closes: np.ndarray) -> pd.Series:
    """Last daily close of each ISO (year, week); indexed by (year, week) tuple."""
    df = pd.DataFrame({"c": closes}, index=pd.DatetimeIndex(dates))
    iso = df.index.isocalendar()
    df["k"] = list(zip(iso.year.astype(int), iso.week.astype(int)))
    return df.groupby("k", sort=True)["c"].last()


def iso_key(d) -> tuple[int, int]:
    c = pd.Timestamp(d).isocalendar()
    return (int(c[0]), int(c[1]))


def first_hit(wc: pd.Series, k0, k1, stop: float):
    """Index (0-based week ordinal within the window) of the first weekly close <= stop, else None."""
    win = wc[[k for k in wc.index if k0 <= k <= k1]]
    for n, v in enumerate(win.to_numpy()):
        if v <= stop:
            return n
    return None


def classify(rows: list[dict], key_c: str) -> dict:
    """Counts and |diff| stats for S_x (key_c) vs S_e."""
    d = pd.DataFrame(rows)
    diff = d[key_c] - d["S_e"]
    gt = int((diff > EPS).sum()); lt = int((diff < -EPS).sum()); eq = int((diff.abs() <= EPS).sum())
    pct = (diff.abs() / d["fill"] * 100.0)
    rr = (diff.abs() / (d["fill"] - d["S_e"]))
    nz = diff.abs() > EPS
    hc = d["h_" + key_c[2:]]; he = d["h_e"]
    differs = [(a, b) for a, b in zip(hc, he) if not (pd.isna(a) and pd.isna(b)) and not (a == b)]
    x_first_or_only = sum(1 for a, b in differs if not pd.isna(a) and (pd.isna(b) or a < b))
    e_first_or_only = sum(1 for a, b in differs if not pd.isna(b) and (pd.isna(a) or b < a))
    x_only = sum(1 for a, b in differs if not pd.isna(a) and pd.isna(b))
    e_only = sum(1 for a, b in differs if pd.isna(a) and not pd.isna(b))
    q = lambda s, p: (float(np.percentile(s, p)) if len(s) else None)
    return {
        "n": int(len(d)), f"{key_c}>S_e": gt, f"{key_c}<S_e": lt, f"{key_c}=S_e": eq,
        "abs_diff_pct_of_fill": {"median": q(pct, 50), "p90": q(pct, 90)},
        "abs_diff_R": {"median": q(rr, 50), "p90": q(rr, 90)},
        "abs_diff_pct_of_fill_nonzero_only": {"n": int(nz.sum()), "median": q(pct[nz], 50), "p90": q(pct[nz], 90)},
        "abs_diff_R_nonzero_only": {"median": q(rr[nz], 50), "p90": q(rr[nz], 90)},
        "exits_differ": len(differs),
        f"{key_c[:3]}_hit_first_or_only": x_first_or_only,
        "S_e_hit_first_or_only": e_first_or_only,
        f"{key_c[:3]}_hit_only_in_window": x_only,
        "S_e_hit_only_in_window": e_only,
        "differ_ids": [r["id"] for r, (a, b) in zip(rows, zip(hc, he))
                       if not (pd.isna(a) and pd.isna(b)) and not (a == b)],
    }


def per_fill(id_, fill, lo, s_c, wc, k0, k1):
    s_e = max(lo, fill * (1.0 - MRP))
    s_r = max(s_c, fill * (1.0 - MRP))
    return {"id": id_, "fill": fill, "band_low": lo, "S_e": s_e, "S_c": s_c, "S_r": s_r,
            "diff_c_pct": (s_c - s_e) / fill * 100.0, "diff_c_R": (s_c - s_e) / (fill - s_e),
            "diff_r_pct": (s_r - s_e) / fill * 100.0, "diff_r_R": (s_r - s_e) / (fill - s_e),
            "fill_le_card_stop": bool(fill <= s_c),
            "n_weeks": int(sum(1 for k in wc.index if k0 <= k <= k1)),
            "h_e": first_hit(wc, k0, k1, s_e), "h_c": first_hit(wc, k0, k1, s_c),
            "h_r": first_hit(wc, k0, k1, s_r)}


def summarize(rows):
    return {"S_c": classify(rows, "S_c"), "S_r": classify(rows, "S_r")}


def rows_trunc(rows, px, as_of):
    """Sensitivity (ambiguity A3): the exit week's 'close' is the last close ON OR BEFORE the exit date,
    not the full ISO week's last close."""
    out = []
    for r in rows:
        t = r.get("tkr") or r["id"].split(":")[0]
        df = px[t]
        end = pd.Timestamp(r["exit_date"]) if r.get("exit_date") else as_of
        df = df[pd.DatetimeIndex(df.index) <= end]
        wc = weekly_closes(df.index, df["Close"].to_numpy(dtype=float))
        k0, k1 = iso_key(r["entry_date"]), iso_key(end)
        f = per_fill(r["id"], r["fill"], r["band_low"], r["S_c"], wc, k0, k1)
        out.append(f)
    return out


# ----------------------------------------------------------------------------- live
def live():
    doc = json.loads((ROOT / "results/issued_calls.json").read_text(encoding="utf-8"))
    as_of = pd.Timestamp(doc["as_of"])
    sha = hashlib.sha256(LIVE_PKL.read_bytes()).hexdigest()
    px = pd.read_pickle(LIVE_PKL)
    rows = []
    for r in doc["rows"]:
        if r.get("state") not in ("FILLED", "EXITED"):
            continue
        df = px[r["ticker"]]
        df = df[pd.DatetimeIndex(df.index) <= as_of]
        wc = weekly_closes(df.index, df["Close"].to_numpy(dtype=float))
        k0 = iso_key(r["entry_date"])
        k1 = iso_key(r["exit_date"]) if r["state"] == "EXITED" else iso_key(as_of)
        f = per_fill(r["id"], float(r["fill_price"]), float(r["band_low"]), float(r["stop"]), wc, k0, k1)
        f.update(state=r["state"], entry_date=r["entry_date"], exit_date=r.get("exit_date"),
                 card_entry=r.get("card_entry"), record_stop0=r.get("stop0"),
                 stop_eq_band_low=abs(float(r["stop"]) - float(r["band_low"])) <= EPS)
        rows.append(f)
    # self-check: S_r should equal the record's stop0 (2 dp)
    s0_mismatch = [x["id"] for x in rows if x["record_stop0"] is not None
                   and abs(round(x["S_r"], 2) - float(x["record_stop0"])) > EPS]
    return {"as_of": doc["as_of"], "ohlcv_sha256": sha, "n": len(rows), **summarize(rows),
            "n_stop_eq_band_low": sum(x["stop_eq_band_low"] for x in rows),
            "n_fill_le_card_stop": sum(x["fill_le_card_stop"] for x in rows),
            "check_S_r_vs_record_stop0_mismatch": s0_mismatch,
            "sensitivity_truncate_exit_week_at_exit_date": summarize(rows_trunc(rows, px, as_of)),
            "per_call": rows}


# ----------------------------------------------------------------------------- backtest
def backtest():
    from nq.lab import runs
    R94, liveb, load_demerger_rows, corrected_universe = runs._engine()
    from nq.data.membership import load_membership
    cut = runs.cut_universe(corrected_universe())
    last = runs.assert_within_cut(cut)
    P = R94.prep_weekly_rank(cut, **liveb["LIVE_PREP"])
    as_of = max((pd.Timestamp(s["dates"][-1]) for s in P.values()), default=None)
    events = R94.build_demerger_events(cut, load_demerger_rows(), **{**liveb["LIVE_PREP"], "as_of": as_of})
    mem = load_membership()
    kw = runs.engine_kwargs({})                      # no "fill_guard" key exists in the lab config
    kw.update(start="2017-01-01", uncapped=True)     # lab MIN_START is 2019; set directly on the engine kwargs
    assert not kw.get("no_fill_at_or_below_stop", False)
    ledger: list = []
    R94.backtest(P, mem, ledger=ledger, a_grade=R94.grade_a_entries(P), **kw, demerger_events=events)
    L = pd.DataFrame(ledger)
    rows = []
    demerger_touch = []
    for _, x in L.iterrows():
        t = x["tkr"]; s = P[t]
        dates = pd.DatetimeIndex(s["dates"])
        i = int(np.flatnonzero(dates == pd.Timestamp(x["entry_date"]))[0])
        wins = [(e0, w) for e0, w in s["entry_win"].items() if i in set(w[0])]
        assert len(wins) == 1, (t, x["entry_date"], len(wins))
        e0, w = wins[0]
        days, lo, hi = w[0], float(w[1]), float(w[2])
        fill = float(s["o"][i])
        assert abs(round(fill, 2) - float(x["entry"])) <= 0.006, (t, fill, x["entry"])
        sig_close = float(s["c"][min(days) - 1])
        card_entry = sig_close if lo < sig_close < hi else (lo + hi) / 2.0
        s_c = max(lo, card_entry * (1.0 - MRP))
        df = cut[t]
        wc = weekly_closes(df.index, df["Close"].to_numpy(dtype=float))
        k0, k1 = iso_key(x["entry_date"]), iso_key(x["exit_date"])
        f = per_fill(f"{t}:{pd.Timestamp(x['entry_date']).date()}", fill, lo, s_c, wc, k0, k1)
        f.update(tkr=t, entry_date=str(pd.Timestamp(x["entry_date"]).date()),
                 exit_date=str(pd.Timestamp(x["exit_date"]).date()), reason=x["reason"], R=x["R"],
                 card_entry=card_entry, band_high=hi, ledger_stop0=float(x["stop0"]),
                 S_e_matches_ledger_stop0=abs(round(max(lo, fill * 0.9), 2) - float(x["stop0"])) <= 0.006)
        rows.append(f)
        if events and t in events:
            demerger_touch.append(f["id"])
    below = [r for r in rows if r["fill_le_card_stop"]]
    rest = [r for r in rows if not r["fill_le_card_stop"]]
    return {"n_ledger": len(rows), "last_bar": str(last.date()),
            "first_entry": min(r["entry_date"] for r in rows), "last_entry": max(r["entry_date"] for r in rows),
            "S_e_vs_ledger_stop0_mismatch": [r["id"] for r in rows if not r["S_e_matches_ledger_stop0"]],
            "fills_le_card_stop": [{k: r[k] for k in ("id", "fill", "band_low", "card_entry", "S_c", "S_e",
                                                      "S_r", "h_e", "h_c", "h_r", "reason", "R")} for r in below],
            "all": summarize(rows), "excl_fill_le_card_stop": summarize(rest),
            "tickers_with_demerger_events_in_ledger": demerger_touch,
            "sensitivity_truncate_exit_week_at_exit_date": summarize(rows_trunc(rows, cut, None)),
            "per_fill": rows}


if __name__ == "__main__":
    res = {"live": live(), "backtest": backtest()}
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    for pop in ("live",):
        print(pop, json.dumps({k: v for k, v in res[pop].items()}, indent=1, default=str)[:4000])
    b = res["backtest"]
    print(json.dumps({k: b[k] for k in b if k not in ("all", "excl_fill_le_card_stop")}, indent=1, default=str))
    for k in ("all", "excl_fill_le_card_stop"):
        for s in ("S_c", "S_r"):
            d = {kk: vv for kk, vv in b[k][s].items() if kk != "differ_ids"}
            print(k, s, json.dumps(d, default=str))
