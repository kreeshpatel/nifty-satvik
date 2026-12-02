"""Daily top-up of results/surveillance_record.json (owner 2026-12-02, roadmap System 1 / System 7).

Fetches today's NSE GSM and long-term ASM lists and the band list (sec_list_DDMMYYYY.csv) for each of the last
`--days` NSE sessions not yet in the record, keeping band rows for the Nifty 500 membership universe only. The live
pre-trade refusals (nq/data/surveillance.py) read this record point in time. Never raises; exit 1 only when nothing
at all could be fetched, so the workflow run reads red and scan health reads the staleness AMBER.

    python scripts/surveillance_feed.py [--days 7]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nq.data import surveillance as SV  # noqa: E402
from nq.data.membership import load_membership  # noqa: E402
from nq.data.trading_calendar import sessions_between  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--record", default=str(SV.RECORD))
    a = ap.parse_args(argv)
    today = pd.Timestamp.now(tz="Asia/Kolkata").tz_localize(None).normalize()
    sess = [str(d) for d in sessions_between(str((today - pd.Timedelta(days=a.days + 7)).date()), str(today.date()),
                                             include_start=True, include_end=True)][-a.days:]
    universe = set((load_membership() or {}).keys())
    rec = SV.load_record(Path(a.record))
    res = SV.update_record(rec, today=today, universe=universe or None, sessions=sess)
    SV.save_record(rec, Path(a.record), today=today)
    print(f"surveillance feed {today.date()}: lists {'ok' if res['lists'] else 'NOT fetched'} | band lists added "
          f"{res['bands_added']} | errors {res['errors'] or 'none'}")
    return 0 if (res["lists"] or res["bands_added"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
