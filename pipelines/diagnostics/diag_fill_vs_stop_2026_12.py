"""MEASUREMENT: fill versus stop (method: diagnostics/research/2026-12_fill_vs_stop_METHOD.md, committed 35cd32a).

Live issued-calls fills and live-config backtest fills, classified against the card entry, the card stop and the
signal-week band low; per-zone mean and hybrid R; the book with and without a no-fill-at-or-below-the-stop guard (G1)
and a +0.5 x weekly ATR13 sensitivity (G2). Cut universe only (<= 2024-06-30); the lab run ledger is not written; no
trial counter moves.

    python pipelines/diagnostics/diag_fill_vs_stop_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

import diag_sizing_cluster_2026_12 as Z  # noqa: E402  (weekly_atr13, the #244 definition)

OUT = ROOT / "diagnostics" / "research" / "2026-12_fill_vs_stop"
MAX_RISK = 0.10
NO_CHASE = 0.03
ZONES = ("a_above_zone", "i_in_zone", "ii_stop_to_entry", "iii_at_or_below_stop")


def zone(f: float, entry: float, stop: float, hi: float) -> str:
    top = min(hi, entry * (1.0 + NO_CHASE))
    if f <= stop:
        return "iii_at_or_below_stop"
    if f < entry:
        return "ii_stop_to_entry"
    if f <= top:
        return "i_in_zone"
    return "a_above_zone"


def card_of(lo: float, hi: float, close_sig: float) -> tuple[float, float]:
    entry = close_sig if lo < close_sig < hi else (lo + hi) / 2.0
    return entry, max(lo, entry * (1.0 - MAX_RISK))


def summarise(df: pd.DataFrame, r_col: str = "R") -> dict:
    out = {"n": int(len(df)),
           "below_card_entry": int(df.zone.isin(["ii_stop_to_entry", "iii_at_or_below_stop"]).sum()),
           "at_or_below_card_stop": int((df.zone == "iii_at_or_below_stop").sum()),
           "stop_above_band_low": int((df.card_stop > df.band_low + 1e-9).sum()),
           "by_zone": {}}
    for z in ZONES:
        g = df[df.zone == z]
        out["by_zone"][z] = {"n": int(len(g)),
                             "mean_R": float(g[r_col].mean()) if len(g) else None,
                             "mean_hybrid_R": float(g.hybrid_R.mean()) if len(g) and g.hybrid_R.notna().any() else None}
    return out


# ── live ───────────────────────────────────────────────────────────────────────────────────────────────
def live(ohlcv_path: str) -> tuple[dict, pd.DataFrame]:
    ic = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    raw = pd.read_pickle(ohlcv_path)
    rows = []
    for r in ic["rows"]:
        lo, hi, st, ce = r["band_low"], r["band_high"], r["stop"], r["card_entry"]
        rec = {"id": r["id"], "ticker": r["ticker"], "state": r["state"], "issued_date": r["issued_date"],
               "band_low": lo, "band_high": hi, "card_entry": ce, "card_stop": st,
               "stop_gt_band_low": bool(st is not None and lo is not None and st > lo + 1e-9),
               "fill": r.get("fill_price"), "entry_date": r.get("entry_date"), "stop0_record": r.get("stop0"),
               "zone": None, "R": None, "hybrid_R": None, "exit_reason": r.get("exit_reason")}
        if r["state"] in ("FILLED", "EXITED") and r.get("fill_price") is not None:
            f = float(r["fill_price"])
            rec["zone"] = zone(f, float(ce), float(st), float(hi))
            R = r["r_multiple"] if r["state"] == "EXITED" else r.get("r_now")
            rec["R"] = None if R is None else float(R)
            # engine stop for this fill (the record's ledger R uses it): max(lo, f x 0.9)
            rec["engine_stop"] = max(float(lo), f * (1.0 - MAX_RISK))
            df = raw.get(r["ticker"])
            atr = None
            if df is not None and len(df):
                d = df.copy(); d.index = pd.DatetimeIndex(d.index).normalize()
                d = d[~d.index.duplicated(keep="last")].sort_index()
                s = {"dates": d.index, "h": d["High"].to_numpy(float), "l": d["Low"].to_numpy(float),
                     "c": d["Close"].to_numpy(float)}
                a = Z.weekly_atr13(s)
                i = int(d.index.searchsorted(pd.Timestamp(r["entry_date"])))
                atr = float(a[i]) if i < len(a) and a[i] == a[i] else None
            rps = f - rec["engine_stop"]
            u = max(rps, atr or 0.0)
            rec["atr13"] = atr
            rec["hybrid_R"] = rec["R"] * rps / u if rec["R"] is not None and u > 0 else None
        rows.append(rec)
    df = pd.DataFrame(rows)
    filled = df[df.zone.notna()].copy()
    filled["R"] = filled["R"].astype(float)
    filled["hybrid_R"] = pd.to_numeric(filled["hybrid_R"])
    s = summarise(filled)
    s["stop_above_band_low_all_rows"] = int(df.stop_gt_band_low.sum())
    s["n_rows"] = int(len(df))
    s["as_of"] = ic["as_of"]
    s["fills_below_entry_list"] = filled[filled.zone.isin(["ii_stop_to_entry", "iii_at_or_below_stop"])][
        ["id", "fill", "card_entry", "card_stop", "band_low", "zone", "R"]].to_dict("records")
    return s, df


# ── backtest ───────────────────────────────────────────────────────────────────────────────────────────
class Guard:
    """pretrade_refusal hook: refuse an in-range fill whose open <= card stop (+ k x weekly ATR13)."""

    def __init__(self, k_atr: float | None, atr13: dict):
        self.k, self.atr13, self.refused = k_atr, atr13, set()

    def reason(self, t, d, s, i):
        w = window_of(s, i)
        if w is None:
            return None
        k0, (edays, lo, hi) = w
        entry, cstop = card_of(lo, hi, float(s["c"][edays[0] - 1]))
        thr = cstop
        if self.k is not None:
            a = self.atr13[t][i]
            if a == a:
                thr = cstop + self.k * a
            opn = float(s["o"][i])
            hit = opn < thr
        else:
            hit = float(s["o"][i]) <= thr
        if hit:
            self.refused.add((t, k0))
            return "Not filled: open at or below stop"
        return None


def window_of(s, i):
    for k0, v in s["entry_win"].items():
        if i in v[0]:
            return k0, (v[0], float(v[1]), float(v[2]))
    return None


def classify_ledger(led: pd.DataFrame, P: dict, atr13: dict) -> pd.DataFrame:
    rows = []
    for r in led.itertuples():
        s = P[r.tkr]
        dts = pd.DatetimeIndex(s["dates"]).normalize()
        i = int(dts.searchsorted(pd.Timestamp(r.entry_date).normalize()))
        w = window_of(s, i)
        if w is None:
            rows.append({"tkr": r.tkr, "entry_date": r.entry_date, "zone": None}); continue
        _, (edays, lo, hi) = w
        ce, cs = card_of(lo, hi, float(s["c"][edays[0] - 1]))
        f = float(s["o"][i])
        a = atr13[r.tkr][i]
        rps = float(r.entry) - float(r.stop0)
        u = max(rps, a if a == a else 0.0)
        rows.append({"tkr": r.tkr, "entry_date": r.entry_date, "fill_open": f, "entry": float(r.entry),
                     "stop0": float(r.stop0), "band_low": lo, "band_high": hi, "card_entry": ce, "card_stop": cs,
                     "zone": zone(f, ce, cs, hi), "R": float(r.R), "hybrid_R": float(r.R) * rps / u if u > 0 else None,
                     "atr13": a, "reason": r.reason})
    return pd.DataFrame(rows)


def run_book(ctx, *, start: str, uncapped: bool, guard: Guard | None):
    R94, kw, P, mem, events, a_grade = ctx
    led, plog = [], []
    out = R94.backtest(P, mem, ledger=led, a_grade=a_grade, **{**kw, "start": start, "uncapped": uncapped},
                       demerger_events=events, position_log=plog, pretrade_refusal=guard)
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[nav.index >= pd.Timestamp(start)]
    return out, nav, pd.DataFrame(led), pd.DataFrame(plog)


def after_tax(nav: pd.Series, led: pd.DataFrame, pl: pd.DataFrame) -> float:
    """RP-04 D4 exactly: trades from ledger + position log, trade_after_tax(nav, tr, 2.0, 'full', 0.0) (base branch)."""
    import explore_rp04_after_tax_2026_12 as RP4
    pl = pl.copy(); pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    qty = []
    for r in led.itertuples():
        x = pl[(pl.tkr == r.tkr) & (pl.date < pd.Timestamp(r.exit_date))]
        qty.append(float(x.shares.iloc[-1]) if len(x) else np.nan)
    tr = pd.DataFrame({"ticker": led.tkr, "entry_date": pd.to_datetime(led.entry_date),
                       "exit_date": pd.to_datetime(led.exit_date), "pnl": led.net_pnl, "qty": qty, "exit": led.exit_px})
    tr = tr[tr.exit_date.notna()]
    return float(RP4.trade_after_tax(nav, tr, 2.0, "full", 0.0)["cagr"])


def stats(out, nav) -> dict:
    r = nav.pct_change().dropna()
    return {"cagr": float(out["cagr"]), "sharpe": float(r.mean() / r.std() * np.sqrt(252)),
            "maxdd": float((nav / nav.cummax() - 1).min()), "first": str(nav.index[0].date()),
            "last": str(nav.index[-1].date())}


def backtest_part() -> dict:
    from nq.lab import runs as L
    from nq.data.membership import load_membership
    R94, live, load_dem, corrected = L._engine()
    cut = L.cut_universe(corrected())
    last = L.assert_within_cut(cut)
    P = R94.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max(pd.Timestamp(s["dates"][-1]) for s in P.values())
    events = R94.build_demerger_events(cut, load_dem(), **{**live["LIVE_PREP"], "as_of": as_of})
    mem = load_membership()
    kw = L.engine_kwargs({})
    kw.pop("start", None); kw.pop("uncapped", None)
    ctx = (R94, kw, P, mem, events, R94.grade_a_entries(P))
    atr13 = {t: Z.weekly_atr13(s) for t, s in P.items()}
    res = {"last_bar": str(last.date()), "engine_kwargs": {k: (v if isinstance(v, (int, float, str, bool, type(None)))
                                                               else str(v)) for k, v in kw.items()}}
    for label, start in (("2019_24", "2019-01-01"), ("full_2017_24", "2017-01-01")):
        blk = {}
        for uc in (False, True):
            t0 = time.time()
            out, nav, led, pl = run_book(ctx, start=start, uncapped=uc, guard=None)
            cl = classify_ledger(led, P, atr13)
            name = "uncapped" if uc else "capped"
            OUT.mkdir(parents=True, exist_ok=True)
            cl.to_csv(OUT / f"fills_{label}_{name}.csv", index=False)
            b = {"zones": summarise(cl[cl.zone.notna()]), "n_unclassified": int(cl.zone.isna().sum())}
            if not uc:
                b["G0"] = {**stats(out, nav), "after_tax_cagr": after_tax(nav, led, pl), "n_trades": int(len(led))}
                for gname, k in (("G1", None), ("G2", 0.5)):
                    g = Guard(k, atr13)
                    o2, n2, l2, p2 = run_book(ctx, start=start, uncapped=False, guard=g)
                    key = lambda d: set(zip(d.tkr, pd.to_datetime(d.entry_date)))
                    b[gname] = {**stats(o2, n2), "after_tax_cagr": after_tax(n2, l2, p2), "n_trades": int(len(l2)),
                                "refused_windows": len(g.refused),
                                "trades_removed": sorted(f"{t}:{d.date()}" for t, d in key(led) - key(l2)),
                                "trades_added": sorted(f"{t}:{d.date()}" for t, d in key(l2) - key(led))}
            blk[name] = b
            print(label, name, round(time.time() - t0), flush=True)
        res[label] = blk
    return res


def uncapped_guard_diff() -> dict:
    """ADDED AFTER FIRST LOOK (2026-12-03): the capped-book G1 CAGR moved in opposite directions on the two windows
    (path dependence: one refusal reshuffles who gets the cash). The uncapped ledger has no cash interaction, so its
    G0-vs-G1 diff isolates the refused trades themselves. Counts toward nothing (measurement, no trial)."""
    from nq.lab import runs as L
    from nq.data.membership import load_membership
    R94, live, load_dem, corrected = L._engine()
    cut = L.cut_universe(corrected())
    P = R94.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max(pd.Timestamp(s["dates"][-1]) for s in P.values())
    events = R94.build_demerger_events(cut, load_dem(), **{**live["LIVE_PREP"], "as_of": as_of})
    kw = L.engine_kwargs({}); kw.pop("start", None); kw.pop("uncapped", None)
    ctx = (R94, kw, P, load_membership(), events, R94.grade_a_entries(P))
    atr13 = {t: Z.weekly_atr13(s) for t, s in P.items()}
    res = {}
    for label, start in (("2019_24", "2019-01-01"), ("full_2017_24", "2017-01-01")):
        _, _, l0, _ = run_book(ctx, start=start, uncapped=True, guard=None)
        g = Guard(None, atr13)
        _, _, l1, _ = run_book(ctx, start=start, uncapped=True, guard=g)
        k = lambda d: {(t, str(pd.Timestamp(e).date())): float(r) for t, e, r in zip(d.tkr, d.entry_date, d.R)}
        a0, a1 = k(l0), k(l1)
        rm = sorted(set(a0) - set(a1)); add = sorted(set(a1) - set(a0))
        changed = sorted(x for x in set(a0) & set(a1) if abs(a0[x] - a1[x]) > 1e-9)
        res[label] = {"n_G0": len(a0), "n_G1": len(a1), "refused_windows": len(g.refused),
                      "removed": [{"trade": f"{t}:{d}", "R": a0[(t, d)]} for t, d in rm],
                      "added_later_in_window": [{"trade": f"{t}:{d}", "R": a1[(t, d)]} for t, d in add],
                      "changed": changed,
                      "sum_R_removed": sum(a0[x] for x in rm), "sum_R_added": sum(a1[x] for x in add)}
        print(label, json.dumps(res[label], default=str), flush=True)
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=False)
    ap.add_argument("--uncapped-guard-diff", action="store_true")
    a = ap.parse_args()
    if a.uncapped_guard_diff:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "uncapped_g1_diff.json").write_text(json.dumps(uncapped_guard_diff(), indent=1, default=str) + "\n",
                                                   encoding="utf-8")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    lv, ldf = live(a.live_ohlcv)
    ldf.to_csv(OUT / "live_calls.csv", index=False)
    bt = backtest_part()
    res = {"method": "diagnostics/research/2026-12_fill_vs_stop_METHOD.md", "live": lv, "backtest": bt,
           "inputs": {"live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}}
    (OUT / "fill_vs_stop.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"live": {k: v for k, v in lv.items() if k != "fills_below_entry_list"}}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
