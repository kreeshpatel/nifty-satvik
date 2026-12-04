"""Post-process: relabel vendor-run rows whose bhav-era labels do not apply; merge both runs; summary json."""
import json
import pandas as pd
import compare as C, swing_clean_room as cr

b = pd.read_csv("mismatches_bhav.csv")
v = pd.read_csv("mismatches_vendor.csv")
m = v["diagnostic_detail"].astype(str).str.contains("name absent from clean-room universe")
v.loc[m, "cause_bucket"] = "data difference"
v.loc[m, "mechanism"] = ("universe: name not in data/ohlcv.pkl (survivor-only pin, 710 names); engine ledger "
                         "evidently ran on the corrected universe (pin + ohlcv_backfill.pkl). Clean room was told to "
                         "read ohlcv.pkl only")
r = (v.side == "clean_only") & v["mechanism"].astype(str).str.startswith("different weekly signal pool")
v.loc[r, "mechanism"] = ("universe (inferred): same prices, but the engine's weekly top-5 drops this clean-room "
                         "rank-4/5 name; consistent with extra signals from backfill names absent from ohlcv.pkl")
M = pd.concat([b, v], ignore_index=True)


def rule_of(s):
    s = str(s)
    for k in ["A19", "A15", "A16", "A10b"]:
        if s.startswith(k):
            return k
    return ""


M["spec_rule"] = M["mechanism"].map(rule_of)
READINGS = {
    "A19": ("half sold at the next Monday open after a weekly close >= entry+2R (REPRODUCE 3.6, RULES_SPEC 5)",
            "half booked at exactly entry+2R (engine; STRATEGY 6 'when price reaches entry+2R')"),
    "A15": ("first in-range open over the 20% ext cap kills the trade (RULES_SPEC 3 'skip the trade entirely')",
            "over-cap day is skipped, a later in-range open under the cap fills (engine)"),
    "A16": ("blow-off / wk20 armed on MFE from intraweek highs; 'new high' vs prior daily highs since entry (clean room)",
            "engine arms later / less often; consistent with close-based MFE or a different new-high reference"),
    "A10b": ("52-week backstop = first weekly close >= 364 calendar days after the fill (clean room)",
             "engine exits one week earlier (counts the entry week as week 1)"),
}
M["reading_clean"] = M["spec_rule"].map(lambda k: READINGS.get(k, ("", ""))[0])
M["reading_engine"] = M["spec_rule"].map(lambda k: READINGS.get(k, ("", ""))[1])
M.to_csv("mismatches.csv", index=False)

S = json.load(open("comparison_summary_raw.json"))
amap, _ = cr.load_alias_groups()
e = C.prep_engine(amap)
ew = e[(e.entry_date >= C.W0) & (e.entry_date <= C.W1)]
extra = {}
for src in ["bhav", "vendor"]:
    t = pd.read_csv(f"trades_P2_disc_A_v2_{src}.csv")
    t["entry_date"] = pd.to_datetime(t.entry_date)
    tw = t[(t.entry_date >= C.W0) & (t.entry_date <= C.W1)]
    mm = M[M.run == src]
    extra[src] = dict(
        clean_trades_in_window=len(tw), engine_trades_in_window=len(ew),
        sumR_clean=round(float(tw.R.sum()), 2), sumR_engine=round(float(ew.R.sum()), 2),
        meanR_clean=round(float(tw.R.mean()), 3), meanR_engine=round(float(ew.R.mean()), 3),
        min_risk_pct_clean=round(float(tw.risk_pct.min()), 5),
        mismatch_rows=len(mm),
        by_bucket=mm.groupby("cause_bucket").size().to_dict(),
        spec_by_rule=mm[mm.spec_rule != ""].groupby("spec_rule").size().to_dict(),
        capital_book=json.load(open(f"run_summary_v2_{src}.json"))[f"P2_disc_A_v2_{src}"]["capital_book"],
    )
out = dict(
    note=("E1 rerun. Engine file compared on ALL rows in window; no grade filter (none was applied in the original "
          "run either). Primary = P2_disc_A, window 2020-04-01..2024-06-30, v2 membership."),
    pass_mark=dict(identical_pct_min=0.95, cagr_gap_max_pp=1.0),
    runs=S, details=extra,
    readings={k: dict(clean=v[0], engine=v[1]) for k, v in READINGS.items()},
)
json.dump(out, open("comparison_summary.json", "w"), indent=1, default=str)
for src, x in extra.items():
    print(src, json.dumps({k: v for k, v in x.items() if k != "capital_book"}))
    print("  capital book", {k: x["capital_book"][k] for k in ["cagr", "sharpe", "maxdd"]})
