"""BLIND REPLICA — fill versus stop (method: diagnostics/research/2026-12_fill_vs_stop_METHOD.md, 35cd32a).

Written from the METHOD only. The original diagnostic (pipelines/diagnostics/diag_fill_vs_stop_2026_12.py) and its
outputs were NOT read. Engine/data code is imported read-only. R94.backtest is called directly (replay() is NOT
called, so lab_runs.jsonl is not written). Every price series is cut at 2024-06-30 via nq.lab.runs.cut_universe.

Run from repo root:  python diagnostics/research/2026-12_fill_vs_stop/replica/replica.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
for p in (ROOT, ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

CARD_MAX_RISK = 0.10        # _record_stop reads LIVE_DISCIPLINE max_risk_pct = 0.10
NO_CHASE = 0.03             # _buy_guidance NO_CHASE_FRAC
ATR_W = 13


# ------------------------------------------------------------------ zone rule (method §1)
def zone(f: float, entry: float, stop: float, hi: float) -> str:
    top = min(hi, entry * (1.0 + NO_CHASE))
    if f <= stop:
        return "iii"
    if f < entry:
        return "ii"
    if f <= top:
        return "i"
    return "a"


def card_from_band(close_prev: float, lo: float, hi: float, rnd: bool = False) -> tuple[float, float]:
    """Card entry / stop. rnd=False (PRIMARY): exact floats, comparable with the engine's unrounded adjusted
    prices. rnd=True (sensitivity): rounded to 2 dp as the cron prints them."""
    entry = close_prev if lo < close_prev < hi else (lo + hi) / 2.0
    if rnd:
        entry = round(entry, 2)
    stop = max(lo, entry * (1.0 - CARD_MAX_RISK))
    if rnd:
        stop = round(stop, 2)
    return entry, stop


def mean(xs):
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return (float(np.mean(xs)) if xs else None), len(xs)


# ------------------------------------------------------------------ ATR13 (own implementation of the cited definition)
def atr13_prev_week(s: dict) -> dict:
    """{daily idx: weekly TR-ATR(13) as of the end of the ISO week BEFORE the week of that bar}."""
    dts = pd.DatetimeIndex(s["dates"]).normalize()
    iso = dts.isocalendar()
    keys = list(zip(iso["year"].to_numpy(), iso["week"].to_numpy()))
    order = []
    agg = {}
    for j, k in enumerate(keys):
        if k not in agg:
            order.append(k)
            agg[k] = [s["h"][j], s["l"][j], s["c"][j]]
        else:
            agg[k][0] = max(agg[k][0], s["h"][j]); agg[k][1] = min(agg[k][1], s["l"][j]); agg[k][2] = s["c"][j]
    trs = []
    for n, k in enumerate(order):
        h, l, c = agg[k]
        if n == 0:
            tr = float("nan")              # first week has no prior close -> NaN (np.maximum propagates NaN)
        else:
            pc = agg[order[n - 1]][2]
            tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr)
    atr = {}
    for n, k in enumerate(order):
        w = trs[n - ATR_W + 1:n + 1] if n - ATR_W + 1 >= 0 else []
        atr[k] = float(np.mean(w)) if len(w) == ATR_W and all(np.isfinite(w)) else float("nan")
    prev = {order[n]: (atr[order[n - 1]] if n >= 1 else float("nan")) for n in range(len(order))}
    return {j: prev[k] for j, k in enumerate(keys)}


def hybrid(R, f, stop0, atr):
    if R is None or atr is None or not np.isfinite(atr) or not np.isfinite(R):
        return None
    w = f - stop0
    den = max(w, atr)
    if den <= 0:
        return None
    return R * w / den


# ------------------------------------------------------------------ 1. live record
def live_record() -> dict:
    d = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    rows = d["rows"]
    out_rows = []
    for r in rows:
        filled = r["state"] in ("FILLED", "EXITED")
        rec = dict(id=r["id"], state=r["state"], band_low=r["band_low"], band_high=r["band_high"],
                   card_entry=r["card_entry"], card_stop=r["stop"], fill=r.get("fill_price"),
                   stop_gt_band_low=bool(r["stop"] > r["band_low"]),
                   pre_d5_raw_low=bool(r["stop"] == r["band_low"] and r["card_entry"] * (1 - CARD_MAX_RISK) > r["band_low"]))
        if filled:
            f = float(r["fill_price"])
            rec["zone"] = zone(f, r["card_entry"], r["stop"], r["band_high"])
            rec["R"] = r["r_multiple"] if r["state"] == "EXITED" else r["r_now"]
            rec["R_src"] = "r_multiple" if r["state"] == "EXITED" else "r_now"
            rec["stop0_record"] = r.get("stop0")
        out_rows.append(rec)
    fl = [x for x in out_rows if "zone" in x]
    zones = {z: [x for x in fl if x["zone"] == z] for z in ("a", "i", "ii", "iii")}
    return dict(
        as_of=d["as_of"], n_rows=len(rows), n_filled=len(fl),
        zone_counts={z: len(v) for z, v in zones.items()},
        fills_below_card_entry=len(zones["ii"]) + len(zones["iii"]),
        fills_at_or_below_card_stop=len(zones["iii"]),
        calls_stop_gt_band_low_all=sum(x["stop_gt_band_low"] for x in out_rows),
        calls_stop_gt_band_low_filled=sum(x["stop_gt_band_low"] for x in fl),
        calls_pre_d5_raw_low_all=sum(x["pre_d5_raw_low"] for x in out_rows),
        calls_pre_d5_raw_low_filled=sum(x["pre_d5_raw_low"] for x in fl),
        mean_R_by_zone={z: dict(zip(("mean", "n"), mean([x["R"] for x in v]))) for z, v in zones.items()},
        hybrid="SKIPPED: live ATR13 needs bars from 2026 (inside/after the sealed 2024H2+ slice window); not read",
        rows=out_rows)


# ------------------------------------------------------------------ 2-4. backtest
def load():
    import run_bhanushali_weekly_rank as R94
    from run_bhanushali_cron import LIVE_DISCIPLINE, LIVE_EXIT, LIVE_PREP, LIVE_STALENESS, load_demerger_rows
    from run_bhanushali_path1 import corrected_universe
    from nq.data.membership import load_membership
    from nq.lab.runs import cut_universe, assert_within_cut, CUT
    cut = cut_universe(corrected_universe())
    last = assert_within_cut(cut, CUT)
    P = R94.prep_weekly_rank(cut, **LIVE_PREP)
    as_of = max(pd.Timestamp(s["dates"][-1]) for s in P.values())
    events = R94.build_demerger_events(cut, load_demerger_rows(), **{**LIVE_PREP, "as_of": as_of})
    mem = load_membership()
    a = R94.grade_a_entries(P)
    base_kw = {**LIVE_DISCIPLINE, **LIVE_EXIT, **LIVE_STALENESS}
    return R94, P, events, mem, a, base_kw, str(last.date())


def window_of(s: dict, i: int):
    """The entry_win entry whose days contain daily index i -> (key, days, lo, hi)."""
    hits = [(k, w) for k, w in s["entry_win"].items() if i in w[0]]
    assert len(hits) <= 1, "overlapping windows"
    if not hits:
        return None
    k, w = hits[0]
    return k, w[0], float(w[1]), float(w[2])


class G1:
    """Refuse a fill when today's open <= the reconstructed card stop. Records refused (ticker, window)."""

    def __init__(self, rnd: bool = False):
        self.rnd = rnd
        self.refused = set()
        self.attempts = 0

    def reason(self, t, d, s, i):
        w = window_of(s, i)
        if w is None:
            return None
        k, days, lo, hi = w
        entry, stop = card_from_band(float(s["c"][k - 1]), lo, hi, self.rnd)
        if float(s["o"][i]) <= stop:
            self.attempts += 1
            self.refused.add((t, int(k)))
            return f"G1 open {float(s['o'][i]):.2f} <= card stop {stop:.2f}"
        return None


