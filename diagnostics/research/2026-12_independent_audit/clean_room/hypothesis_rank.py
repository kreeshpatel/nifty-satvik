"""DIAGNOSTIC ONLY (not the clean-room implementation): which reading of 'Grade A = top 5' reproduces
the engine's weekly trade sets? Uses clean-room signals/fills and the ENGINE's ledger for held status.
H_sig  : spec reading -- top 5 SIGNALS by CRS; of those, trade the ones that fill, are members, not held.
H_trade: top 5 is applied to TRADES -- walk signals by CRS, skip held / unfilled / non-member, take 5.
Fill semantics tested both ways: ext cap kills the trade (clean room) vs ext cap skips the day.
"""
import os, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
import swing_clean_room as cr, compare as C, diagnose as G

def find_fill_perday(d, w, k, cap):
    s = w.loc[k]; ke = cr.next_iso_week(k)
    iso = d.index.isocalendar()
    days = d[(iso.year.values.astype(int)*100 + iso.week.values.astype(int)) == ke]
    for dt, r in days.iterrows():
        if s["low"] <= r["open"] <= s["high"] and r["open"] <= s["wsma"]*(1+cap):
            return dt, float(r["open"])
    return None, None

amap,_ = cr.load_alias_groups(); mem = cr.load_membership("v2", amap); log = {}
daily, cal = cr.load_daily(set(mem), amap, log); n50 = cr.load_n50()
feats = {c: cr.weekly_features(d, n50) for c, d in daily.items() if len(d) >= cr.MIN_BARS}
S = pd.DataFrame([(k, c, float(r["crs_dist"])) for c, w in feats.items() for k, r in w[w["signal"]].iterrows()],
                 columns=["wk","canon","crs"]).sort_values(["wk","crs","canon"], ascending=[True,False,True])
e = C.prep_engine(amap)
e = e[(e.entry_date >= C.W0) & (e.entry_date <= C.W1)]
e["ewk"] = e["entry_date"].map(lambda d: G.wk_of(d))
eng_sets = e.groupby("ewk")["canon"].apply(set).to_dict()
eall = C.prep_engine(amap)
res = {}
for perday in [True]:
    for hyp in ["H_sig", "H_heldfree", "H_memfree", "H_held_memfree"]:
        tp = fp = fn = 0
        for sw, g in S.groupby("wk"):
            ke = cr.next_iso_week(sw)
            if ke not in eng_sets and not ((g.shape[0] > 0) and (C.W0 <= feats[g.iloc[0].canon].loc[sw, "wend"] <= C.W1)):
                continue
            wend = feats[g.iloc[0].canon].loc[sw, "wend"]
            if not (C.W0 - pd.Timedelta(days=7) <= wend <= C.W1):
                continue
            pred = set(); n = 0
            for i, r in enumerate(g.itertuples()):
                c = r.canon
                held = ((eall.canon == c) & (eall.entry_date <= wend) & (eall.exit_date > wend)).any()
                memb = cr.is_member(mem, c, wend)
                free = (held and hyp in ("H_heldfree", "H_held_memfree")) or (not memb and hyp in ("H_memfree", "H_held_memfree"))
                if free:
                    continue          # does not consume a top-5 slot
                n += 1
                if n > 5: break
                fd, ent = find_fill_perday(daily[c], feats[c], sw, 0.20)
                if held or fd is None or not cr.is_member(mem, c, fd):
                    continue
                pred.add(c)
            act = eng_sets.get(ke, set())
            tp += len(pred & act); fp += len(pred - act); fn += len(act - pred)
        res[(perday, hyp)] = (tp, fp, fn, round(tp/(tp+fp+fn), 3))
        print("ext_cap per-day" if perday else "ext_cap kills", hyp, "tp,fp,fn,jaccard =", res[(perday, hyp)], flush=True)
