"""Held-name event flags in the EOD risk scan (owner 2026-12-08, Part A2). Report-only: no trading action.

Source: the exchange's daily PR zip on the archive host - anDDMMYYYY.txt (announcements) and bmDDMMYYYY.txt (board
meetings). AMBER on any HELD or CALLED name with a pending or just-announced material event (acquisition / merger /
scheme of arrangement, open offer, fund raising, change of control); the flag shows the text and the date. Results
within 5 sessions stay on their own existing rule.

The fixture lines below are written in the an/bm file layout; they are not copied exchange records. The live check
on the real 2026-11-23 zip (APLAPOLLO flagged, quiet names not) is in the PR description.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tests")]

import eod_risk_scan as S  # noqa: E402
import test_eod_risk_scan as T  # noqa: E402

AN = "\n".join([
    "COMPANY NAME    SYMBOL    : ANNOUNCEMENTS",
    "APL Apollo Tubes Limited APLAPOLLO : Acquisition APLAPOLLO : APL Apollo Tubes Limited has informed the Exchange "
    "about Acquisition",
    "APL Apollo Tubes Limited APLAPOLLO : Public Announcement-Open Offer APLAPOLLO : A merchant banker has submitted a "
    "public announcement for the shareholders of APL APOLLO TUBES LIMITED",
    "APL Apollo Tubes Limited APLAPOLLO : Outcome of Board Meeting APLAPOLLO : APL Apollo Tubes Limited has informed "
    "the Exchange regarding Outcome of Board Meeting",
    "Quiet Paints Limited QUIET : Trading Window APLAPOLLO : Closure of trading window",
    "Quiet Paints Limited QUIET : Analysts/Institutional Investor Meet/Con. Call Updates QUIET : Schedule of meet",
    "Fund Co Limited FUNDCO : Monitoring Agency Report FUNDCO : monitoring agency report on use of issue proceeds",
])
BM = [{"symbol": "RAISER", "bm_date": "04-Dec-2026", "purpose": "Fund Raising/Other business matters",
       "file_date": "2026-11-27"},
      {"symbol": "RAISER", "bm_date": "20-Nov-2026", "purpose": "Fund Raising", "file_date": "2026-11-10"},
      {"symbol": "QUIET", "bm_date": "05-Dec-2026", "purpose": "Financial Results", "file_date": "2026-11-27"}]


def _an(file_date="2026-11-23"):
    return S.parse_an(AN, file_date)


def test_the_an_layout_is_parsed_symbol_category_text():
    rows = _an()
    assert rows[0]["symbol"] == "APLAPOLLO" and rows[0]["category"] == "Acquisition"
    assert rows[0]["text"].startswith("APL Apollo Tubes Limited has informed") and rows[0]["file_date"] == "2026-11-23"


def test_aplapollo_2026_11_23_is_flagged_with_text_and_date():
    ev = S.held_name_events(_an(), [], ["APLAPOLLO"], "2026-11-24")
    kinds = {e["kind"] for e in ev["APLAPOLLO"]}
    assert {"acquisition_merger", "open_offer"} <= kinds
    assert all(e["date"] == "2026-11-23" and e["status"] == "announced" for e in ev["APLAPOLLO"])
    assert any("Open Offer" in e["text"] for e in ev["APLAPOLLO"])


def test_a_quiet_name_is_not_flagged():
    ev = S.held_name_events(_an(), BM, ["QUIET", "FUNDCO"], "2026-11-24")
    assert ev == {}


def test_only_held_or_called_names_and_only_recent_announcements():
    assert S.held_name_events(_an(), [], ["OTHER"], "2026-11-24") == {}
    assert S.held_name_events(_an("2026-11-01"), [], ["APLAPOLLO"], "2026-11-24") == {}    # older than 10 days


def test_a_pending_fund_raising_board_meeting_is_flagged_a_past_one_is_not():
    ev = S.held_name_events([], BM, ["RAISER"], "2026-11-27")
    assert [(e["date"], e["kind"], e["status"]) for e in ev["RAISER"]] == \
        [("2026-12-04", "fund_raising", "pending board meeting")]


def test_held_name_with_an_event_is_amber_never_red_and_shows_the_text():
    ev = {"A": S.held_name_events(_an(), [], ["APLAPOLLO"], "2026-11-24")["APLAPOLLO"]}   # A carries those events
    e = S.scan(
        T.TODAY, [T._pos()], {"as_of": "2026-11-27", "equity": 1e6}, prices={"A": T._px(104.0)}, tri=T.TRI,
        surveillance=T.SURV, results_cal={}, ca_events={}, calendar=T.CAL, marks=T._marks({"A": T._px(104.0)}),
        events=ev)
    r = T._one(e)
    assert r["level"] == "AMBER" and not r["flags"]["red"]
    assert any(f.startswith("event: open offer (announced 2026-11-23)") for f in r["flags"]["amber"])
    assert r["events"] and e["level"] == "AMBER"


def test_a_called_name_with_an_event_lifts_the_scan_to_amber():
    ev = {"APLAPOLLO": S.held_name_events(_an(), [], ["APLAPOLLO"], "2026-11-24")["APLAPOLLO"]}
    called = S.called_names([{"id": "APLAPOLLO:2026-11-22", "ticker": "APLAPOLLO", "state": "WINDOW_OPEN"},
                             {"id": "X:2026-11-01", "ticker": "X", "state": "EXITED"}])
    assert called == [{"id": "APLAPOLLO:2026-11-22", "ticker": "APLAPOLLO"}]
    e = S.scan(T.TODAY, [], {"as_of": "2026-11-27", "equity": 1e6}, prices={}, tri=T.TRI, surveillance=T.SURV,
               results_cal={}, ca_events={}, calendar=T.CAL, marks={}, events=ev, called=called)
    assert e["called"][0]["level"] == "AMBER" and e["level"] == "AMBER"


def test_an_unreachable_announcements_feed_is_data_missing_never_green():
    e = S.scan(T.TODAY, [T._pos()], {"as_of": "2026-11-27", "equity": 1e6}, prices={"A": T._px(104.0)}, tri=T.TRI,
               surveillance=T.SURV, results_cal={}, ca_events={}, calendar=T.CAL,
               marks=T._marks({"A": T._px(104.0)}), events=None, events_missing=True)
    r = T._one(e)
    assert "announcements feed" in r["data_missing"] and r["level"] == "AMBER"


def test_the_event_flag_takes_no_trading_action():
    """Report-only: the scan's output names no exit, stop or size, and the issue is opened only on RED."""
    ev = {"A": [{"date": "2026-11-23", "kind": "open_offer", "status": "announced", "text": "x", "source": "s"}]}
    e = S.scan(T.TODAY, [T._pos()], {"as_of": "2026-11-27", "equity": 1e6}, prices={"A": T._px(104.0)}, tri=T.TRI,
               surveillance=T.SURV, results_cal={}, ca_events={}, calendar=T.CAL,
               marks=T._marks({"A": T._px(104.0)}), events=ev)
    assert e["level"] != "RED"
