"""The issued-calls record (results/issued_calls.json) — scripts/issued_calls.py and its cron hook.

Synthetic two-week archive: week 1 issues A (filled, still held), B (window closed, never filled) and C
(filled, then frozen by the engine's corporate-action hold); week 2 issues D, whose window is still open.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import issued_calls as IC  # noqa: E402

from frozen import redirect as _frozen_redirect  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _frozen_inputs():
    """Bot-written inputs are read from the dated frozen copy (tests/frozen.py), never the live file."""
    with pytest.MonkeyPatch.context() as mp:
        _frozen_redirect(mp, IC, IC.CM)
        yield



def _card(t, sd, until, lo, hi, entry, ext=10.0, **kw):
    return dict(ticker=t, signal_date=sd, buy_window_until=until, entry_low=lo, entry_high=hi, entry=entry,
                stop=lo, target=round(entry + 2 * (entry - lo), 2), ext_pct_over_sma44=ext, tier="signal",
                status="FRESH", grade="A", crs_rank=0.1, **kw)


W1 = {"generated_at": "2026-11-13", "signals": [
    _card("A", "2026-11-13", "2026-11-20", 90.0, 110.0, 100.0),
    _card("B", "2026-11-13", "2026-11-20", 90.0, 110.0, 100.0),
    _card("C", "2026-11-13", "2026-11-20", 90.0, 110.0, 100.0),
]}
W2 = {"generated_at": "2026-11-20", "signals": [
    _card("D", "2026-11-20", "2026-11-27", 45.0, 55.0, 50.0),
    # the week-1 fills now show as HOLDING cards: never counted as issued again
    {"ticker": "A", "status": "ACTIVE", "signal_date": "2026-11-16", "bought_date": "2026-11-16", "tier": "signal"},
    {"ticker": "C", "status": "ACTIVE", "signal_date": "2026-11-16", "bought_date": "2026-11-16", "tier": "signal",
     "ca_hold": {"date": "2026-11-19", "leg": "open", "move_pct": -50.0}},
]}
LEDGER = [
    {"ticker": "A", "signal_date": "2026-11-16", "status": "ACTIVE", "entry": 100.0, "current_price": 104.0,
     "close_price": 104.0, "stop": 90.0},
    {"ticker": "C", "signal_date": "2026-11-16", "status": "ACTIVE", "entry": 100.0, "current_price": 50.0,
     "close_price": 50.0, "stop": 90.0},
]
# B's window: every open is above the band -> outside_band
OPENS = {"B": [("2026-11-16", 112.0), ("2026-11-17", 113.0), ("2026-11-18", 115.0), ("2026-11-19", 111.0),
               ("2026-11-20", 120.0)]}
DIVS = {"A": [("2026-11-18", 2.0), ("2026-11-10", 9.0)]}      # the 11-10 one is before the fill: not counted
SNAPS = [("2026-11-13", W1), ("2026-11-20", W2)]


def _rows(**kw):
    args = dict(opens=OPENS, dividends=DIVS, ca_pending=IC._ca_pending(W2))
    args.update(kw)
    return {r["ticker"]: r for r in IC.build_rows(SNAPS, LEDGER, "2026-11-20", **args)}


def test_one_row_per_issued_card_and_holding_cards_are_not_issues():
    rows = _rows()
    assert sorted(rows) == ["A", "B", "C", "D"]
    assert rows["A"]["issued_date"] == "2026-11-13"            # the Friday card, not the Monday fill
    assert rows["A"]["buy_window_start"] == "2026-11-16" and rows["A"]["buy_window_end"] == "2026-11-20"


def test_filled_row_joins_the_ledger_fill_and_dividends_after_entry():
    a = _rows()["A"]
    assert a["state"] == "FILLED" and a["entry_date"] == "2026-11-16" and a["fill_price"] == 100.0
    assert a["price_return_pct"] == 4.0
    assert a["dividends_ps"] == 2.0                             # only the ex-date inside (entry, as_of]
    assert a["total_return_pct"] == 6.0
    assert a["sessions"] == 5                                   # Mon 16 .. Fri 20 Nov 2026, inclusive
    assert a["corporate_action_pending"] is False


def test_not_filled_row_carries_a_reason_and_no_return():
    b = _rows()["B"]
    assert b["state"] == "NOT_FILLED" and b["not_filled_reason"] == "outside_band"
    assert b["price_return_pct"] is None and b["total_return_pct"] is None and b["entry_date"] is None


def test_ca_hold_marks_the_row_pending():
    c = _rows()["C"]
    assert c["state"] == "FILLED" and c["corporate_action_pending"] is True and c["ca_hold"]["move_pct"] == -50.0


def test_current_week_is_window_open():
    assert _rows()["D"]["state"] == "WINDOW_OPEN"


def test_averages_exclude_not_filled_and_ca_pending():
    s = IC.summarize(list(_rows().values()))
    assert (s["issued"], s["filled"], s["not_filled"], s["window_open"]) == (4, 2, 1, 1)
    assert s["fill_rate_pct"] == pytest.approx(66.7)           # 2 / (2 + 1); D undecided
    assert s["n_in_averages"] == 1                              # C (CA pending) and B (not filled) left out
    assert s["avg_price_return_pct"] == 4.0 and s["avg_total_return_pct"] == 6.0


@pytest.mark.parametrize("opens,expected", [
    ([("2026-11-16", 91.0)], "guard_refused"),                  # in band, under the cap (92.3), still no fill
    ([("2026-11-16", 109.0)], "no_chase_breached"),             # in band but > SMA x 1.2 (SMA = 100/1.3)
    ([("2026-11-16", 89.0), ("2026-11-17", 110.0)], "outside_band"),   # band edges are exclusive
    ([], "unknown"),
])
def test_not_filled_reason_vocabulary(opens, expected):
    card = _card("X", "2026-11-13", "2026-11-20", 90.0, 110.0, 100.0, ext=30.0)
    assert IC.classify_not_filled(card, opens, "2026-11-16", "2026-11-20") == expected


def test_rows_are_never_deleted_and_issued_fields_never_change():
    first = IC.build_record(SNAPS, LEDGER, "2026-11-20", None, opens=OPENS)
    # next week: the week-1 archive is gone (or unreadable), A has exited, and a re-run re-printed B's band
    w1_reprint = {"generated_at": "2026-11-13", "signals": [_card("B", "2026-11-13", "2026-11-20", 1.0, 2.0, 1.5)]}
    ledger2 = [dict(LEDGER[0], status="HIT_STOP", close_price=95.0, close_date="2026-11-24", exit_reason="stop",
                    r_multiple=-0.5)] + LEDGER[1:]
    second = IC.build_record([("2026-11-13__rerun", w1_reprint), ("2026-11-20", W2)], ledger2, "2026-11-27",
                             first["rows"])
    ids1 = {r["id"] for r in first["rows"]}
    ids2 = {r["id"] for r in second["rows"]}
    assert ids1 <= ids2                                         # never deleted
    by2 = {r["id"]: r for r in second["rows"]}
    for r in first["rows"]:
        for k in IC.ISSUED_FIELDS:
            assert by2[r["id"]][k] == r[k], (r["id"], k)        # frozen at first publication
    a = by2["A:2026-11-13"]
    assert a["state"] == "EXITED" and a["exit_reason"] == "stop" and a["r_multiple"] == -0.5
    assert [h["state"] for h in a["state_history"]] == ["FILLED", "EXITED"]
    assert by2["B:2026-11-13"]["not_filled_reason"] == "outside_band"   # a blind re-run keeps a measured reason


def test_merge_keeps_rows_missing_from_a_new_build():
    prior = IC.build_record(SNAPS, LEDGER, "2026-11-20", None)["rows"]
    out = IC.merge_append_only(prior, [], "2026-11-27")
    assert [r["id"] for r in out] == [r["id"] for r in prior]


def test_write_from_scan_appends_the_current_envelope(tmp_path):
    (tmp_path / "archive" / "2026-11-13").mkdir(parents=True)
    (tmp_path / "archive" / "2026-11-13" / "signals_today_weekly.json").write_text(json.dumps(W1), encoding="utf-8")
    P = {"B": {"dates": [d for d, _ in OPENS["B"]], "o": [o for _, o in OPENS["B"]]}}
    plog = [{"date": "2026-11-16", "tkr": "A", "entry": 100.0}, {"date": "2026-11-17", "tkr": "A", "entry": 100.0}]
    rec = IC.write_from_scan(tmp_path, W2, LEDGER, "2026-11-20", P, plog)
    on_disk = json.loads((tmp_path / IC.OUT_FILE).read_text(encoding="utf-8"))
    assert on_disk["summary"] == rec["summary"] and rec["summary"]["issued"] == 4
    rows = {r["ticker"]: r for r in on_disk["rows"]}
    assert rows["D"]["first_seen_in"] == "current" and rows["B"]["not_filled_reason"] == "outside_band"
    assert rows["A"]["book_10l_held"] is True and rows["C"]["book_10l_held"] is False


def test_book_10l_entries_splits_on_gap_or_new_fill():
    import pandas as pd
    df = pd.DataFrame({"date": ["2026-11-02", "2026-11-03", "2026-11-20", "2026-11-23", "2026-11-24"],
                       "tkr": ["X"] * 5, "entry": [100.0, 100.0, 100.0, 120.0, 120.0]})
    assert IC.book_10l_entries(df) == {("X", "2026-11-02"), ("X", "2026-11-20"), ("X", "2026-11-23")}


# ── the cron hook ─────────────────────────────────────────────────────────────────────────────────────
def test_cron_writes_the_record_after_history_and_never_aborts(tmp_path, monkeypatch):
    import run_bhanushali_cron as CR
    assert CR.write_issued_calls(tmp_path, {"signals": []}, [], "2026-11-20", {}, []) is True
    assert (tmp_path / IC.OUT_FILE).exists()

    def boom(*a, **k):
        raise KeyError("x")
    monkeypatch.setattr(IC, "write_from_scan", boom)
    assert CR.write_issued_calls(tmp_path, {}, [], "2026-11-20", {}, []) is False     # no exception escapes
    src = Path(CR.__file__).read_text(encoding="utf-8")
    main_src = src[src.index("def main("):]
    assert "write_issued_calls(sd, envelope, sig_hist, generated_at, P, plog)" in main_src
    assert main_src.index("signals_history_weekly.json\").write_text") < main_src.index("write_issued_calls(")


def test_committed_record_is_consistent():
    rec = json.loads((FROZEN / "results" / IC.OUT_FILE).read_text(encoding="utf-8"))
    rows = rec["rows"]
    assert len({r["id"] for r in rows}) == len(rows)
    assert all(r["state"] in IC.STATES for r in rows)
    assert all(r["not_filled_reason"] in IC.REASONS for r in rows if r["state"] == "NOT_FILLED")
    assert all(r["price_return_pct"] is None for r in rows if r["state"] in ("NOT_FILLED", "WINDOW_OPEN"))
    assert rec["summary"] == IC.summarize(rows)


def test_book_10l_join_flags_unrecorded_exits_and_counts_a_not_filled_call_as_taken():
    trades = {"B:2026-11-17": {"trade_id": "B:2026-11-17", "ticker": "B", "entry_date": "2026-11-17", "entry": 100.0,
                               "exit_price": None, "exit_reason": "exit_unknown: archived fill matches no ledger row"},
              "A:2026-11-16": {"trade_id": "A:2026-11-16", "ticker": "A", "entry_date": "2026-11-16", "entry": 100.0,
                               "exit_price": 95.0, "exit_reason": "stop"}}
    rows = _rows(book_10l=set(), paper_trades=trades)
    assert rows["B"]["state"] == "NOT_FILLED" and rows["B"]["book_10l_held"] is True
    assert rows["B"]["book_10l_exit_unrecorded"] is True and rows["B"]["book_10l"][0]["exit_recorded"] is False
    assert rows["A"]["book_10l_exit_unrecorded"] is False
    assert rows["C"]["book_10l_held"] is False and rows["C"]["book_10l"] is None


def test_a_released_ca_hold_unpends_the_row_and_its_return_enters_the_averages():
    """APLAPOLLO 2026-11-29 (#224, GENUINE_MOVE): once the scan stops publishing ca_hold, the row shows its return."""
    first = IC.build_record(SNAPS, LEDGER, "2026-11-20", None, ca_pending=IC._ca_pending(W2))
    assert {r["ticker"]: r for r in first["rows"]}["C"]["corporate_action_pending"] is True
    w2_released = {"generated_at": "2026-11-27", "signals": [dict(s) for s in W2["signals"] if s["ticker"] != "C"]
                   + [{"ticker": "C", "status": "HIT_STOP", "signal_date": "2026-11-16", "bought_date": "2026-11-16",
                       "tier": "signal"}]}
    ledger = [LEDGER[0], dict(LEDGER[1], status="HIT_STOP", close_price=48.0, close_date="2026-11-30",
                              exit_reason="stop", r_multiple=-5.2)]
    second = IC.build_record([("2026-11-13", W1), ("2026-11-27", w2_released)], ledger, "2026-11-30", first["rows"],
                             ca_pending=IC._ca_pending(w2_released))
    c = {r["ticker"]: r for r in second["rows"]}["C"]
    assert c["corporate_action_pending"] is False and c["ca_hold"] is None
    assert c["state"] == "EXITED" and c["price_return_pct"] == -52.0 and c["r_multiple"] == -5.2
    assert second["summary"]["n_in_averages"] == 2               # A and now C


def test_no_chase_price_is_the_card_sma_times_the_cap_and_matches_the_classifier():
    # entry 100 at 10% over the SMA -> SMA 90.909...; cap 20% -> 109.09
    assert IC.no_chase_price({"entry": 100.0, "ext_pct_over_sma44": 10.0}) == 109.09
    assert IC.no_chase_price({"entry": 100.0, "ext_pct_over_sma44": None}) is None
    rows = _rows()
    assert rows["D"]["no_chase_price"] == round(50.0 / 1.10 * 1.20, 2)
    # an open just above the displayed level is the one the classifier calls no_chase_breached
    lvl = rows["B"]["no_chase_price"]
    assert IC.classify_not_filled(W1["signals"][1], [("2026-11-16", lvl + 0.02)], "2026-11-16", "2026-11-20") \
        == "no_chase_breached"
    assert IC.classify_not_filled(W1["signals"][1], [("2026-11-16", lvl - 0.02)], "2026-11-16", "2026-11-20") \
        == "guard_refused"


def test_vendor_quarantine_flag_reads_the_quarantine_record_and_the_scan_suspects(tmp_path):
    (tmp_path / "data_quarantine.json").write_text(json.dumps(
        {"quarantined": [{"ticker": "B", "action": "excluded_from_new_signals"}]}), encoding="utf-8")
    names = IC.quarantined_names(tmp_path, {"quarantined": ["D"]})
    assert names == {"B", "D"}
    assert IC.quarantined_names(tmp_path / "missing") == set()
    rows = {r["ticker"]: r for r in IC.build_rows([("w1", W1), ("w2", W2)], LEDGER, "2026-11-20", quarantined=names)}
    assert rows["B"]["vendor_data_quarantined"] and rows["D"]["vendor_data_quarantined"]
    assert not rows["A"]["vendor_data_quarantined"]


def test_display_fields_do_not_change_the_summary():
    base = IC.summarize(list(_rows().values()))
    flagged = IC.summarize(list(_rows(quarantined={"A", "B"}).values()))
    assert base == flagged


def test_window_open_rows_list_their_nse_sessions():
    rows = _rows()
    # NSE calendar, not weekdays: 2026-11-24 is an exchange holiday
    assert rows["D"]["window_sessions"] == ["2026-11-23", "2026-11-25", "2026-11-26", "2026-11-27"]
    assert rows["A"]["window_sessions"] is None and rows["B"]["window_sessions"] is None


def test_annotation_is_append_only_and_never_changes_a_trade(tmp_path):
    import paper_trades_10l as PT
    f = tmp_path / "pt.jsonl"
    PT.append(f, [{"trade_id": "A:2026-01-05", "ticker": "A", "entry": 10.0, "exit_price": 11.0, "provenance": "inferred"}], "2026-01-10")
    before = f.read_text(encoding="utf-8")
    kw = dict(trade_id="A:2026-01-05", ticker="A", entry_date="2026-01-05", code="vendor_price_entry", note="n", evidence={}, as_of="2026-01-11")
    assert PT.annotate(f, **kw) is True and PT.annotate(f, **kw) is False        # idempotent
    after = f.read_text(encoding="utf-8")
    assert after.startswith(before) and after.count("\n") == before.count("\n") + 1
    assert PT.trades_current(f)["A:2026-01-05"]["exit_price"] == 11.0
    assert [a["code"] for a in PT.annotations_from_lines(PT.read_lines(f))] == ["vendor_price_entry"]
    with pytest.raises(ValueError):
        PT.annotate(f, **{**kw, "code": "made_up"})


def test_committed_graphite_annotation_is_present():
    import paper_trades_10l as PT
    notes = PT.annotations_from_lines(PT.read_lines(FROZEN / "results" / "paper_trades_10l.jsonl"))
    g = [a for a in notes if a["trade_id"] == "GRAPHITE:2026-11-20"]
    assert len(g) == 1 and "halved price" in g[0]["note"]
    assert g[0]["evidence"]["ticket_pre_error"] > g[0]["evidence"]["cash"] >= g[0]["evidence"]["ticket_vendor"]
