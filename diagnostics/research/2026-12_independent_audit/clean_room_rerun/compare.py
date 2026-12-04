"""Trade-by-trade comparison of the clean-room ledger against the main engine's uncapped ledger.

PRE-STATED (written before the engine file was opened):
  * Common window: entry_date in [2020-04-01, 2024-06-30]. The clean room has no bars before
    2019-01-01, so the 44w SMA + 13w slope (57 weeks) is not warm until ~2020-W05, and positions the
    engine opened before that can block same-name entries for up to 13 weeks (0094 cap). Sensitivity
    window [2021-03-01, 2024-06-30] also reported.
  * Engine rows with entry_date > 2024-06-30 are dropped on load and never printed (sealed slice).
  * Key: canonical name (alias-mapped) + entry_date. Fallback key: canonical + signal week.
  * "Identical trade" = same name, same entry_date, same exit_date (final leg), same exit reason
    (after reason-label mapping), |risk_pct diff| <= 0.5pp, |R diff| <= 0.10R.
  * Match % = identical / (clean-only + engine-only + matched pairs) inside the window.
  * Aggregate (identical on both sides): equal-risk R book, every trade risks 1% of a fixed notional,
    yearly return = 1% x sum(R of trades with exit in that year); CAGR = geometric over the years.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import swing_clean_room as cr  # noqa: E402

OUT = Path(__file__).resolve().parent
ENGINE = Path("C:/nifty-satvik/research/substrate/tv_review/all_trades_uncapped.csv")
W0, W1 = pd.Timestamp("2020-04-01"), pd.Timestamp("2024-06-30")
W0_SENS = pd.Timestamp("2021-03-01")


def load_engine(amap):
    e = pd.read_csv(ENGINE)
    e["entry_date"] = pd.to_datetime(e["entry_date"])
    e = e[e["entry_date"] <= W1].copy()      # sealed slice never enters memory past this line
    e["exit_date"] = pd.to_datetime(e["exit_date"])
    sym = e["tv_symbol"].astype(str).str.replace("NSE:", "", regex=False).str.strip()
    e["canon"] = sym.map(lambda s: cr.canon(s, amap))
    return e


def iso_code(d):
    i = pd.Timestamp(d).isocalendar()
    return i[0] * 100 + i[1]


def r_book(df, col="R"):
    by = df.groupby(pd.to_datetime(df["exit_date"]).dt.year)[col].sum()
    yr = 0.01 * by
    years = len(yr)
    cagr = (np.prod(1 + yr.values)) ** (1 / years) - 1 if years else np.nan
    return yr, cagr


def compare(mine: pd.DataFrame, eng: pd.DataFrame, reason_map: dict, w0=W0, w1=W1, tag=""):
    m = mine.copy()
    m["entry_date"] = pd.to_datetime(m["entry_date"])
    m["exit_date"] = pd.to_datetime(m["exit_date"])
    m = m[(m["entry_date"] >= w0) & (m["entry_date"] <= w1)]
    e = eng[(eng["entry_date"] >= w0) & (eng["entry_date"] <= w1)].copy()
    e["reason_m"] = e["reason"].map(lambda r: reason_map.get(r, r))
    j = m.merge(e, on=["canon", "entry_date"], how="outer", suffixes=("_c", "_e"), indicator=True)
    rows = []
    for _, r in j.iterrows():
        if r["_merge"] == "both":
            diffs = []
            if r["exit_date_c"] != r["exit_date_e"]:
                diffs.append("exit_date")
            if r["reason_c"] != r["reason_m"]:
                diffs.append("reason")
            rp_e = r["risk_pct_e"]
            if abs(r["risk_pct_c"] - rp_e) > 0.005:
                diffs.append("risk_pct")
            if abs(r["R_c"] - r["R_e"]) > 0.10:
                diffs.append("R")
            rows.append(dict(canon=r["canon"], entry_date=r["entry_date"].date(), side="both",
                             identical=not diffs, diff_fields="|".join(diffs),
                             grade_c=r.get("grade_c"), grade_e=r.get("grade_e"),
                             entry_c=r["entry_c"], entry_e=r["entry_e"],
                             stop_c=r["stop_c"], stop_e=r["stop_e"],
                             risk_pct_c=r["risk_pct_c"], risk_pct_e=rp_e,
                             ext_c=r["ext_vs_sma_c"], ext_e=r["ext_vs_sma_e"],
                             signal_week_c=r["signal_week_end"], signal_week_e=r["signal_week_e"],
                             legs_c=r["legs"],
                             exit_date_c=r["exit_date_c"].date(), exit_date_e=r["exit_date_e"].date(),
                             reason_c=r["reason_c"], reason_e=r["reason_e"],
                             R_c=r["R_c"], R_e=r["R_e"]))
        else:
            side = "clean_only" if r["_merge"] == "left_only" else "engine_only"
            rows.append(dict(canon=r["canon"], entry_date=r["entry_date"].date(), side=side,
                             identical=False, diff_fields="missing_other_side",
                             grade_c=r.get("grade_c"), grade_e=r.get("grade_e"),
                             entry_c=r.get("entry_c"), entry_e=r.get("entry_e"),
                             stop_c=r.get("stop_c"), stop_e=r.get("stop_e"),
                             exit_date_c=r["exit_date_c"].date() if pd.notna(r["exit_date_c"]) else None,
                             exit_date_e=r["exit_date_e"].date() if pd.notna(r["exit_date_e"]) else None,
                             reason_c=r.get("reason_c"), reason_e=r.get("reason_e"),
                             R_c=r.get("R_c"), R_e=r.get("R_e")))
    D = pd.DataFrame(rows)
    n = len(D)
    ident = int(D["identical"].sum())
    both = int((D["side"] == "both").sum())
    summ = dict(tag=tag, window=f"{w0.date()}..{w1.date()}", union=n, matched_pairs=both,
                identical=ident, clean_only=int((D.side == "clean_only").sum()),
                engine_only=int((D.side == "engine_only").sum()),
                match_pct_identical=ident / n if n else np.nan,
                match_pct_entry=both / n if n else np.nan)
    yc, cc = r_book(m.rename(columns={"R": "R"}))
    ye, ce = r_book(e)
    summ["rbook_cagr_clean"] = cc
    summ["rbook_cagr_engine"] = ce
    summ["rbook_yearly_clean"] = {int(k): round(float(v), 4) for k, v in yc.items()}
    summ["rbook_yearly_engine"] = {int(k): round(float(v), 4) for k, v in ye.items()}
    return D, summ


REASON_MAP = {"stop": "stop", "stop_half": "stop", "blowoff_half": "blowoff", "blowoff": "blowoff",
              "trail": "trail20d", "wk20": "wk20_trail", "wk20_half": "wk20_trail",
              "time": "time_52w", "time_half": "time_52w", "eos": "open_at_cutoff"}


def prep_engine(amap):
    e = load_engine(amap)
    e["risk_pct"] = e["risk_pct"] / 100.0          # engine file stores percent
    e["ext_vs_sma"] = e["ext_vs_sma"] / 100.0
    return e


def main():
    """E1 rerun: engine ledger = ALL rows in window (no grade filter -- none was ever applied)."""
    amap, _ = cr.load_alias_groups()
    e = prep_engine(amap)
    summaries, out = [], {}
    for tag in ["P2_disc_A_v2_bhav", "P2_disc_A_v2_vendor", "P2_disc_ALL_v2_bhav", "P2_disc_ALL_v2_vendor"]:
        m = pd.read_csv(OUT / f"trades_{tag}.csv")
        for (w0, lab) in [(W0, "primary"), (W0_SENS, "sens2021")]:
            D, s = compare(m, e, REASON_MAP, w0=w0, tag=f"{tag}|{lab}")
            ew = e[(e.entry_date >= w0) & (e.entry_date <= W1)]
            s["engine_rows_in_window"] = len(ew)
            s["engine_first_day_fill_counts_in_window"] = ew["first_day_fill"].value_counts().to_dict()
            summaries.append(s)
            out[(tag, lab)] = D
    S = pd.DataFrame(summaries)
    pd.set_option("display.width", 250)
    print(S.drop(columns=["rbook_yearly_clean", "rbook_yearly_engine", "engine_first_day_fill_counts_in_window"]).to_string())
    return out, S, e


if __name__ == "__main__":
    out, S, e = main()
    S.to_json(OUT / "comparison_summary_raw.json", orient="records", indent=1, default_handler=str)
    for src in ["bhav", "vendor"]:
        out[(f"P2_disc_A_v2_{src}", "primary")].to_csv(OUT / f"mismatches_raw_{src}.csv", index=False)
