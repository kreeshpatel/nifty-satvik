"""Clean-room 0001 vs the engine ledger (owner item E, 2026-12-04). Run AFTER the clean room was frozen.
Usage: python compare_engine.py ENGINE_TRADES.csv ENGINE_EQUITY.csv OUT.json
Trade identity: (ticker, entry_date, exit_date, qty) equal; 'identical' also needs exit price within 0.5%."""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).parent
et, ee, out = sys.argv[1:4]
e = pd.read_csv(et); c = pd.read_csv(H / "trades.csv")
k = ["ticker", "entry_date", "exit_date", "qty"]
m = e.merge(c, on=k, how="outer", suffixes=("_e", "_c"), indicator=True)
both = m[m._merge == "both"]
ident = both[(both.exit_c / both.exit_e - 1).abs() <= 0.005]
ek = set(zip(e.ticker, e.exit_date)); ck = set(zip(c.ticker, c.exit_date))
def met(eq):
    E = eq.set_index("date")["equity"]; d = pd.to_datetime(E.index)
    yrs = (d[-1] - d[0]).days / 365.25; r = E.pct_change().dropna()
    return dict(CAGR=round(100 * ((E.iloc[-1] / E.iloc[0]) ** (1 / yrs) - 1), 3),
                Sharpe=round(float(r.mean() / r.std(ddof=0) * np.sqrt(252)), 4),
                MaxDD=round(100 * float((E / E.cummax() - 1).min()), 3), end=round(float(E.iloc[-1]), 2))
ce, ge = pd.read_csv(H / "equity.csv"), pd.read_csv(ee)
j = ce.merge(ge, on="date", suffixes=("_c", "_e"))
res = dict(engine_rows=len(e), clean_rows=len(c), matched_on_key=len(both), identical_exit_within_0p5pct=len(ident),
           identical_pct_of_engine=round(100 * len(ident) / len(e), 2),
           ticker_exitdate_overlap_pct_of_engine=round(100 * len(ek & ck) / len(ek), 2),
           engine_only=int((m._merge == "left_only").sum()), clean_only=int((m._merge == "right_only").sum()),
           engine=met(ge), clean=met(ce),
           daily_equity_max_abs_rel_diff_pct=round(100 * float((j.equity_c / j.equity_e - 1).abs().max()), 3),
           daily_equity_median_abs_rel_diff_pct=round(100 * float((j.equity_c / j.equity_e - 1).abs().median()), 4))
res["cagr_gap_pp"] = round(res["clean"]["CAGR"] - res["engine"]["CAGR"], 3)
res["exit_price_diff_median_pct"] = round(100 * float((both.exit_c / both.exit_e - 1).median()), 4)
json.dump(res, open(out, "w"), indent=2); print(json.dumps(res, indent=2))
