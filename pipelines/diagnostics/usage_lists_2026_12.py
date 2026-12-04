"""Usage lists, owner item B (2026-12-04): which trades of record touch the E2 data findings. Report only.

Trade population: research/substrate/tv_review/all_trades_uncapped.csv (971 Grade-A trades, uncapped, the
substrate of the swing studies). A trade TOUCHES an event when either
  holding: entry_date <= event <= exit_date (the price path the stop and exits read crosses it), or
  signal : event falls in the 44 weeks before entry (the 44-week SMA, the stop and the CRS rank read it).
Events: the 11 CA-factor disagreements and 4 missing demergers (E2 / E1), and the vendor stale-bar days
2025-03-18 and 2024-01-15 for the names the vendor repeated (E2 flags.csv).
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "diagnostics" / "research" / "2026-12_usage_lists"
CA = [("BORORENEW", "2020-03-06", "factor"), ("BRIGADE", "2020-03-23", "false_bonus"), ("HAL", "2020-03-23", "false_bonus"),
      ("ONGC", "2020-03-23", "false_bonus"), ("CONCOR", "2019-02-04", "factor"), ("HERITGFOOD", "2023-01-20", "factor"),
      ("IIFL", "2019-05-30", "demerger"), ("PNBHOUSING", "2023-04-05", "rights"), ("RITES", "2019-08-08", "factor"),
      ("SIEMENS", "2025-04-07", "demerger"), ("SONATSOFTW", "2022-09-08", "factor"),
      ("PEL", "2022-08-30", "missing_demerger"), ("NIITLTD", "2023-06-08", "missing_demerger"),
      ("GFLLIMITED", "2019-08-06", "missing_demerger"), ("SUVEN", "2020-01-21", "missing_demerger")]


def main():
    t = pd.read_csv(ROOT / "research/substrate/tv_review/all_trades_uncapped.csv", parse_dates=["entry_date", "exit_date"])
    t["ticker"] = t.tv_symbol.str.replace("NSE:", "", regex=False)
    fl = pd.read_csv(ROOT / "diagnostics/research/2026-12_independent_audit/data_audit/flags.csv")
    ev = [(s, d, k) for s, d, k in CA]
    for day in ("2025-03-18", "2024-01-15"):
        for s in fl[(fl["class"] == "vendor_stale_bar") & (fl["date"] == day)]["symbol"]:
            ev.append((s, day, "vendor_stale"))
    rows = []
    for s, d, k in ev:
        d = pd.Timestamp(d)
        x = t[t.ticker == s]
        hold = x[(x.entry_date <= d) & (d <= x.exit_date)]
        sig = x[(x.entry_date > d) & (x.entry_date <= d + pd.Timedelta(weeks=44))]
        for r in hold.itertuples():
            rows.append((s, str(d.date()), k, "holding", str(r.entry_date.date()), r.R))
        for r in sig.itertuples():
            rows.append((s, str(d.date()), k, "signal", str(r.entry_date.date()), r.R))
    df = pd.DataFrame(rows, columns=["symbol", "event_date", "kind", "touch", "entry_date", "R"])
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "trades_touching_events.csv", index=False)
    summ = {"population": int(len(t)), "events": len(ev),
            "touching_trades": int(df[["symbol", "entry_date"]].drop_duplicates().shape[0]),
            "by_kind": df.drop_duplicates(["symbol", "entry_date", "kind"]).groupby("kind").size().to_dict(),
            "sum_R_touching": round(float(df.drop_duplicates(["symbol", "entry_date"])["R"].sum()), 2),
            "sum_R_population": round(float(t.R.sum()), 2)}
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1)); print(df.to_string())


if __name__ == "__main__":
    main()
