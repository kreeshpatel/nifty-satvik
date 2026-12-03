"""MEASUREMENT: engine stop vs card/record stop (method: diagnostics/research/2026-12_stop_definition_METHOD.md, 0eb0858).

    python pipelines/diagnostics/diag_stop_definition_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl

Live: the 39 filled calls of results/issued_calls.json. Backtest: the 655 pre-guard Grade-A fills of the live-config
uncapped ledger 2017-01-01..2024-06-28 (cut universe). No trial counter moves; the lab run ledger is not written.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

import diag_fill_vs_stop_2026_12 as FV  # noqa: E402  (card_of, window_of, run_book: the same reconstruction)

OUT = ROOT / "diagnostics" / "research" / "2026-12_stop_definition"
MAX_RISK = 0.10
EPS = 0.01


def weekly_closes(dates, closes) -> pd.Series:
    dts = pd.DatetimeIndex(dates).normalize()
    s = pd.Series(np.asarray(closes, dtype=float), index=dts)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    iso = s.index.isocalendar()
    key = iso["year"].to_numpy() * 100 + iso["week"].to_numpy()
    g = pd.DataFrame({"k": key, "d": s.index, "c": s.values}).groupby("k", sort=True).last()
    return pd.Series(g["c"].values, index=pd.DatetimeIndex(g["d"].values))


def first_hit(wc: pd.Series, entry_d, end_d, stop: float):
    """First weekly close <= stop, from the entry week through the week of end_d (inclusive)."""
    e = pd.Timestamp(entry_d); x = pd.Timestamp(end_d)
    ew = e - pd.Timedelta(days=e.weekday())            # Monday of the entry week
    xw = x - pd.Timedelta(days=x.weekday()) + pd.Timedelta(days=6)
    w = wc[(wc.index >= ew) & (wc.index <= xw)]
    hit = w[w <= stop + 1e-9]
    return None if hit.empty else pd.Timestamp(hit.index[0])


def row(fill, s_e, s_c, wc, entry_d, end_d) -> dict:
    s_r = max(s_c, fill * (1.0 - MAX_RISK))
    risk = fill - s_e
    he, hc, hr = (first_hit(wc, entry_d, end_d, s) for s in (s_e, s_c, s_r))
    def cmp(a, b):
        if a == b:
            return "same"
        if b is None or (a is not None and a < b):
            return "card_first_or_only"
        return "engine_first_or_only"
    return {"fill": fill, "S_e": s_e, "S_c": s_c, "S_r": s_r,
            "dir_c": "c_gt_e" if s_c > s_e + EPS else ("c_lt_e" if s_c < s_e - EPS else "equal"),
            "dir_r": "r_gt_e" if s_r > s_e + EPS else ("r_lt_e" if s_r < s_e - EPS else "equal"),
            "diff_c_pct": (s_c - s_e) / fill * 100.0, "diff_c_R": (s_c - s_e) / risk if risk > 0 else np.nan,
            "diff_r_pct": (s_r - s_e) / fill * 100.0, "diff_r_R": (s_r - s_e) / risk if risk > 0 else np.nan,
            "fill_at_or_below_card_stop": bool(fill <= s_c),
            "hit_e": he, "hit_c": hc, "hit_r": hr, "exit_c": cmp(hc, he), "exit_r": cmp(hr, he)}


def summarise(df: pd.DataFrame) -> dict:
    out = {"n": int(len(df)), "n_fill_at_or_below_card_stop": int(df.fill_at_or_below_card_stop.sum())}
    d = df[~df.fill_at_or_below_card_stop]
    for tag in ("c", "r"):
        out[tag] = {"direction": {k: int(v) for k, v in d[f"dir_{tag}"].value_counts().items()},
                    "abs_diff_pct_median": float(d[f"diff_{tag}_pct"].abs().median()),
                    "abs_diff_pct_p90": float(d[f"diff_{tag}_pct"].abs().quantile(0.9)),
                    "abs_diff_R_median": float(d[f"diff_{tag}_R"].abs().median()),
                    "abs_diff_R_p90": float(d[f"diff_{tag}_R"].abs().quantile(0.9)),
                    "exits": {k: int(v) for k, v in df[f"exit_{tag}"].value_counts().items()},
                    "exits_differ": int((df[f"exit_{tag}"] != "same").sum())}
    return out


def live(path: str) -> tuple[dict, pd.DataFrame]:
    ic = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    raw = pd.read_pickle(path)
    rows = []
    for r in ic["rows"]:
        if r["state"] not in ("FILLED", "EXITED"):
            continue
        f = float(r["fill_price"]); lo = float(r["band_low"]); s_c = float(r["stop"])
        df = raw[r["ticker"]]
        wc = weekly_closes(df.index, df["Close"])
        end = r["exit_date"] if r["state"] == "EXITED" and r.get("exit_date") else ic["as_of"]
        rows.append({"id": r["id"], "state": r["state"], "exit_reason": r.get("exit_reason"),
                     **row(f, max(lo, f * (1 - MAX_RISK)), s_c, wc, r["entry_date"], end)})
    df = pd.DataFrame(rows)
    return {**summarise(df), "as_of": ic["as_of"]}, df


def backtest() -> tuple[dict, pd.DataFrame]:
    from nq.lab import runs as L
    from nq.data.membership import load_membership
    R94, live_, load_dem, corrected = L._engine()
    cut = L.cut_universe(corrected())
    P = R94.prep_weekly_rank(cut, **live_["LIVE_PREP"])
    as_of = max(pd.Timestamp(s["dates"][-1]) for s in P.values())
    events = R94.build_demerger_events(cut, load_dem(), **{**live_["LIVE_PREP"], "as_of": as_of})
    cfg = {"fill_guard": None} if "fill_guard" in L.DEFAULT_CONFIG else {}
    kw = L.engine_kwargs(cfg); kw.pop("start", None); kw.pop("uncapped", None)
    kw.pop("no_fill_at_or_below_stop", None)
    ctx = (R94, kw, P, load_membership(), events, R94.grade_a_entries(P))
    _, _, led, _ = FV.run_book(ctx, start="2017-01-01", uncapped=True, guard=None)
    rows, mism = [], []
    for r in led.itertuples():
        s = P[r.tkr]
        dts = pd.DatetimeIndex(s["dates"]).normalize()
        i = int(dts.searchsorted(pd.Timestamp(r.entry_date).normalize()))
        _, (edays, lo, hi) = FV.window_of(s, i)
        _, s_c = FV.card_of(lo, hi, float(s["c"][edays[0] - 1]))
        f = float(s["o"][i])                              # the fill open, unrounded (the ledger rounds to 2 dp)
        s_e = max(lo, f * (1 - MAX_RISK))
        if abs(s_e - float(r.stop0)) > 0.006 or abs(f - float(r.entry)) > 0.006:
            mism.append({"tkr": r.tkr, "entry_date": str(r.entry_date), "ledger_entry": float(r.entry),
                         "open": f, "ledger_stop0": float(r.stop0), "S_e": s_e})
        wc = weekly_closes(s["dates"], s["c"])
        end = r.exit_date if pd.notna(r.exit_date) else dts[-1]
        rows.append({"tkr": r.tkr, "entry_date": str(pd.Timestamp(r.entry_date).date()), "reason": r.reason,
                     **row(f, s_e, s_c, wc, r.entry_date, end)})
    df = pd.DataFrame(rows)
    return {**summarise(df), "ledger_vs_reconstruction_mismatches": mism}, df


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ls, ldf = live(a.live_ohlcv)
    ldf.to_csv(OUT / "live_calls.csv", index=False)
    bs, bdf = backtest()
    bdf.to_csv(OUT / "backtest_fills_2017_24.csv", index=False)
    res = {"method": "diagnostics/research/2026-12_stop_definition_METHOD.md", "live": ls, "backtest": bs,
           "live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}
    (OUT / "stop_definition.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
