"""prod-fix 2026-12-06 (owner go-ahead, fault register row 33): one corporate-action basis per call.

The vendor back-adjusts history for a bonus or split, so the engine's fill sits on the post-event basis while the
card was printed on the pre-event basis. The record writer must restate every price field of the card (band, card
entry, stop, target, buy zone, no-chase), the pre-event dividends and the raw exchange closes by the SAME factor, at
the exchange ex-date. TECHM:2026-10-16 (1:1 bonus, ex 2026-11-30; the vendor began adjusting on 2026-11-17) showed a
fill of 872.78 beside an un-restated stop of 1,611 before this fix.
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

import ca_restate as CR  # noqa: E402
import call_tranches as CT  # noqa: E402
import issued_calls as IC  # noqa: E402

EV = {"TECHM": [{"ex_date": "2026-11-30", "factor": 0.5, "subject": "Bonus 1:1"}]}
CARD = {"ticker": "TECHM", "signal_date": "2026-10-16", "buy_window_until": "2026-10-23", "status": "FRESH",
        "tier": "signal", "entry": 1790.0, "entry_low": 1442.5, "entry_high": 1797.0, "stop": 1611.0, "target": 2148.0,
        "buy_zone_low": 1790.0, "buy_zone_high": 1797.0, "no_chase_above": 1843.7, "ext_pct_over_sma44": 19.67,
        "crs_rank": 0.2469, "grade": "A"}
# the engine's fill, on the vendor's post-bonus basis (1,745.57 / 2)
LEDGER = [{"ticker": "TECHM", "signal_date": "2026-10-19", "entry": 872.7833, "status": "ACTIVE",
           "current_price": 913.9}]
DIVS = {"TECHM": [("2026-10-23", 15.0), ("2026-12-10", 4.0)]}


def _rows(prior=None, events=EV):
    snaps = [("2026-10-16", {"signals": [CARD]})]
    rec = IC.build_record(snaps, LEDGER, "2026-12-04", prior, dividends=CR.restate_dividends(DIVS, events),
                          ca_events=events)
    return {r["id"]: r for r in rec["rows"]}


def test_register_event_uses_the_exchange_ex_date_and_nominal_factor():
    ev = CR.load_events("2026-12-04")["TECHM"]
    assert [(e["ex_date"], e["factor"]) for e in ev] == [("2026-11-30", 0.5)]
    assert "TECHM" not in CR.load_events("2026-11-27")           # before the ex-date nothing is restated
    assert "HEG" not in CR.load_events("2026-12-04")             # a demerger the vendor left unadjusted


def test_every_price_field_uses_one_factor_and_one_ex_date():
    r = _rows()["TECHM:2026-10-16"]
    note, orig = r["ca_restated"], r["ca_issued_prices"]
    assert note["factor"] == 0.5 and note["ex_dates"] == ["2026-11-30"]
    for k in CR.ROW_PRICE_FIELDS:
        assert orig[k] is not None and r[k] == round(orig[k] * 0.5, 2), k
    assert (r["stop"], r["card_entry"], r["buy_zone_low"], r["target"]) == (805.5, 895.0, 895.0, 1074.0)


def test_no_fill_sits_at_or_below_its_stop_because_of_restatement():
    r = _rows()["TECHM:2026-10-16"]
    assert r["fill_price"] > r["stop"] and r["stop0"] == 805.5
    assert 0 < r["risk_at_entry_pct"] < 10                        # was -84.58 on the mixed basis


def test_pre_event_dividend_is_per_post_event_share():
    assert CR.restate_dividends(DIVS, EV)["TECHM"] == [("2026-10-23", 7.5), ("2026-12-10", 4.0)]
    r = _rows()["TECHM:2026-10-16"]
    assert r["dividends_ps"] == 7.5


def test_restatement_is_applied_once_across_weekly_rebuilds():
    before = _rows(events={})                                     # the record as written before the ex-date
    first = _rows(prior=list(before.values()))
    again = _rows(prior=list(first.values()))["TECHM:2026-10-16"]
    assert again["stop"] == 805.5 and again["ca_issued_prices"]["stop"] == 1611.0
    assert sum(1 for h in again["state_history"] if h.get("restated")) == 1   # logged once, visible, never compounded


def test_without_an_event_the_card_is_untouched():
    r = _rows(events={})["TECHM:2026-10-16"]
    assert r["stop"] == 1611.0 and r.get("ca_restated") is None


def test_raw_exchange_closes_before_the_ex_date_are_restated_once():
    closes = [["2026-11-27", 1813.9], ["2026-11-30", 950.5]]
    assert CR.restate_closes(closes, EV["TECHM"]) == [["2026-11-27", 906.95], ["2026-11-30", 950.5]]
    rec = {"trades": [{"ticker": "TECHM", "entry_date": "2026-10-19", "close_source": "bhavcopy",
                       "closes": [list(c) for c in closes]}]}
    assert CT.restate_committed(rec, EV) == 1 and CT.restate_committed(rec, EV) == 0
    assert rec["trades"][0]["closes"][0] == ["2026-11-27", 906.95]


def test_committed_record_is_on_one_basis():
    rec = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    for r in rec["rows"]:
        note = r.get("ca_restated")
        if note:
            f = note["factor"]
            for k in CR.ROW_PRICE_FIELDS:
                o = r["ca_issued_prices"].get(k)
                assert o is None or r[k] == round(o * f, 2), (r["id"], k)
        if r["state"] in ("FILLED", "EXITED") and r.get("stop") is not None:
            assert float(r["fill_price"]) > float(r["stop"]), r["id"]
    tr = json.loads((FROZEN / "results" / "call_tranches.json").read_text(encoding="utf-8"))
    t = [x for x in tr["trades"] if x["trade_id"] == "TECHM:2026-10-19"][0]
    assert t["closes_ca_restated"] == ["2026-11-30"]
    assert max(c for _, c in t["closes"]) < 1.2 * t["entry"]      # no raw pre-bonus close left
