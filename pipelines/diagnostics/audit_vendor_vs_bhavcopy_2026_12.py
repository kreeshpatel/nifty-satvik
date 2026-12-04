"""Independent audit E2: vendor (yfinance, adjusted) vs exchange bhavcopy (raw) close, every stock-day of the live
universe, 2019-01-01 .. the vendor cache's last date (owner item E2, 2026-12-03). Measurement only.

Method (stated before results; see the report for the numbers):
- Exchange close C: data/bhavcopy.parquet (NSE sec_bhavdata_full / legacy cm bhavcopy), series EQ/BE/BZ, raw.
- Vendor close V: data/ohlcv.pkl "Close" (yfinance auto_adjust: back-adjusted for splits, bonuses and dividends).
- Universe: every name in the point-in-time Nifty 500 membership at any time from 2019 that the vendor cache holds.
- Daily disagreement on consecutive sessions present in BOTH sources:
      d_t = (V_t / V_{t-1}) / (C_t / C_{t-1}) - 1          flagged when |d_t| > 0.5%
  The level ratio V/C is not compared: a back-adjusted series differs from the raw one by a constant factor between
  events by construction. A day-over-day change in that ratio is the vendor saying something happened that the raw
  exchange price does not show, or the reverse.
- Vendor factor on day t: F_v = 1 / (1 + d_t)  (the price factor the vendor applied to history before t).
- "Known CA" explanations, in order:
  1. standard bonus/split: the exchange's raw ex-date gap g = open_t / close_{t-1} matches exactly one standard
     ratio F within 3% (nq.data.ca_engine.match_standard, the engine's PROVISIONAL test), or the vendor factor F_v
     matches one within 0.5% while g is consistent with it (|g / F - 1| <= 20%, the engine's AUTO_APPLY gap test).
     "Our factor" is that standard F. Agreement: |F_v / F - 1| <= 0.5%.
     (Added after first look: the F_v route. The first run matched on g alone; g includes the ex-date's own
     opening move, so 4.9% off a 1:5 split failed the 3% test and real splits landed in "unexplained".)
  2. registered CA: (symbol, date within 3 sessions) in data/corporate_actions_demerger_register.csv,
     corporate_actions_demergers.csv, corporate_actions_post_harvest.csv, corporate_action_reviews.csv, or
     dividends_post_harvest.csv.
  3. dividend-sized: 0 < d_t <= 5% (the vendor marked history DOWN, as a dividend back-adjustment does) with no
     dividend record in the repo. Counted separately and labelled [assumed dividend]: the repo has no complete
     dividend history for 2019-26.
  Vendor defects, not CAs (added after first look: one date, 2025-03-18, held 574 of 1,184 "unexplained" days):
  - vendor_stale_bar: V_t == V_{t-1} exactly while the exchange close moved (the vendor repeated a bar).
  - vendor_stale_reversal: the session after a vendor_stale_bar (the same defect seen from the other side).
  - vendor_one_day_blip: the level ratio a = V/C leaves its level on one session and returns to within 0.1% of it on
    the next (the vendor printed a price other than the official close for a day), and vendor_blip_reversal, the
    session after. (Added after first look, second round: 2025-05-02 / 05-05 and 2019-03-18 held 168 of 331.)
  Everything else is UNEXPLAINED.
- Samples: (symbol, day) rows; adjacent days are dependent. No inference, only counts and lists.

Writes diagnostics/research/2026-12_independent_audit/data_audit/summary.json and flags.csv (symbol, date, d_pct,
class; no prices). Raw exchange data is never written.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data"
# A worktree holds no gitignored caches: read them (and nq, which locates them) from the checkout that has them.
sys.path.insert(0, str(DATA.parent))
OUT = ROOT / "diagnostics" / "research" / "2026-12_independent_audit" / "data_audit"
THRESH = 0.005
DIV_MAX = 0.05
REG_WINDOW = 3


def registered(data: Path) -> pd.DataFrame:
    rows = []
    for name in ("corporate_actions_demerger_register.csv", "corporate_actions_demergers.csv",
                 "corporate_actions_post_harvest.csv", "corporate_action_reviews.csv", "dividends_post_harvest.csv"):
        p = data / name
        if not p.exists():
            continue
        df = pd.read_csv(p, comment="#")
        cols = {c.lower(): c for c in df.columns}
        sym = next((cols[c] for c in ("symbol", "ticker", "parent", "parent_symbol") if c in cols), None)
        dt = next((cols[c] for c in ("ex_date", "exdate", "date", "effective_date", "ex_dt") if c in cols), None)
        if sym is None or dt is None:
            print(f"skip {name}: columns {list(df.columns)}", flush=True)
            continue
        f = pd.DataFrame({"symbol": df[sym].astype(str).str.strip().str.upper(),
                          "date": pd.to_datetime(df[dt], errors="coerce"), "file": name}).dropna()
        rows.append(f)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["symbol", "date", "file"])


def main() -> None:
    from nq.data.ca_engine import match_standard
    from nq.data.membership import load_membership
    from nq.data.ohlcv import load_ohlcv_cache

    ohlcv = load_ohlcv_cache()
    mem = load_membership() or {}
    names = sorted(t for t in ohlcv if t in mem and any(b.year >= 2019 for _, b in mem[t]))
    vend_end = max(ohlcv[t].index.max() for t in names)
    bhav = pd.read_parquet(DATA / "bhavcopy.parquet", columns=["date", "symbol", "series", "open", "close"])
    bhav = bhav[bhav["series"].isin(["EQ", "BE", "BZ"])]
    bhav["date"] = pd.to_datetime(bhav["date"])
    bhav = bhav[(bhav["date"] >= "2019-01-01") & (bhav["date"] <= vend_end)]
    order = {"EQ": 0, "BE": 1, "BZ": 2}
    bhav = (bhav.assign(o=bhav["series"].map(order)).sort_values(["symbol", "date", "o"])
            .drop_duplicates(["symbol", "date"]))
    days = pd.DatetimeIndex(sorted(bhav["date"].unique()))
    reg = registered(DATA)

    flags, stats = [], {"names": len(names), "names_with_exchange_rows": 0, "stock_days_compared": 0}
    for t in names:
        v = ohlcv[t]["Close"].loc["2019-01-01":vend_end].dropna()
        x = bhav[bhav["symbol"] == t].set_index("date")
        if x.empty or v.empty:
            continue
        stats["names_with_exchange_rows"] += 1
        j = pd.DataFrame({"V": v, "C": x["close"], "O": x["open"]}).dropna()
        j = j[(j["V"] > 0) & (j["C"] > 0)]
        if len(j) < 2:
            continue
        # consecutive exchange sessions only: both sides present on t-1 and t, and t-1 is the previous session
        pos = days.get_indexer(j.index)
        consec = np.r_[False, np.diff(pos) == 1]
        d = (j["V"] / j["V"].shift(1)) / (j["C"] / j["C"].shift(1)) - 1
        g = j["O"] / j["C"].shift(1)
        m = consec & d.notna().to_numpy()
        stats["stock_days_compared"] += int(m.sum())
        hit = m & (d.abs() > THRESH).to_numpy()
        rs = reg[reg["symbol"] == t]
        for day in j.index[hit]:
            dt, gt = float(d.loc[day]), float(g.loc[day])
            fv = 1.0 / (1.0 + dt)
            std = match_standard(gt) if abs(gt - 1) > 0.15 else None
            if std is None:
                sv = match_standard(fv, tol=THRESH) if abs(fv - 1) > 0.15 else None
                std = sv if sv is not None and abs(gt / sv[2] - 1) <= 0.20 else None
            cls, factor, agree = None, None, None
            i_prev = j.index.get_loc(day)
            stale = bool(j["V"].iloc[i_prev] == j["V"].iloc[i_prev - 1] and j["C"].iloc[i_prev] != j["C"].iloc[i_prev - 1])
            stale_prev = bool(i_prev >= 2 and j["V"].iloc[i_prev - 1] == j["V"].iloc[i_prev - 2]
                              and j["C"].iloc[i_prev - 1] != j["C"].iloc[i_prev - 2])
            a = j["V"] / j["C"]
            def _blip(k):
                return (1 <= k < len(a) - 1 and abs(a.iloc[k] / a.iloc[k - 1] - 1) > THRESH
                        and abs(a.iloc[k + 1] / a.iloc[k - 1] - 1) <= 0.001)
            if std is not None:
                cls, factor = f"standard_{std[0].lower()}", std[2]
                agree = abs(fv / factor - 1) <= THRESH
            elif stale:
                cls = "vendor_stale_bar"
            elif stale_prev:
                cls = "vendor_stale_reversal"
            elif _blip(i_prev):
                cls = "vendor_one_day_blip"
            elif _blip(i_prev - 1):
                cls = "vendor_blip_reversal"
            elif len(rs):
                i = days.get_indexer([day])[0]
                lo, hi = days[max(i - REG_WINDOW, 0)], days[min(i + REG_WINDOW, len(days) - 1)]
                if ((rs["date"] >= lo) & (rs["date"] <= hi)).any():
                    cls = "registered_ca"
            if cls is None:
                cls = "dividend_sized_unrecorded" if 0 < dt <= DIV_MAX else "unexplained"
            flags.append({"symbol": t, "date": str(day.date()), "d_pct": round(100 * dt, 4),
                          "exchange_gap": round(gt, 6), "vendor_factor": round(fv, 6),
                          "class": cls, "our_factor": None if factor is None else round(factor, 6),
                          "vendor_agrees_with_our_factor": agree})
    fl = pd.DataFrame(flags)
    OUT.mkdir(parents=True, exist_ok=True)
    fl.to_csv(OUT / "flags.csv", index=False)
    by = fl["class"].value_counts().to_dict() if len(fl) else {}
    std = fl[fl["class"].str.startswith("standard_")] if len(fl) else fl
    unexpl = fl[fl["class"] == "unexplained"] if len(fl) else fl
    summary = {
        "window": ["2019-01-01", str(pd.Timestamp(vend_end).date())], "threshold_abs_d": THRESH, **stats,
        "flagged_days": int(len(fl)), "by_class": by,
        "standard_ca_events": int(len(std)),
        "standard_ca_vendor_disagrees": int((std["vendor_agrees_with_our_factor"] == False).sum()) if len(std) else 0,  # noqa: E712
        "unexplained_days": int(len(unexpl)), "unexplained_names": int(unexpl["symbol"].nunique()) if len(unexpl) else 0,
        "unexplained_abs_d_pct_quantiles": (unexpl["d_pct"].abs().quantile([.5, .9, .99, 1]).round(3).tolist()
                                            if len(unexpl) else []),
        "unexplained_by_year": (unexpl["date"].str[:4].value_counts().sort_index().to_dict() if len(unexpl) else {}),
        "unexplained_top_names": (unexpl["symbol"].value_counts().head(15).to_dict() if len(unexpl) else {}),
        "unexplained_top_dates": (unexpl["date"].value_counts().head(10).to_dict() if len(unexpl) else {}),
        "vendor_stale_bar_dates": (fl.loc[fl["class"] == "vendor_stale_bar", "date"].value_counts().head(10).to_dict()
                                   if len(fl) else {}),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
