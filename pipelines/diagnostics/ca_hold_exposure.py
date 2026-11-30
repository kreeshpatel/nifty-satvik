"""MEASUREMENT: of the corporate-action engine's filtered HOLDs, how many fell on names the live book held or carded?

Method (fixed before results):
- Holds: nq.data.ca_engine.decide on the bhavcopy store, rule HOLD, with the hold filter and provisional OFF (the
  configuration of PR #225). Announcements: the NSE harvest (corpactions_raw.parquet) to 2026-06-24, then the
  NSE corporate-actions listing API for 2026-06-25..2026-11-27 (one request; the harvest has no later rows).
- Exposure, by period:
  * 2019-01-01..2024-06-28 - PROXY: the live-config backtest (nq.lab.runs.replay, PIT membership, cut at
    2024-06-30; anchor Sharpe 1.025 reproduced). HELD = the ₹10L capital book holds the name on the hold session
    or the session before (position_log). Cards for signals that never filled are not in the replay output,
    so CARDED is not countable here; the proxy counts held only.
  * 2024-07-01..2026-07-03 - NOT COUNTABLE: no live book existed and the backtest after 2024-06-30 is a sealed
    slice (nq/lab/runs.py CUT). Holds in this window are counted in the denominator only.
  * 2026-07-04..2026-11-27 - RECORD: the weekly write-once archives (results/archive/<Friday>/): HELD = in
    paper_portfolio_weekly.json positions, CARDED = in signals_today_weekly.json signals, in the latest archive
    dated on or before the hold session.
- Owner questions per month = exposed holds / months of exposure observed in that period.

    python pipelines/diagnostics/ca_hold_exposure.py --book <replay_book.pkl>
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nq.data import bhavcopy as BC  # noqa: E402
from nq.data import ca_engine as E  # noqa: E402
import ca_engine_replay as R  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "explore" / "2026-11-29_ca_hold_exposure.json"
CUT, LIVE = pd.Timestamp("2024-06-30"), pd.Timestamp("2026-07-04")


def holds(lo="2019-01-01", hi="2026-11-27") -> pd.DataFrame:
    bhav = BC.load()
    bhav = bhav[(bhav["date"] >= pd.Timestamp(lo) - pd.Timedelta(days=10)) & (bhav["date"] <= pd.Timestamp(hi))]
    ann = R.truth_frame(lo, "2026-06-24")
    rows, ok, note = E.fetch_announcements("2026-06-25", "2026-12-31")
    rows2, ok2, note2 = E.fetch_bc_file("2026-06-25", hi)          # point-in-time exchange record
    ann = pd.concat([ann, E.announcements_frame(rows, E.load_symbol_changes()), E.announcements_frame(rows2)],
                    ignore_index=True)
    note = f"listing {note}; bc file {note2}"
    ds = E.decide(sorted(set(bhav["symbol"])), bhav, ann, ann_reachable=True, since=lo, provisional=False)
    h = pd.DataFrame([{"symbol": d.symbol, "date": pd.Timestamp(d.date), "kind": d.classification,
                       "announcement": d.sources.get("announcement")} for d in ds if d.rule == "HOLD"])
    h.attrs["listing_note"] = note
    return h


def live_exposure(h: pd.DataFrame) -> pd.Series:
    arch = sorted(p for p in (ROOT / "results" / "archive").iterdir() if p.is_dir() and p.name[:4] == "2026")
    snaps = []
    for p in arch:
        d = pd.Timestamp(p.name[:10])
        try:
            pos = set(json.loads((p / "paper_portfolio_weekly.json").read_text(encoding="utf-8")).get("positions") or {})
            cards = {s.get("ticker") for s in json.loads((p / "signals_today_weekly.json").read_text(encoding="utf-8")).get("signals") or []
                     if isinstance(s, dict)}
        except (OSError, ValueError):
            continue
        snaps.append((d, pos, cards))
    out = []
    for r in h.itertuples(index=False):
        prior = [s for s in snaps if s[0] <= r.date]
        if not prior:
            out.append("before_first_archive")
            continue
        _, pos, cards = prior[-1]
        out.append("held" if r.symbol in pos else ("carded" if r.symbol in cards else "no"))
    return pd.Series(out, index=h.index)


def main() -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("--book", required=True)
    a = ap.parse_args()
    book = pickle.load(open(a.book, "rb"))
    pl = book["pl"].copy()
    pl["date"] = pd.to_datetime(pl["date"]).dt.normalize()
    held_k = set(zip(pl["tkr"], pl["date"]))
    sessions = sorted(pl["date"].unique())
    prev_of = {s: sessions[i - 1] for i, s in enumerate(sessions) if i}
    h = holds()
    period, exposed = [], []
    lv = live_exposure(h)
    for i, r in enumerate(h.itertuples(index=False)):
        if r.date <= CUT:
            period.append("proxy_backtest_2019_2024H1")
            p = prev_of.get(r.date)
            exposed.append("held" if (r.symbol, r.date) in held_k or (p is not None and (r.symbol, p) in held_k) else "no")
        elif r.date < LIVE:
            period.append("not_countable_2024H2_2026H1")
            exposed.append("not_countable")
        else:
            period.append("live_record_2026H2")
            exposed.append(lv.iloc[i])
    h["period"], h["exposed"] = period, exposed
    h["year"] = h["date"].dt.year
    months = {"proxy_backtest_2019_2024H1": 66.0, "not_countable_2024H2_2026H1": 24.0,
              "live_record_2026H2": round(((pd.Timestamp("2026-11-27") - LIVE).days + 1) / 30.4375, 2)}
    out = {"holds_total": int(len(h)), "listing_extension": h.attrs.get("listing_note"),
           "by_period": {}, "exposed_list": []}
    for per, g in h.groupby("period"):
        ex = g[g["exposed"].isin(["held", "carded"])]
        out["by_period"][per] = {
            "holds": int(len(g)), "months": months[per],
            "exposed_held": int((g["exposed"] == "held").sum()), "exposed_carded": int((g["exposed"] == "carded").sum()),
            "owner_questions_per_month": round(len(ex) / months[per], 3),
            "exposed_by_year": ex.groupby("year").size().to_dict(),
            "exposed_by_kind": ex.groupby("kind").size().to_dict(),
            "all_by_year": g.groupby("year").size().to_dict(), "all_by_kind": g.groupby("kind").size().to_dict()}
    ex = h[h["exposed"].isin(["held", "carded"])]
    out["exposed_list"] = [f"{r.symbol} {r.date.date()} {r.kind} ({r.exposed}): {r.announcement}" for r in ex.itertuples()]
    OUT.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, indent=1, default=str))
    return out


if __name__ == "__main__":
    main()
