"""Holiday-calendar fail-safe past the published NSE list (owner decision 6, 2026-12-06).

A weekday past config.NSE_HOLIDAYS_COVERED_THROUGH with no bhavcopy by 19:00 IST is a non-trading day: no fills, no
stop actions, AMBER. The fail-safe can only REMOVE sessions from the weekday rule, never add one."""
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import calendar_failsafe as CF  # noqa: E402
import config  # noqa: E402
from nq.data import trading_calendar as TC  # noqa: E402

D1 = date(2027, 1, 26)          # a Tuesday past the covered calendar (Republic Day in most years)
D2 = date(2027, 1, 27)


@pytest.fixture
def record(tmp_path, monkeypatch):
    p = tmp_path / "nse_no_bhavcopy_days.csv"
    monkeypatch.setattr(config, "NSE_FAILSAFE_RECORD", str(p))
    TC._failsafe_cache.clear()
    yield p
    TC._failsafe_cache.clear()


def _fetch(table):
    calls = []

    def f(d):
        calls.append(d)
        return table.get(d, ("published", "full"))
    f.calls = calls
    return f


def _at(d, hh=19, mm=5):
    return datetime(d.year, d.month, d.day, hh, mm)


def test_no_bhavcopy_by_the_deadline_closes_the_day(record):
    rec = CF.run(D1, _at(D1), _fetch({D1: ("no_bhavcopy", "no file on either path")}), record)
    assert rec["status"] == "AMBER" and rec["decided"] == "non-trading day (fail-safe)"
    assert TC.is_failsafe_closed(D1)
    assert not TC.is_regular_session(D1) and not TC.is_session(D1, observed=[D1])
    assert not TC.is_ingestible_bar_date(D1)                              # a vendor bar on it never enters: no fills
    assert D1 not in TC.sessions_between(D1 - timedelta(days=3), D1 + timedelta(days=3))
    assert TC.next_session(D1 - timedelta(days=1)) == D2


def test_vendor_bar_on_a_closed_day_is_dropped_from_the_live_cache(record):
    CF.run(D1, _at(D1), _fetch({D1: ("no_bhavcopy", "x")}), record)
    idx = pd.to_datetime([D1 - timedelta(days=1), D1, D2])
    df = pd.DataFrame({"Close": [1.0, 2.0, 3.0]}, index=idx)
    clean, dropped = TC.drop_non_session_bars(df, "ABC")
    assert dropped == [D1.isoformat()] and len(clean) == 2


def test_published_bhavcopy_leaves_the_day_a_session_and_writes_nothing(record):
    rec = CF.run(D1, _at(D1), _fetch({}), record)
    assert rec["status"] == "GREEN" and rec["decided"] == "session (bhavcopy published)"
    assert not record.exists() and TC.is_regular_session(D1)


def test_unreachable_archive_never_closes_a_day(record):
    rec = CF.run(D1, _at(D1), _fetch({D1: ("unreachable", "ConnectionError")}), record)
    assert rec["status"] == "AMBER" and "unknown" in rec["decided"]
    assert not record.exists() and TC.is_regular_session(D1)


def test_before_the_deadline_nothing_is_decided(record):
    f = _fetch({D1: ("no_bhavcopy", "x")})
    rec = CF.run(D1, _at(D1, 18, 30), f, record)
    assert f.calls == [] and "before the deadline" in rec["decided"] and TC.is_regular_session(D1)


def test_inside_the_published_calendar_the_list_decides(record):
    d = date(2026, 12, 8)
    f = _fetch({d: ("no_bhavcopy", "x")})
    rec = CF.run(d, _at(d), f, record)
    assert f.calls == [] and "published calendar" in rec["decided"]
    record.write_text("date,status,checked_at_ist,detail\n2026-12-08,no_bhavcopy,x,x\n", encoding="utf-8")
    TC._failsafe_cache.clear()
    assert TC.is_regular_session(d)                                       # a covered-window row is ignored


def test_late_publication_reopens_the_day_and_flags_it(record):
    CF.run(D1, _at(D1), _fetch({D1: ("no_bhavcopy", "x")}), record)
    assert not TC.is_regular_session(D1)
    rec = CF.run(D2, _at(D2), _fetch({}), record)                         # next day: D1's file has now appeared
    assert rec["status"] == "AMBER" and any(x["date"] == D1.isoformat() for x in rec["flags"])
    assert TC.is_regular_session(D1)
    assert CF.read_record(record)[D1.isoformat()]["status"] == "published_late"


def test_rerun_is_idempotent(record):
    f = _fetch({D1: ("no_bhavcopy", "x")})
    CF.run(D1, _at(D1), f, record)
    first = record.read_text(encoding="utf-8")
    CF.run(D1, _at(D1, 19, 45), f, record)
    assert record.read_text(encoding="utf-8") == first


def test_stale_copy_counts_as_no_bhavcopy(monkeypatch):
    from nq.data import bhavcopy as BC
    body = (b"SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, "
            b"AVG_PRICE, TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER\n"
            b"ABC, EQ, 25-Jan-2027, 1, 1, 1, 1, 1, 1, 1, 10, 1, 1, 5, 50\n")

    class P:
        def __init__(self, s=None):
            pass

        def get(self, url):
            return 200, body
    monkeypatch.setattr(BC, "_Polite", P)
    status, detail = CF.fetch_status(D1)
    assert status == "no_bhavcopy" and detail.startswith("stale_copy_of_2027-01-25")


def test_fail_safe_can_only_remove_sessions(record):
    """Property: for every day in a span, a session under the fail-safe is a session under the plain weekday rule."""
    closed = {D1: ("no_bhavcopy", "x"), date(2027, 3, 4): ("no_bhavcopy", "x")}
    for d in closed:
        CF.run(d, _at(d), _fetch(closed), record)
    span = [date(2027, 1, 1) + timedelta(days=i) for i in range(90)]
    with_fs = {d for d in span if TC.is_session(d, observed=span)}
    TC._failsafe_cache.clear()
    record.unlink()
    without = {d for d in span if TC.is_session(d, observed=span)}
    assert with_fs <= without and without - with_fs == set(closed)


def test_missing_or_broken_record_falls_back_to_the_weekday_rule(record):
    assert TC.failsafe_closed_days() == frozenset() and TC.is_regular_session(D1)
    record.write_text("garbage\x00,,\n", encoding="utf-8")
    TC._failsafe_cache.clear()
    assert TC.is_regular_session(D1)


def test_scan_health_line_is_amber_never_red(tmp_path):
    import scan_health as SH
    p = tmp_path / "cf.json"
    p.write_text(json.dumps({"as_of": "2027-01-26", "decided": "non-trading day (fail-safe)",
                             "flags": [{"date": "2027-01-26", "flag": "AMBER", "what": "no bhavcopy"}]}),
                 encoding="utf-8")
    assert SH.check_calendar_failsafe(p).status == SH.AMBER
    assert SH.check_calendar_failsafe(tmp_path / "none.json", today="2026-12-10").status == SH.GREEN
    assert SH.check_calendar_failsafe(tmp_path / "none.json", today="2027-01-05").status == SH.AMBER


def test_the_committed_record_parses():
    p = ROOT / config.NSE_FAILSAFE_RECORD
    if p.exists():
        CF.read_record(p)
