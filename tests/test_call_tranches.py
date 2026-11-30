"""results/call_tranches.json writer (scripts/call_tranches.py): run the REAL engine on the synthetic golden
universe with the uncapped ledger and the event stream, and check the writer reproduces the engine exactly —
the trade-accounting standard's consistency rule (owner 2026-11-29, rule 10): for every closed trade the tranche
P&L net of engine costs equals the ledger net_pnl within Rs 1, and the tranche-weighted R equals the ledger R
within 0.01. Mismatches are listed, never hidden."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

LIVE_SCALED = dict(scaled_exit=dict(tp1_r=2.0, tp1_frac=0.40, tp2_r=3.0, tp2_frac=0.0,
                                    pattern_frac=0.40, pattern_arm_r=2.5, runner_sma_buffer=0.0))


@pytest.fixture(scope="module")
def run():
    import run_bhanushali_weekly_rank as R94
    from build_r94_golden_fixture import synth_universe
    from run_bhanushali_sixstep import _cost_leg
    import call_tranches as CT
    ohlcv, _ = synth_universe()
    P = R94.prep_weekly_rank(ohlcv)
    led, ev = [], []
    out = R94.backtest(P, None, ledger=led, return_state=True, uncapped=True, ext_cap=0.20, max_risk_pct=0.10,
                       max_notional_pct=0.20, event_log=ev, log_fills=True, **LIVE_SCALED)
    as_of = max(str(s["dates"][-1].date()) for s in P.values())
    rec = CT.build(led, ev, out["open_positions"], P, as_of, _cost_leg, use_bhavcopy=False)
    return rec, led


def test_the_writer_saw_closed_and_partial_trades(run):
    rec, led = run
    closed = [t for t in rec["trades"] if t["status"] == "CLOSED"]
    assert len(closed) == len(led) > 0
    assert any(len(t["tranches"]) > 1 for t in closed), "fixture exercised no partial exit"


def test_consistency_tranche_pnl_and_r_equal_the_ledger(run):
    rec, _ = run
    bad = []
    for t in (x for x in rec["trades"] if x["status"] == "CLOSED"):
        r = sum(tr["gross"] for tr in t["tranches"]) / t["engine_risk0_inr"]
        if abs(t["engine_net_pnl"] - t["ledger_net_pnl"]) > 1.0 or abs(r - t["ledger_r"]) > 0.011:
            bad.append((t["trade_id"], t["engine_net_pnl"], t["ledger_net_pnl"], round(r, 3), t["ledger_r"]))
    assert not bad, f"tranche accounting disagrees with the engine ledger: {bad}"


def test_tranche_fractions_sum_to_one_and_sh0_is_fixed(run):
    rec, _ = run
    for t in rec["trades"]:
        sold = sum(tr["fraction_of_original"] for tr in t["tranches"])
        left = t["remaining_shares"] / t["sh0"]
        assert abs(sold + left - 1.0) < 1e-6, t["trade_id"]
        assert t["risk0_inr"] == round((t["entry"] - t["stop0"]) * t["sh0"], 2)


def test_event_log_does_not_change_the_engine():
    import json
    import run_bhanushali_weekly_rank as R94
    from build_r94_golden_fixture import synth_universe
    P = R94.prep_weekly_rank(synth_universe()[0])
    kw = dict(uncapped=True, ext_cap=0.20, max_risk_pct=0.10, max_notional_pct=0.20, **LIVE_SCALED)
    a, b = [], []
    oa = R94.backtest(P, None, ledger=a, **kw)
    ob = R94.backtest(P, None, ledger=b, event_log=[], log_fills=True, **kw)
    assert json.dumps([oa, a], sort_keys=True, default=str) == json.dumps([ob, b], sort_keys=True, default=str)


def test_cron_writes_the_tranches_with_the_event_log_on_the_uncapped_run_only():
    src = (ROOT / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")
    assert "event_log=elog_all, log_fills=True" in src
    assert src.count("log_fills=True") == 1                       # the Rs 10L book's stream is unchanged
    assert src.index("    write_call_tranches(sd, led_all") < src.index("    write_issued_calls(sd, envelope")
    wf = (ROOT / ".github" / "workflows" / "cron-bhanushali-scanner.yml").read_text(encoding="utf-8")
    assert "opt results/call_tranches.json" in wf


def test_writer_failure_never_raises(tmp_path):
    import run_bhanushali_cron as C
    assert C.write_call_tranches(tmp_path / "missing-dir", [{"bad": 1}], [], {}, {}, "2026-11-27") is False


def test_health_ambers_when_tranches_are_missing_or_behind(tmp_path):
    import json
    import scan_health as SH
    ref = tmp_path / "s.json"; ref.write_text(json.dumps({"generated_at": "2026-12-04"}), encoding="utf-8")
    assert SH.check_call_tranches(tmp_path / "none.json", ref).status == SH.AMBER
    ct = tmp_path / "ct.json"; ct.write_text(json.dumps({"as_of": "2026-11-27"}), encoding="utf-8")
    assert SH.check_call_tranches(ct, ref).status == SH.AMBER
    ct.write_text(json.dumps({"as_of": "2026-12-04"}), encoding="utf-8")
    assert SH.check_call_tranches(ct, ref).status == SH.GREEN