def run(R94, P, events, mem, a, base_kw, start, uncapped, guard=None):
    t0 = time.time()
    ledger = []
    out = R94.backtest(P, mem, ledger=ledger, a_grade=a, **base_kw, start=start, uncapped=uncapped,
                       demerger_events=events, pretrade_refusal=guard)
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[nav.index >= pd.Timestamp(start)]
    r = nav.pct_change().dropna()
    stats = dict(cagr=float(out["cagr"]), sharpe=float(r.mean() / r.std() * np.sqrt(252)),
                 maxdd=float((nav / nav.cummax() - 1).min()), n_trades=len(ledger),
                 seconds=round(time.time() - t0, 1))
    return stats, ledger


def classify(P, ledger, atr_cache):
    rows = []
    for rec in ledger:
        t = rec["tkr"]; s = P[t]
        dts = pd.DatetimeIndex(s["dates"]).normalize()
        i = int(dts.get_loc(pd.Timestamp(rec["entry_date"]).normalize()))
        w = window_of(s, i)
        assert w is not None, (t, rec["entry_date"])
        k, days, lo, hi = w
        entry, stop = card_from_band(float(s["c"][k - 1]), lo, hi)                 # exact
        e_r, st_r = card_from_band(float(s["c"][k - 1]), lo, hi, rnd=True)        # printed-card rounding
        fx = float(s["o"][i])                                                      # exact fill (the open)
        f = float(rec["entry"])                                                    # ledger fill, 2 dp
        if t not in atr_cache:
            atr_cache[t] = atr13_prev_week(s)
        atr = atr_cache[t].get(i)
        R = float(rec["R"])
        rows.append(dict(tkr=t, entry_date=str(pd.Timestamp(rec["entry_date"]).date()), fill=f,
                         fill_exact_open=float(s["o"][i]), band_low=lo, band_high=hi,
                         signal_close=float(s["c"][k - 1]), card_entry=entry, card_stop=stop,
                         card_entry_r2=e_r, card_stop_r2=st_r,
                         stop0=float(rec["stop0"]), zone=zone(fx, entry, stop, hi),
                         zone_rounded=zone(f, e_r, st_r, round(hi, 2)),
                         stop_gt_band_low=bool(stop > lo),
                         stop_gt_band_low_rounded=bool(st_r > round(lo, 2)),
                         stop_gt_band_low_mixed=bool(st_r > lo), R=R, atr13=atr,
                         hybrid_R=hybrid(R, f, float(rec["stop0"]), atr), reason=rec.get("reason")))
    zs = {z: [x for x in rows if x["zone"] == z] for z in ("a", "i", "ii", "iii")}
    return dict(
        n_fills=len(rows), zone_counts={z: len(v) for z, v in zs.items()},
        zone_counts_rounded_2dp={z: sum(1 for x in rows if x["zone_rounded"] == z) for z in zs},
        fills_with_card_stop_gt_band_low_rounded_2dp=sum(x["stop_gt_band_low_rounded"] for x in rows),
        fills_with_card_stop_gt_band_low_MIXED_rounded_stop_vs_raw_low=sum(x["stop_gt_band_low_mixed"] for x in rows),
        fills_below_card_entry=len(zs["ii"]) + len(zs["iii"]),
        fills_at_or_below_card_stop=len(zs["iii"]),
        fills_with_card_stop_gt_band_low=sum(x["stop_gt_band_low"] for x in rows),
        mean_R_by_zone={z: dict(zip(("mean", "n"), mean([x["R"] for x in v]))) for z, v in zs.items()},
        mean_hybrid_R_by_zone={z: dict(zip(("mean", "n"), mean([x["hybrid_R"] for x in v]))) for z, v in zs.items()},
        zone_iii_rows=zs["iii"], rows=rows)


