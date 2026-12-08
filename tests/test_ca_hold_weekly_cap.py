"""Interim corporate-action hold cap (owner 2026-12-08, Part A1).

No hold survives past the next weekly close. A hold still unresolved at the first weekly close after its trigger
session exits at that close, reason 'ca_pending_confirmation'; the EOD risk scan raises RED; and if a source later
confirms the corporate action the replay restates the record (the position is kept, no loss is booked).

Pinned on the hermetic R94 fixture (tests/test_ca_hold_guard.py), with a cliff injected mid-week into a held trade.
The regression test (`test_an_unresolved_mid_week_hold_exits_at_the_weekly_close`) fails on the old code, where
the frozen position stays open indefinitely.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "tests")]

import eod_risk_scan as S  # noqa: E402
import run_bhanushali_cron as C  # noqa: E402
import run_bhanushali_weekly_rank as R94  # noqa: E402
from test_ca_hold_guard import K, _cliff, _run, _trade, base  # noqa: E402,F401

CAP = dict(ca_hold_drop=R94.CA_HOLD_DROP, ca_hold_weekly_exit=True)
HOLD = dict(ca_hold_drop=R94.CA_HOLD_DROP)


def _midweek_day(ohlcv, after, before, tkr="INDIG"):
    """A quiet Tuesday/Wednesday session strictly inside the holding period, so the cliff is mid-week."""
    c = ohlcv[tkr]["Close"]
    mv = (c / c.shift(1) - 1.0).abs()
    w = mv[(mv.index > pd.Timestamp(after)) & (mv.index < pd.Timestamp(before))].dropna()
    w = w[[d.weekday() in (1, 2) for d in w.index]]
    return w.idxmin()


def _weekly_close_after(index_days, d):
    """The last session of d's calendar week (the engine's weekly-decision bar)."""
    days = pd.DatetimeIndex(index_days)
    wk = days[(days.isocalendar().week.values == d.isocalendar()[1]) & (days.year == d.year)]
    return wk.max()


def test_live_config_turns_the_cap_on():
    assert C.LIVE_CA_HOLD.get("ca_hold_weekly_exit") is True
    assert C.LIVE_CA_HOLD["ca_hold_drop"] == R94.CA_HOLD_DROP


def test_off_by_default_and_no_effect_without_a_cliff(base):
    ohlcv, index, led0 = base
    led, out = _run(ohlcv, index, **CAP)
    assert led == led0
    assert not any("ca_hold" in p for p in out["open_positions"].values())


def test_an_unresolved_mid_week_hold_exits_at_the_weekly_close(base):
    ohlcv, index, led0 = base
    orig = _trade(led0)
    ex = _midweek_day(ohlcv, orig["entry_date"], orig["half_date"])
    cl = _cliff(ohlcv, ex)
    frozen, out_old = _run(cl, index, **HOLD)
    assert _trade(frozen) is None and "ca_hold" in out_old["open_positions"]["INDIG"], "precondition: old = frozen"

    led, out = _run(cl, index, **CAP)
    t = _trade(led)
    assert t is not None, "the hold survived past the weekly close"
    assert t["reason"] == "ca_pending_confirmation"
    wk = _weekly_close_after(cl["INDIG"].index, ex)
    assert pd.Timestamp(t["exit_date"]) == wk, (t["exit_date"], wk)
    assert t["exit_px"] == pytest.approx(round(float(cl["INDIG"].loc[wk, "Close"]), 2))
    assert t["ca_hold"]["date"] == str(ex.date())
    assert "INDIG" not in out["open_positions"] or \
        str(out["open_positions"]["INDIG"]["rec"]["entry_date"])[:10] != "2017-12-18"


def test_a_hold_triggered_on_the_weekly_close_itself_waits_for_the_next_one(base):
    ohlcv, index, led0 = base
    orig = _trade(led0)
    days = ohlcv["INDIG"].index
    inside = days[(days > pd.Timestamp(orig["entry_date"])) & (days < pd.Timestamp(orig["half_date"]))]
    fridays = [d for d in inside if d == _weekly_close_after(days, d)]
    ex = fridays[1]
    led, _ = _run(_cliff(ohlcv, ex), index, **CAP)
    t = _trade(led)
    assert t is not None and t["reason"] == "ca_pending_confirmation"
    assert pd.Timestamp(t["exit_date"]) > ex
    assert (pd.Timestamp(t["exit_date"]) - ex).days <= 7


def test_a_confirmed_genuine_move_restates_to_the_unguarded_rules(base):
    ohlcv, index, led0 = base
    orig = _trade(led0)
    ex = _midweek_day(ohlcv, orig["entry_date"], orig["half_date"])
    cl = _cliff(ohlcv, ex)
    unguarded, _ = _run(cl, index)
    reviewed, _ = _run(cl, index, **CAP, ca_reviewed={("INDIG", str(ex.date()))})
    assert reviewed == unguarded
    assert not any(r["reason"] == "ca_pending_confirmation" for r in reviewed)


def test_a_confirmed_corporate_action_restates_and_keeps_the_position(base):
    """Registering the event (the source confirms it) restates the record: B-prime re-bases the position, no hold,
    no 'pending confirmation' exit, no booked loss on the cliff."""
    ohlcv, index, led0 = base
    orig = _trade(led0)
    ex = _midweek_day(ohlcv, orig["entry_date"], orig["half_date"])
    cl = _cliff(ohlcv, ex)
    capped, _ = _run(cl, index, **CAP)
    assert _trade(capped)["reason"] == "ca_pending_confirmation"
    ev = R94.build_demerger_events(cl, [("INDIG", ex, K)], index_provider=lambda _t: index)
    bprime, _ = _run(cl, index, ev)
    restated, out = _run(cl, index, ev, **CAP)
    assert restated == bprime
    t = _trade(restated)
    assert t is None or t["reason"] != "ca_pending_confirmation"
    assert not any("ca_hold" in p for p in out["open_positions"].values())


# ------------------------------------------------------------------------------------------------ EOD RED
TODAY = "2026-12-10"


def test_pending_confirmation_exits_are_picked_from_the_record():
    rows = [{"id": "X:2026-11-02", "ticker": "X", "state": "EXITED", "exit_reason": "ca_pending_confirmation",
             "exit_date": "2026-12-05", "exit_price": 40.0},
            {"id": "Y:2026-11-02", "ticker": "Y", "state": "EXITED", "exit_reason": "stop",
             "exit_date": "2026-12-05", "exit_price": 90.0},
            {"id": "Z:2026-10-02", "ticker": "Z", "state": "EXITED", "exit_reason": "ca_pending_confirmation",
             "exit_date": "2026-11-20", "exit_price": 50.0}]
    got = S.ca_pending_exits(rows, TODAY)
    assert [g["ticker"] for g in got] == ["X"]


def test_a_pending_confirmation_exit_raises_a_red_and_the_issue():
    ex = [{"id": "X:2026-11-02", "ticker": "X", "exit_date": "2026-12-05", "exit_price": 40.0}]
    e = S.scan(TODAY, [], {"as_of": TODAY, "equity": 1e6}, prices={}, tri=[], surveillance={}, results_cal={},
               ca_events={}, calendar=lambda a, b: [], marks={}, ca_exits=ex)
    assert e["level"] == "RED"
    assert any("pending corporate-action confirmation" in f for f in e["book"]["flags"]["red"])
    assert "pending corporate-action confirmation" in S.issue_body(e)


def test_a_held_name_under_a_hold_is_red():
    import test_eod_risk_scan as T
    e = T._run([T._pos(ca_record=True)], {"A": T._px(104.0)})
    r = T._one(e)
    assert r["level"] == "RED"
    assert any("corporate-action hold" in f for f in r["flags"]["red"])
