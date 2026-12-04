"""Classify every mismatch between the clean-room P2_disc_A ledger and the engine ledger.

For each engine-only trade: walk the clean-room pipeline for that name/signal week and report the
first stage at which the clean room diverges (no data / no weekly bar / which of the 5 conditions
failed / signal but not top-5 / no in-range open / ext cap / membership / name busy).
For each clean-only trade: report whether the engine has ANY trade in that name in the window, whether
the engine has a trade with the same signal week, and whether the engine's ledger shows the name busy.
For each matched pair that differs: classify exit differences.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swing_clean_room as cr  # noqa: E402
import compare as C  # noqa: E402

OUT = Path(__file__).resolve().parent


def wk_of(d):
    i = pd.Timestamp(d).isocalendar()
    return i[0] * 100 + i[1]


def main(tag=None):
    src = os.environ.get("CLEANROOM_SOURCE", "bhav")
    tag = tag or f"P2_disc_A_v2_{src}"
    amap, _ = cr.load_alias_groups()
    mem = cr.load_membership("v2", amap)
    log = {}
    daily, cal = (cr.load_daily_vendor(set(mem), amap, log) if src == "vendor"
                  else cr.load_daily(set(mem), amap, log))
    n50w = cr.load_n50()
    feats = {c: cr.weekly_features(d, n50w) for c, d in daily.items() if len(d) >= cr.MIN_BARS}
    # all signals + ranks (identical to build_trades)
    sigs = [(k, c, float(r["crs_dist"])) for c, w in feats.items() for k, r in w[w["signal"]].iterrows()]
    S = pd.DataFrame(sigs, columns=["wk", "canon", "crs_dist"])
    S = S.sort_values(["wk", "crs_dist", "canon"], ascending=[True, False, True])
    S["rank"] = S.groupby("wk").cumcount() + 1
    sig_idx = {(r.canon, r.wk): r for r in S.itertuples()}

    e = C.prep_engine(amap)
    mine = pd.read_csv(OUT / f"trades_{tag}.csv")
    mine["entry_date"] = pd.to_datetime(mine["entry_date"])
    mine["exit_date"] = pd.to_datetime(mine["exit_date"])
    D = pd.read_csv(OUT / f"mismatches_raw_{src}.csv")
    D["entry_date"] = pd.to_datetime(D["entry_date"])

    rows = []
    for _, r in D.iterrows():
        c = r["canon"]
        if r["side"] == "engine_only":
            er = e[(e.canon == c) & (e.entry_date == r["entry_date"])].iloc[0]
            sw = wk_of(pd.Timestamp(er["signal_week"]))
            detail, cause = "", ""
            if c not in daily:
                cause, detail = "data difference", "name absent from clean-room universe/data"
            elif c not in feats:
                cause, detail = "data difference", f"fewer than {cr.MIN_BARS} bhavcopy bars"
            else:
                w = feats[c]
                if sw not in w.index:
                    cause, detail = "data difference", "no weekly bar for engine's signal week"
                else:
                    x = w.loc[sw]
                    conds = {
                        "slope": x["slope"] >= cr.SLOPE_MIN,
                        "above": x["close"] > x["wsma"],
                        "touch": x["low"] <= x["wsma"] * 1.07,
                        "green": (x["close"] > x["open"]) and (x["close"] - x["low"]) >= 0.5 * (x["high"] - x["low"]),
                        "crs": x["rs"] > x["rs_sma"],
                    }
                    failed = [k for k, v in conds.items() if not v]
                    if failed:
                        vals = dict(slope=round(x["slope"], 4), close=round(x["close"], 2),
                                    wsma=round(x["wsma"], 2), low=round(x["low"], 2),
                                    open=round(x["open"], 2), high=round(x["high"], 2),
                                    crs=round(x["crs_dist"], 4))
                        cause = "no clean-room signal"
                        detail = f"failed {failed} {vals}"
                    else:
                        s = sig_idx.get((c, sw))
                        if s is None:
                            cause, detail = "?", "conditions pass but no signal row"
                        elif s.rank > 5:
                            top = S[S.wk == sw].head(6)[["canon", "crs_dist"]].values.tolist()
                            cause = "grade/rank difference"
                            detail = f"clean rank {s.rank} crs {s.crs_dist:.4f}; engine crs {er['crs_rank']}; week top: {top}"
                        else:
                            fd, ent = cr.find_fill(daily[c], w, sw, 0.20)
                            if fd is None:
                                cause, detail = "fill difference", f"clean: {ent}"
                            elif pd.Timestamp(fd) != r["entry_date"]:
                                cause, detail = "fill difference", f"clean fill {fd.date()} vs engine {r['entry_date'].date()}"
                            elif not cr.is_member(mem, c, fd):
                                cause, detail = "membership", "not a v2 member on fill day"
                            else:
                                prev = mine[(mine.canon == c) & (mine.entry_date < fd)]
                                prev = prev[prev.exit_date >= fd]
                                if len(prev):
                                    p = prev.iloc[-1]
                                    cause = "name busy (cascade)"
                                    detail = (f"clean holds {c} from {p.entry_date.date()} to {p.exit_date.date()} "
                                              f"({p.reason})")
                                else:
                                    cause, detail = "?", "should have traded"
            rows.append(dict(side="engine_only", canon=c, entry_date=r["entry_date"].date(),
                             grade_e=r["grade_e"], cause=cause, detail=detail,
                             R_e=r["R_e"], reason_e=r["reason_e"]))
        elif r["side"] == "clean_only":
            mr = mine[(mine.canon == c) & (mine.entry_date == r["entry_date"])].iloc[0]
            sw = wk_of(pd.Timestamp(mr["signal_week_end"]))
            ec = e[e.canon == c]
            same_wk = ec[ec["signal_week"].map(lambda s: wk_of(pd.Timestamp(s))) == sw]
            busy = ec[(ec.entry_date < r["entry_date"]) & (ec.exit_date >= r["entry_date"])]
            n_eng_all = len(e[e.canon == c])
            if len(same_wk):
                cause = "fill difference"
                detail = f"engine same signal week, entry {same_wk.iloc[0]['entry_date'].date()}"
            elif len(busy):
                b = busy.iloc[-1]
                cause = "name busy (cascade)"
                detail = f"engine holds {c} {b['entry_date'].date()}..{b['exit_date'].date()} ({b['reason']})"
            elif n_eng_all == 0:
                cause = "data difference"
                detail = "engine has NO trade in this name 2017-2024H1 (absent from engine universe?)"
            else:
                # engine had other trades in the name; was the signal week ranked / graded differently?
                s = sig_idx.get((c, sw))
                top = S[S.wk == sw].head(6)[["canon", "crs_dist"]].values.tolist()
                eng_wk = e[e["signal_week"].map(lambda s: wk_of(pd.Timestamp(s))) == sw]
                cause = "grade/rank difference"
                detail = (f"clean rank {s.rank if s is not None else '?'}; engine trades that week: "
                          f"{eng_wk[['canon', 'grade', 'crs_rank']].values.tolist()}; clean top: {top}")
            rows.append(dict(side="clean_only", canon=c, entry_date=r["entry_date"].date(),
                             grade_c=mr["grade"], cause=cause, detail=detail,
                             R_c=mr["R"], reason_c=mr["reason"]))
        else:
            if r["identical"]:
                continue
            f = str(r["diff_fields"])
            if f in ("R",):
                cause = "half-fill convention / dividends"
                detail = f"R {r['R_c']:.3f} vs {r['R_e']:.3f}"
            elif "risk_pct" in f and "exit" not in f:
                cause = "data difference"
                detail = f"risk {r['risk_pct_c']:.4f} vs {r['risk_pct_e']:.4f}"
            else:
                cause = "exit difference"
                detail = (f"clean {r['exit_date_c']} {r['reason_c']} R {r['R_c']:.2f} | engine "
                          f"{r['exit_date_e']} {r['reason_e']} R {r['R_e']:.2f}")
            rows.append(dict(side="both", canon=c, entry_date=r["entry_date"].date(), cause=cause,
                             detail=detail, diff_fields=f, R_c=r["R_c"], R_e=r["R_e"],
                             reason_c=r["reason_c"], reason_e=r["reason_e"],
                             exit_date_c=r["exit_date_c"], exit_date_e=r["exit_date_e"],
                             legs_c=r["legs_c"]))
    out = pd.DataFrame(rows)
    out.to_csv(OUT / f"diagnosis_{src}.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 200)
    print(out.groupby(["side", "cause"]).size())
    return out, daily, feats, S, e, mine


if __name__ == "__main__":
    main()
