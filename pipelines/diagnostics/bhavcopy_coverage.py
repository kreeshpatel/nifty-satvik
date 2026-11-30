"""MEASUREMENT: coverage of the NSE bhavcopy store against the PIT Nifty 500 universe, by year.

Member-day = (symbol, session) where the symbol is a PIT Nifty 500 member (nq.data.membership, intervals inclusive)
on a session in the bhavcopy store's own calendar (dates with a parsed file). Covered = the store has a row for that
symbol and date in series EQ, BE or BZ. Symbols are matched by their current NSE ticker; a renamed ticker that the
membership file records under its old name counts as uncovered (listed).

    python pipelines/diagnostics/bhavcopy_coverage.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data.membership import load_membership  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_bhavcopy_coverage.json"


def main() -> dict:
    b = BC.load()
    b = b[b["series"].isin(["EQ", "BE", "BZ"])]
    have = set(zip(b["symbol"], b["date"]))
    days = pd.DatetimeIndex(sorted(b["date"].unique()))
    src = b.drop_duplicates("date").set_index("date")["source"]
    mem = load_membership() or {}
    rows = []
    for s, iv in mem.items():
        for a, z in iv:
            for d in days[(days >= pd.Timestamp(a)) & (days <= pd.Timestamp(z))]:
                rows.append((s, d, (s, d) in have))
    t = pd.DataFrame(rows, columns=["symbol", "date", "covered"])
    g = t.groupby(t["date"].dt.year)["covered"].agg(["size", "sum"])
    out = {"sessions": int(len(days)), "first": str(days[0].date()), "last": str(days[-1].date()),
           "sessions_by_source": src.value_counts().to_dict(),
           "by_year": {int(y): {"member_days": int(r["size"]), "covered": int(r["sum"]),
                                "coverage_pct": round(100 * r["sum"] / r["size"], 2)} for y, r in g.iterrows()},
           "most_uncovered_symbols": t[~t["covered"]].groupby("symbol").size().sort_values(ascending=False).head(15).to_dict()}
    days_log = json.loads(BC.DAYS.read_text()) if BC.DAYS.exists() else {}
    out["weekdays_without_file"] = sum(1 for v in days_log.values() if v == "no_file")
    out["stale_copies_skipped"] = sorted(k for k, v in days_log.items() if v.startswith("stale_copy"))
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    main()
