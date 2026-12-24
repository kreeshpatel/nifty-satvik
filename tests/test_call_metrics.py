"""Risk-aware measures of the issued-calls record (scripts/call_metrics.py): arithmetic on fixtures."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import call_metrics as CM  # noqa: E402

TRI = [("2026-11-02", 100.0), ("2026-11-06", 102.0), ("2026-11-09", 101.0), ("2026-11-13", 104.0)]


def _row(state, fill=100.0, stop=95.0, last=None, exit_price=None, r=None, pr=None, entry="2026-11-02",
         exit_date=None, ca=False, **kw):
    return dict(state=state, fill_price=fill, stop=stop, last_price=last, exit_price=exit_price, r_multiple=r,
                price_return_pct=pr, entry_date=entry, exit_date=exit_date, corporate_action_pending=ca,
                issued_date="2026-10-30", **kw)


def test_sizing_is_the_engines_capped_formula_on_a_fixed_10l_base():
    # 5% stop: risk sizing asks 20,000/5 = 4,000 sh (Rs 4L) -> capped at 20% = Rs 2L = 2,000 sh
    assert CM.shares_at(100.0, 95.0) == 2000.0
    # a 10% stop floor: the card stop below 90% is lifted to 90 (max_risk_pct)
    assert CM.stop0(100.0, 80.0) == 90.0 and CM.stop0(100.0, 96.0) == 96.0


def test_closed_call_uses_the_ledger_r_including_a_partial_exit():
    # stop_part: price return -4.89% but the ledger books +0.03R after a +2R tranche — the ledger R is used,
    # never (exit - entry) / risk
    row = _row("EXITED", exit_price=95.11, r=0.03, pr=-4.89, exit_date="2026-11-09", exit_reason="stop_part")
    f = CM.call_fields(row, {"net_pnl": 412.5}, "2026-11-27", TRI)
    assert f["r_now"] == 0.03 and f["pnl_inr"] == 412.5
    assert f["risk_at_entry_pct"] == 5.0 and f["size_inr"] == 200000.0 and f["size_pct_book"] == 20.0
    # benchmark over the call's own window: 100 -> 101 = +1%; excess = -4.89 - 1.00
    assert f["bench_return_pct"] == 1.0 and f["excess_return_pct"] == -5.89


def test_open_call_marked_at_the_close_and_the_2r_tranche_when_certain():
    plain = CM.call_fields(_row("FILLED", last=104.0, pr=4.0), {}, "2026-11-13", TRI)
    assert plain["r_now"] == 0.8 and plain["r_partials_unrecorded"] is True        # (104-100)/5
    assert plain["pnl_inr"] == 8000.0                                              # 2,000 sh x Rs 4
    # close at +3R: the +2R tranche (40%) is certain -> 0.4*2 + 0.6*3 = 2.6R
    up = CM.call_fields(_row("FILLED", last=115.0, pr=15.0), {}, "2026-11-13", TRI)
    assert up["r_now"] == 2.6 and up["r_partials_unrecorded"] is False


def test_window_past_the_tri_has_no_benchmark_rather_than_a_clipped_one():
    f = CM.call_fields(_row("FILLED", last=101.0, pr=1.0), {}, "2026-11-27", TRI)
    assert f["bench_return_pct"] is None and f["excess_return_pct"] is None and f["bench_through"] == "2026-11-13"


def test_ca_pending_position_is_left_out_and_a_released_one_counts():
    held = _row("FILLED", last=50.0, pr=-50.0, ca=True, r_now=-10.0)
    released = _row("FILLED", last=52.0, pr=4.0, r_now=0.8)            # CA-adjusted price, hold released
    s = CM.risk_summary([held, released])
    assert s["all"]["n"] == 1 and s["all"]["expectancy_r"] == 0.8 and s["ca_pending_excluded"] == 1


def test_r_stats_arithmetic():
    s = CM.r_stats([2.0, -1.0, -1.0, 0.5])
    assert s["n"] == 4 and s["expectancy_r"] == 0.125 and s["win_rate_pct"] == 50.0
    assert s["avg_win_r"] == 1.25 and s["avg_loss_r"] == -1.0 and s["profit_factor"] == 1.25


def test_bootstrap_interval_is_reproducible_with_the_fixed_seed():
    v = [2.0, -1.0, -1.0, 0.5, -0.3, 1.2, -1.1]
    a, b = CM.bootstrap_mean_ci(v), CM.bootstrap_mean_ci(v)
    assert a == b and a[0] < sum(v) / len(v) < a[1]
    assert CM.bootstrap_mean_ci([1.0]) is None


def test_too_early_banner_until_forty_closed():
    closed = [dict(_row("EXITED", r=-1.0, exit_date="2026-11-09"), r_now=-1.0) for _ in range(39)]
    assert CM.risk_summary(closed)["too_early"] is True
    assert CM.risk_summary(closed + [closed[0]])["too_early"] is False


def test_equity_curve_steps_at_exits_and_marks_open_calls():
    rows = [dict(_row("EXITED", r=-1.0, exit_date="2026-11-06", entry="2026-11-02"), pnl_inr=-10000.0, r_now=-1.0),
            dict(_row("FILLED", entry="2026-11-04"), pnl_inr=5000.0, r_now=0.5)]
    c = CM.equity_curve(rows, "2026-11-13", TRI, [{"friday": "2026-11-13", "pre_tax_nav": 2000000.0}])
    assert c["start"] == "2026-11-02"
    assert [p["value"] for p in c["record"]] == [100.0, 99.0, 99.5]
    assert c["tri"][0]["value"] == 100.0 and c["tri"][-1]["value"] == 104.0
    assert c["bench_6040"] == [{"date": "2026-11-13", "value": 99.5}]   # starts at the record's level that day


def test_committed_record_headline_matches_its_rows():
    rec = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    assert rec["risk_summary"] == CM.risk_summary(rec["rows"])


def test_loss_overshoot_is_measured_from_the_closed_losses():
    closed = [dict(r_now=-1.5, exit_reason="stop"), dict(r_now=-1.1, exit_reason="stop"),
              dict(r_now=-0.8, exit_reason="sma_break"), dict(r_now=0.5, exit_reason="stop_part")]
    o = CM.loss_overshoot(closed)
    assert o["n_losses"] == 3 and o["avg_loss_r"] == round((-1.5 - 1.1 - 0.8) / 3, 3)
    assert o["overshoot_r"] == round(-1.0 - o["avg_loss_r"], 3)
    assert o["n_stop_exits"] == 2 and o["avg_stop_exit_r"] == -1.3 and o["stop_gap_cost_r"] == 0.3
    assert CM.loss_overshoot([])["overshoot_r"] is None


def test_r_curve_is_cumulative_net_r_with_drawdown_in_r():
    rows = [dict(state="EXITED", entry_date="2026-11-02", exit_date="2026-11-06", r_net=-1.0),
            dict(state="EXITED", entry_date="2026-11-02", exit_date="2026-11-09", r_net=2.5),
            dict(state="EXITED", entry_date="2026-11-03", exit_date="2026-11-10", r_net=-1.5),
            dict(state="FILLED", entry_date="2026-11-04", r_net=0.5),
            dict(state="FILLED", entry_date="2026-11-04", r_net=9.0, corporate_action_pending=True)]
    c = CM.r_curve(rows, "2026-11-13")
    assert [p["r"] for p in c["points"]] == [0.0, -1.0, 1.5, 0.0, 0.5]
    assert c["max_dd_r"] == -1.5 and c["current_dd_r"] == -1.0 and c["n_closed"] == 3 and c["n_open"] == 1
    # closed calls only: 0 -> -1.0 -> +1.5 -> 0.0 gives -1.5; the CA-pending open call is excluded and counted
    assert c["max_dd_closed_r"] == -1.5 and c["excluded_ca_pending"] == 1
    assert c["closed_total_r"] == 0.0 and c["open_marked_r"] == 0.5
    late = CM.r_curve([dict(state="EXITED", entry_date="2026-11-02", exit_date="2026-11-06", r_net=-3.0),
                       dict(state="FILLED", entry_date="2026-11-02", r_net=5.0)], "2026-11-13")
    assert late["max_dd_closed_r"] == -3.0 and late["final_r"] == 2.0
    assert CM.r_curve([], "2026-11-13")["points"] == []



def test_a_reviewed_hold_is_included_everywhere():
    """Owner 2026-11-30: a hold reviewed as NOT a corporate action (data/corporate_action_reviews.csv, GENUINE_MOVE)
    counts in every average, the histogram and the curve, even while the scan's ca_hold flag is still set."""
    import issued_calls as IC
    w1 = {"generated_at": "2026-11-13", "signals": [
        dict(ticker="A", signal_date="2026-11-13", buy_window_until="2026-11-20", entry_low=90.0, entry_high=110.0, entry=100.0,
             stop=90.0, target=120.0, ext_pct_over_sma44=10.0, tier="signal", status="FRESH", grade="A"),
        dict(ticker="B", signal_date="2026-11-13", buy_window_until="2026-11-20", entry_low=90.0, entry_high=110.0, entry=100.0,
             stop=90.0, target=120.0, ext_pct_over_sma44=10.0, tier="signal", status="FRESH", grade="A")]}
    w2 = {"generated_at": "2026-11-27", "signals": [
        {"ticker": "A", "status": "ACTIVE", "signal_date": "2026-11-16", "tier": "signal", "ca_hold": {"date": "2026-11-23", "leg": "close"}},
        {"ticker": "B", "status": "ACTIVE", "signal_date": "2026-11-16", "tier": "signal", "ca_hold": {"date": "2026-11-19", "leg": "open"}}]}
    led = [{"ticker": t, "signal_date": "2026-11-16", "status": "ACTIVE", "entry": 100.0, "current_price": 80.0,
            "close_price": 80.0, "stop": 90.0} for t in ("A", "B")]
    rows = {r["ticker"]: r for r in IC.build_rows([("w1", w1), ("w2", w2)], led, "2026-11-27",
                                                    ca_pending=IC._ca_pending(w2), reviewed={("A", "2026-11-23")})}
    assert rows["A"]["corporate_action_pending"] is False and rows["A"]["ca_hold_reviewed"]["verdict"] == "GENUINE_MOVE"
    assert rows["B"]["corporate_action_pending"] is True
    s = CM.risk_summary(list(rows.values()))
    assert s["all"]["n"] == 1 and s["ca_pending_excluded"] == 1             # A counts, B (unresolved) does not
    assert CM.r_curve(list(rows.values()), "2026-11-27")["n_open"] == 1
    assert ("APLAPOLLO", "2026-11-23") in IC.load_reviewed()