def main():
    res = {"method": "diagnostics/research/2026-12_fill_vs_stop_METHOD.md @35cd32a", "live": live_record()}
    R94, P, events, mem, a, base_kw, last = load()
    res["last_bar"] = last
    res["engine_kwargs"] = {k: (v if isinstance(v, (int, float, str, bool, type(None))) else repr(v))
                            for k, v in base_kw.items()}
    atr_cache = {}
    start = "2019-01-01"
    s0, l0 = run(R94, P, events, mem, a, base_kw, start, uncapped=False)
    res["capped_2019_G0"] = {"stats": s0, **classify(P, l0, atr_cache)}
    print("G0", s0, flush=True)
    su, lu = run(R94, P, events, mem, a, base_kw, start, uncapped=True)
    res["uncapped_2019"] = {"stats": {"n_trades": su["n_trades"]}, **classify(P, lu, atr_cache)}
    print("uncapped", su["n_trades"], flush=True)
    g = G1()
    s1, l1 = run(R94, P, events, mem, a, base_kw, start, uncapped=False, guard=g)
    k0 = {(r["tkr"], str(pd.Timestamp(r["entry_date"]).date())) for r in l0}
    k1 = {(r["tkr"], str(pd.Timestamp(r["entry_date"]).date())) for r in l1}
    res["capped_2019_G1"] = {"stats": s1, "refused_fill_windows": len(g.refused),
                             "refused_attempt_sessions": g.attempts,
                             "refused": sorted([f"{t}:{str(pd.Timestamp(P[t]['dates'][k]).date())}" for t, k in g.refused]),
                             "trades_only_in_G0": sorted(map(list, k0 - k1)),
                             "trades_only_in_G1": sorted(map(list, k1 - k0))}
    print("G1", s1, len(g.refused), flush=True)
    gr = G1(rnd=True)
    s1r, _ = run(R94, P, events, mem, a, base_kw, start, uncapped=False, guard=gr)
    res["capped_2019_G1_rounded_card"] = {"stats": s1r, "refused_fill_windows": len(gr.refused),
                                          "refused_attempt_sessions": gr.attempts}
    print("G1r", s1r, len(gr.refused), flush=True)
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
