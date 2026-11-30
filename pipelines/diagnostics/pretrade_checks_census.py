"""Pre-trade check census (P0, roadmap System 7) - REPORT ONLY, changes nothing.

For every filled call in the call record (results/issued_calls.json `rows` with an entry_date), counts the fills
that a pre-trade refusal WOULD have blocked, had the engine had it:

  (i)   ASM: the name is on an NSE ASM list in force on the entry session. Stage from data/asm_events.parquet
        (one row per circular x symbol; stage 0 = moved out). In force = the latest event with eff_date <= entry
        AND circular date < entry (NSE gives a date, not a time, so same-day circulars are not counted).
        GSM: not measurable for 2026-07+ (the band-file Remarks panel, data/risk_features.parquet, ends
        2026-06-25); reported as unmeasured.
  (ii)  Trade-to-trade: the name trades in series BE (or BZ) on the entry session, from the NSE band list
        data/nse_bands/sec_list_bands.parquet (last list on or before the entry session).
  (iii) Upper-limit lock on the entry session: NSE band_hitters says side H that session AND the NSE bhavcopy
        bar is a lock (high == low, close > prev_close). Bhavcopy from data/bhavcopy.parquet (PR #225 store).
  (iv)  Unresolved corporate-action hold. The live hold (run_bhanushali_weekly_rank._ca_hold_check) is set only on a
        HELD position, after its entry, and a name cannot be re-entered while held; so no fill can have been made
        into a name with an unresolved hold, and the count at entry is 0 by construction. The census lists the
        fills whose position LATER carried a hold (`ca_hold_after_entry`, from the card's current state).

Writes diagnostics/research/explore/2026-11-30_pretrade_checks_census.json.
    python pipelines/diagnostics/pretrade_checks_census.py [--bhavcopy PATH]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-30_pretrade_checks_census.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--calls", default=str(ROOT / "results" / "issued_calls.json"))
    ap.add_argument("--bhavcopy", default=str(ROOT / "data" / "bhavcopy.parquet"))
    a = ap.parse_args(argv)
    rows = json.loads(Path(a.calls).read_text(encoding="utf-8"))["rows"]
    fills = [r for r in rows if r.get("entry_date")]
    asm = pd.read_parquet(ROOT / "data" / "asm_events.parquet")
    asm["date"], asm["eff_date"] = pd.to_datetime(asm["date"]), pd.to_datetime(asm["eff_date"])
    bands = pd.read_parquet(ROOT / "data" / "nse_bands" / "sec_list_bands.parquet")
    bands["date"] = pd.to_datetime(bands["date"])
    hit = pd.read_parquet(ROOT / "data" / "nse_bands" / "band_hitters.parquet")
    hit["date"] = pd.to_datetime(hit["date"])
    bh = pd.read_parquet(a.bhavcopy) if Path(a.bhavcopy).exists() else None
    if bh is not None:
        bh["date"] = pd.to_datetime(bh["date"])
    cover = {"asm_events_to": str(asm["date"].max().date()), "band_list_to": str(bands["date"].max().date()),
             "band_hitters_to": str(hit["date"].max().date()),
             "bhavcopy_to": str(bh["date"].max().date()) if bh is not None else None}
    out = []
    for r in fills:
        t, d = r["ticker"], pd.Timestamp(r["entry_date"])
        rec = {"ticker": t, "entry_date": str(d.date()), "fill_price": r.get("fill_price")}
        e = asm[(asm["symbol"] == t) & (asm["eff_date"] <= d) & (asm["date"] < d)].sort_values(["eff_date", "date"])
        rec["asm_stage"] = float(e["stage"].iloc[-1]) if len(e) else 0.0
        rec["asm"] = rec["asm_stage"] > 0
        b = bands[(bands["symbol"] == t) & (bands["date"] <= d)]
        if len(b):
            last = b[b["date"] == b["date"].max()]
            rec["series"] = sorted(last["series"].unique())
            rec["band_pct"] = float(last["band_pct"].iloc[0]) if pd.notna(last["band_pct"].iloc[0]) else None
        else:
            rec["series"], rec["band_pct"] = None, None
        rec["t2t"] = bool(rec["series"]) and not ({"EQ"} & set(rec["series"])) and bool({"BE", "BZ"} & set(rec["series"]))
        rec["upper_hit"] = bool(len(hit[(hit["symbol"] == t) & (hit["date"] == d) & (hit["side"] == "H")]))
        lock = None
        if bh is not None:
            x = bh[(bh["symbol"] == t) & (bh["date"] == d) & (bh["series"].isin(["EQ", "BE"]))]
            if len(x):
                x = x.iloc[0]
                lock = bool(x["high"] == x["low"] and x["close"] > x["prev_close"])
        rec["bar_locked"] = lock
        rec["upper_lock"] = bool(rec["upper_hit"] and lock)
        rec["ca_hold_after_entry"] = bool(r.get("ca_hold") or r.get("corporate_action_pending"))
        out.append(rec)
    n = len(out)
    res = {"method": __doc__, "coverage": cover, "n_fills": n,
           "fills_window": [min(o["entry_date"] for o in out), max(o["entry_date"] for o in out)] if out else None,
           "would_refuse": {"asm": sum(o["asm"] for o in out), "gsm": "unmeasured (no 2026-07+ GSM source locally)",
                            "t2t": sum(o["t2t"] for o in out), "upper_lock": sum(o["upper_lock"] for o in out),
                            "upper_band_hit_any": sum(o["upper_hit"] for o in out),
                            "ca_hold_at_entry": 0, "ca_hold_after_entry": sum(o["ca_hold_after_entry"] for o in out),
                            "bhavcopy_missing": sum(o["bar_locked"] is None for o in out)},
           "flagged": [o for o in out if o["asm"] or o["t2t"] or o["upper_hit"] or o["ca_hold_after_entry"]]}
    OUT.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("coverage", "n_fills", "fills_window", "would_refuse")}, indent=1))
    for o in res["flagged"]:
        print("FLAG", o)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
