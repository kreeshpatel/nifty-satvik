"""Audit of the `grade` column in research/substrate/tv_review/all_trades_uncapped.csv (owner item A, 2026-12-04).

For every row: find the entry window (ticker, e0) whose ISO week contains the fill, using the same prep as the
exporter (R94.prep_weekly_rank on corrected_universe), and test (ticker, e0) against R94.grade_a_entries(P), the
scan's own Grade-A logic. Writes diagnostics/research/2026-12_grade_column/rows.csv (derived labels only).
"""
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import run_bhanushali_weekly_rank as R94  # noqa: E402
from run_bhanushali_path1 import corrected_universe  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_grade_column"


def main():
    t = pd.read_csv(ROOT / "research/substrate/tv_review/all_trades_uncapped.csv", parse_dates=["entry_date"])
    t["ticker"] = t.tv_symbol.str.replace("NSE:", "", regex=False)
    if "grade" not in t:                     # renamed first_day_fill (True = "A") on 2026-12-04; this audit keeps its labels
        t["grade"] = t["first_day_fill"].map({True: "A", False: "B"})
    P = R94.prep_weekly_rank(corrected_universe())
    a_set = R94.grade_a_entries(P)
    rows = []
    for r in t.itertuples():
        s = P.get(r.ticker)
        if s is None:
            rows.append((r.ticker, r.entry_date.date(), r.grade, None, None, None)); continue
        dates = pd.DatetimeIndex(s["dates"]).normalize()
        iso_fill = r.entry_date.isocalendar()[:2]
        cands = [e0 for e0 in s["entry_win"] if tuple(pd.Timestamp(dates[e0]).isocalendar()[:2]) == tuple(iso_fill)
                 and dates[e0] <= r.entry_date]
        e0 = max(cands) if cands else None
        start = None if e0 is None else dates[e0].date()
        rows.append((r.ticker, r.entry_date.date(), r.grade, start,
                     None if e0 is None else (r.ticker, e0) in a_set,
                     None if e0 is None else dates[e0] == r.entry_date))
    df = pd.DataFrame(rows, columns=["ticker", "entry_date", "grade_col", "window_start", "scan_grade_a",
                                     "filled_on_window_start"])
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "rows.csv", index=False)
    print(len(df), "rows")
    print(pd.crosstab(df.grade_col, df.scan_grade_a.astype(str), margins=True))
    print(pd.crosstab(df.grade_col, df.filled_on_window_start.astype(str), margins=True))


if __name__ == "__main__":
    main()
