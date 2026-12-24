"""The call record follows the card (owner 2026-12-06): APLAPOLLO's exit is the 2026-12-07 open, not the 11-30 open.

The engine rebuilds its ledger from inception, so the owner's 2026-11-29 GENUINE_MOVE release of the 2026-11-23
corporate-action hold is replayed as if it had applied on 11-23, and the ledger books the stop exit at the 2026-11-30
open. The live card held the name until the release went live, so its exit is the next weekly open, 2026-12-07.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import issued_calls as IC  # noqa: E402

CARD = {"ticker": "ABC", "signal_date": "2026-08-14", "buy_window_until": "2026-08-21", "status": "FRESH",
        "tier": "signal", "entry": 2090.0, "entry_low": 1900.0, "entry_high": 2100.0, "stop": 1951.7, "target": 2500.0,
        "ext_pct_over_sma44": 10.0}
LEDGER = [{"ticker": "ABC", "signal_date": "2026-08-17", "entry": 2084.97, "status": "HIT_STOP",
           "close_date": "2026-11-30", "close_price": 1554.9, "exit_reason": "stop", "r_multiple": -3.77}]
OV = {"ABC:2026-08-14": {"ledger_exit_date": "2026-11-30", "exit_date": "2026-12-07", "exit_price": 1596.4,
                         "price_source": "bhavcopy open", "reason": "card held until the release went live"}}
TRANCHES = {"trades": [{"trade_id": "ABC:2026-08-17", "ticker": "ABC", "entry_date": "2026-08-17", "entry": 2084.9683,
                        "stop0": 1944.2103, "sh0": 95.9247, "risk0_inr": 13502.17, "engine_cost_entry": 360.0,
                        "status": "CLOSED", "remaining_shares": 0.0, "unrealised_gross": 0.0,
                        "ledger_net_pnl": -51475.13, "ledger_r": -3.766,
                        "tranches": [{"date": "2026-11-30", "price": 1554.9, "shares": 95.9247,
                                      "fraction_of_original": 1.0, "reason": "stop", "gross": -50846.64,
                                      "engine_cost": 268.48}]}]}


def _row(overrides):
    rec = IC.build_record([("2026-08-14", {"signals": [CARD]})], LEDGER, "2026-12-04", None, tranches=TRANCHES,
                          exit_overrides=overrides)
    return rec["rows"][0]


def test_exit_follows_the_card_with_the_hold_week_shown():
    r = _row(OV)
    assert (r["state"], r["exit_date"], r["exit_price"]) == ("EXITED", "2026-12-07", 1596.4)
    c = r["card_exit"]
    assert (c["ledger_exit_date"], c["ledger_exit_price"], c["hold_week_ps"]) == ("2026-11-30", 1554.9, 41.5)
    assert c["booked_after_record_as_of"] is True
    # accounting is on the card's exit: 95.9247 x (1596.40 - 2084.9683)
    assert abs(r["gross_pnl_inr"] - 95.9247 * (1596.4 - 2084.9683)) < 0.05 and r["rule10"] is None


def test_override_needs_the_ledger_exit_it_was_written_against():
    stale = {k: {**v, "ledger_exit_date": "2026-11-23"} for k, v in OV.items()}
    r = _row(stale)
    assert (r["exit_date"], r["exit_price"], r["card_exit"]) == ("2026-11-30", 1554.9, None)


def test_tranche_input_is_not_modified():
    _row(OV)
    assert TRANCHES["trades"][0]["tranches"][0]["date"] == "2026-11-30"


def test_committed_record_books_aplapollo_at_the_12_07_open():
    assert IC.load_exit_overrides()["APLAPOLLO:2026-08-14"]["exit_price"] == 1596.4
    rows = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))["rows"]
    r = [x for x in rows if x["id"] == "APLAPOLLO:2026-08-14"][0]
    assert (r["exit_date"], r["exit_price"], r["card_exit"]["hold_week_ps"]) == ("2026-12-07", 1596.4, 41.5)
