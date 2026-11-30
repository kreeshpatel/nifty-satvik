"""MEASUREMENT: PIT Nifty 500 member count per month-end, 2017-01..2019-12, from nq.data.membership.

Count(m) = number of tickers with any (from_date <= month_end <= to_date) period in data/nifty500_membership.csv.
Flags months below 480 or above 520. Also reports period starts / ends per year (exits are what a survivorship gap
would hide). Price-free: no holdout guard needed.

    python pipelines/diagnostics/audit_membership_count_2017_2019.py
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data.membership import MEMBERSHIP_PATH, load_membership  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_membership_count_2017_2019.json"


def main() -> int:
    m = load_membership()
    months = {}
    for d in pd.date_range("2017-01-31", "2019-12-31", freq="ME"):
        dd = d.date()
        months[d.strftime("%Y-%m")] = sum(any(a <= dd <= b for a, b in v) for v in m.values())
    starts = collections.Counter(a.year for v in m.values() for a, _ in v)
    ends = collections.Counter(b.year for v in m.values() for _, b in v)
    res = {"source": str(MEMBERSHIP_PATH.relative_to(ROOT)), "rule": "month-end count of tickers with from<=d<=to",
           "counts": months,
           "below_480": {k: v for k, v in months.items() if v < 480},
           "above_520": {k: v for k, v in months.items() if v > 520},
           "period_starts_by_year": {str(y): starts.get(y, 0) for y in range(2011, 2025)},
           "period_ends_by_year": {str(y): ends.get(y, 0) for y in range(2011, 2025)}}
    OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
