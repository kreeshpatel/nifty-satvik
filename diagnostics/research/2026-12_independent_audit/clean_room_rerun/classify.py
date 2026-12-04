"""Assign every P2_disc_A mismatch (window 2020-04-01..2024-06-30) to a cause bucket -> mismatches.csv"""
import json
import pandas as pd
import sys
src = sys.argv[1]
d = pd.read_csv(f"diagnosis_{src}.csv")
raw = pd.read_csv(f"mismatches_raw_{src}.csv")
rows = []
for _, r in d.iterrows():
    side, cause, det = r["side"], r["cause"], str(r["detail"])
    sub = ""
    if side == "engine_only":
        if cause == "fill difference" and "ext_cap" in det:
            bucket, sub = "spec ambiguity", "A15 ext cap: engine skips the over-cap day and fills a later in-range open; clean room read 'skip the trade entirely'"
        elif cause == "fill difference":
            bucket, sub = "data difference", "first in-range open day differs (vendor vs bhavcopy open/low/high)"
        elif cause == "no clean-room signal":
            bucket, sub = "data difference", "signal condition fails by a small margin on bhavcopy+split factors; concentrated in high-dividend names (vendor series is dividend-adjusted)"
        elif cause == "grade/rank difference":
            bucket, sub = "data difference", "different weekly signal pool -> different top-5 (signals present/absent on one side by margin)"
        elif cause.startswith("name busy"):
            bucket, sub = "cascade", "name held by an earlier clean-room-only trade"
        else:
            bucket, sub = "unresolved", ""
    elif side == "clean_only":
        if cause == "data difference":
            bucket, sub = "data difference (unverifiable)", "engine ledger has NO trade in this name 2017-2024H1; name absent from engine universe/export (RULES_SPEC s8 split-exclusion?) - cannot check without engine data"
        elif cause == "grade/rank difference":
            bucket, sub = "data difference", "different weekly signal pool -> engine top-5 excludes this name"
        elif cause.startswith("name busy"):
            bucket, sub = "cascade", "engine still holds the name from an earlier trade"
        elif cause == "fill difference":
            bucket, sub = "data difference", "same signal week, engine filled on a different day"
        else:
            bucket, sub = "unresolved", ""
    else:
        f = str(r.get("diff_fields"))
        if cause.startswith("half-fill"):
            legs = json.loads(r["legs_c"]) if isinstance(r["legs_c"], str) else []
            rr = raw[(raw.canon == r["canon"]) & (raw.entry_date == r["entry_date"])].iloc[0]
            R = rr["entry_c"] - rr["stop_c"]
            t = rr["entry_c"] + 2 * R
            alt = sum(fr * ((t if rs == "half_2R" else px) - rr["entry_c"]) / R for (_, px, fr, rs) in legs)
            if abs(alt - rr["R_e"]) <= 0.10:
                bucket, sub = "spec ambiguity", f"A19 half fill price: engine books the half at exactly entry+2R (R with half@2R = {alt:.2f} vs engine {rr['R_e']:.2f}); spec says next Monday open"
            else:
                bucket, sub = "data difference", f"dividends inside the hold (vendor dividend-adjusted); R@2R-half {alt:.2f} vs engine {rr['R_e']:.2f}"
        elif cause == "data difference":
            bucket, sub = "data difference", det
        else:
            dd = (pd.Timestamp(r["exit_date_c"]) - pd.Timestamp(r["exit_date_e"])).days
            rc, re_ = r["reason_c"], r["reason_e"]
            if rc == "time_52w" and dd == 7:
                bucket, sub = "spec ambiguity", "A10b 52-week backstop counted one week differently (engine exits one week earlier)"
            elif r["canon"] == "PNBHOUSING":
                bucket, sub = "clean-room bug", "rights issue (Apr-2023) not adjusted: clean-room CA detection only catches ratios < 0.72"
            elif rc in ("blowoff", "wk20_trail") and dd < 0:
                bucket, sub = "spec ambiguity", "A16 MFE arming (intraweek high vs close) / 'new high' definition: clean room arms blow-off or wk20 trail earlier"
            elif rc == "trail20d" and re_.startswith("blowoff") and dd > 0:
                bucket, sub = "spec ambiguity", "A16 'new high'/lower-third definition: engine sees a blow-off week the clean room does not"
            elif rc == "stop" and re_ == "stop" and dd < 0:
                bucket, sub = "data difference", "stop hit earlier on unadjusted-for-dividend closes (vendor back-adjustment lowers the stop relative to later closes)"
            elif rc == "trail20d" and re_ == "trail":
                bucket, sub = "data difference", "20-day SMA trail level differs (dividend-adjusted daily closes)"
            else:
                bucket, sub = "unresolved", "exit differs; not attributable without engine internals"
    rows.append(dict(side=side, canon=r["canon"], entry_date=r["entry_date"], cause_bucket=bucket,
                     mechanism=sub, diagnostic_detail=det,
                     reason_clean=r.get("reason_c"), reason_engine=r.get("reason_e"),
                     R_clean=r.get("R_c"), R_engine=r.get("R_e"),
                     exit_clean=r.get("exit_date_c"), exit_engine=r.get("exit_date_e")))
M = pd.DataFrame(rows).sort_values(["cause_bucket", "side", "entry_date"])
M.insert(0, "run", src)
M.to_csv(f"mismatches_{src}.csv", index=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 160)
print(M.groupby(["cause_bucket"]).size())
print(M.groupby(["cause_bucket", "side", "mechanism"]).size().to_string())
