"""C3 / C4 / C6 (owner 2026-12-08): held names are logged, not re-issued; every not-taken call carries a reason whose basis
is stated; the committed record has no unexplained null in a required field."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import issued_calls as IC  # noqa: E402

ALWAYS = ("ticker", "issued_date", "buy_window_start", "buy_window_end", "band_low", "band_high", "card_entry", "stop",
          "target", "crs_rank", "ext_pct_over_sma44", "grade", "sector", "state")
FILLED = ("entry_date", "fill_price", "stop0", "risk_at_entry_pct", "bench_return_pct", "excess_return_pct", "atr13_signal", "r_hybrid")
NOT_FILLED = ("not_filled_reason", "not_filled_detail", "not_filled_basis")


def _row(**k):
    r = {"id": "X:2026-12-04", "ticker": "X", "state": "NOT_FILLED", "not_filled_reason": "outside_band", "band_low": 90.0,
         "not_filled_detail": "d", "buy_window_start": "2026-12-07", "buy_window_end": "2026-12-11", "card_entry": 100.0}
    return {**r, **k}


def _nulls(rows, declared):
    out = []
    for r in rows:
        if r.get("excluded") == "outcome not recorded":        # declared in data/call_fills_restated.csv
            assert r["state"] == "FILLED" and r["fill_restated"]["mode"] == "outcome_lost" and r["net_inr"] is None
            continue
        need = ALWAYS + (FILLED if r["state"] in ("FILLED", "EXITED") else NOT_FILLED if r["state"] == "NOT_FILLED" else ())
        out += [(r["id"], f) for f in need if r.get(f) is None and (r["id"], f) not in declared]
    return out


def test_the_committed_record_is_complete_or_says_why_not():
    rows = json.loads((FROZEN / "results" / IC.OUT_FILE).read_text(encoding="utf-8"))["rows"]
    fills = IC._read_notes(IC.FILLS_FILE)
    assert fills and IC._read_notes(IC.REASONS_FILE), "the two registers must be committed (data/* is gitignored)"
    assert all(f["value"] != "" or f["basis"].startswith("unrecoverable") for f in fills)
    declared = {(f["id"], f["field"]) for f in fills if f["value"] == ""}
    assert _nulls(rows, declared) == []
    broken = [dict(rows[0], crs_rank=None)] + rows[1:]
    assert _nulls(broken, declared) == [(rows[0]["id"], "crs_rank")], "the check must see a new null"


def test_reconstructed_reasons_are_labelled_and_never_change_the_state():
    rows = [_row(), _row(id="Y:2026-12-04", ticker="Y"), _row(id="Z:2026-12-04", ticker="Z"), _row(id="F", state="FILLED")]
    IC.apply_reasons(rows, [{"id": "X:2026-12-04", "reason": "signal_withdrawn", "detail": "why"}],
                     {"Y:2026-12-04": {"rule": "no_chase_breached", "detail": "seen live"}})
    assert [r["not_filled_basis"] for r in rows] == ["reconstructed", "at_decision", "classified", None]
    assert rows[0]["not_filled_detail"] == "Reconstructed: why" and rows[1]["not_filled_reason"] == "no_chase_breached"
    assert [r["state"] for r in rows] == ["NOT_FILLED"] * 3 + ["FILLED"]


def test_a_fill_never_overwrites_a_value_and_survives_a_rerun():
    fill = [{"id": "X:2026-12-04", "field": "ext_pct_over_sma44", "value": "8.0", "basis": "reconstructed"}]
    a, b = _row(ext_pct_over_sma44=None), _row(ext_pct_over_sma44=9.5)
    for _ in range(2):
        IC.apply_fills([a, b], fill)
        assert a["ext_pct_over_sma44"] == 8.0 and a["filled_fields"] == {"ext_pct_over_sma44": "reconstructed"}
        assert b["ext_pct_over_sma44"] == 9.5 and b["filled_fields"] is None


def test_decisions_are_logged_once_with_rule_inputs_and_date(tmp_path):
    p = tmp_path / "d.jsonl"
    rows = [_row(not_filled_basis="classified"), _row(id="OLD", not_filled_basis="classified", buy_window_end="2026-11-13"),
            _row(id="R", not_filled_basis="reconstructed")]
    opens = {"X": [("2026-12-04", 1.0), ("2026-12-07", 120.0), ("2026-12-14", 2.0)]}
    held = [{"ticker": "H", "signal_date": "2026-12-11", "held_since": "2026-11-30", "crs_rank": 0.1}]
    assert IC.log_decisions(p, rows, opens, held, "2026-12-11") == 2
    assert IC.log_decisions(p, rows, opens, held, "2026-12-18") == 0, "a decision is written once"
    d = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]
    assert d[0]["rule"] == "outside_band" and d[0]["inputs"]["opens"] == [["2026-12-07", 120.0]] and d[0]["decided_at"] == "2026-12-11"
    assert d[1]["id"] == "H:2026-12-11" and d[1]["outcome"] == "already_held"
    assert list(IC.load_decisions(p)) == ["X:2026-12-04"]


def test_a_held_name_that_signals_again_is_listed_as_held():
    dates = pd.to_datetime(["2026-12-10", "2026-12-11"])
    P = {t: {"dates": dates, "last_signal": ls} for t, ls in
         (("H", {"fri_idx": 1, "rank": 0.1}), ("N", {"fri_idx": 1, "rank": 0.2}), ("Q", None))}
    hist = [{"ticker": t, "status": "ACTIVE", "signal_date": "2026-11-30"} for t in ("H", "Q")]
    assert [h["ticker"] for h in IC.held_signals(P, hist, {"signals": []})] == ["H"]


def test_no_archived_scan_ever_published_a_name_held_from_an_earlier_week():
    """C3's premise checked on the record: GRAPHITE 2026-08-07 was not held when it was published."""
    dup = []
    for d in sorted((FROZEN / "results" / "archive").iterdir()):
        if not (d / "signals_today_weekly.json").exists() or not (d / "signals_history_weekly.json").exists():
            continue
        held = {h["ticker"]: str(h["signal_date"])[:10] for h in json.loads((d / "signals_history_weekly.json").read_text(encoding="utf-8"))
                if h.get("status") == "ACTIVE"}
        for s in json.loads((d / "signals_today_weekly.json").read_text(encoding="utf-8"))["signals"]:
            if s.get("status") == "FRESH" and held.get(s["ticker"], "9999") <= s["signal_date"]:
                dup.append((d.name, s["ticker"], held[s["ticker"]]))
    assert dup == []


def test_restated_fills_follow_the_published_card_and_a_lost_outcome_stays_out_of_every_average():
    """HEG and GRAPHITE (owner 2026-12-14, fault row 41)."""
    rec = json.loads((FROZEN / "results" / IC.OUT_FILE).read_text(encoding="utf-8"))
    rows = {r["id"]: r for r in rec["rows"]}
    g, h = rows["GRAPHITE:2026-08-07"], rows["HEG:2026-07-24"]
    assert (g["entry_date"], g["fill_price"], g["stop0"], g["accounting_basis"]) == ("2026-08-10", 710.0, 654.35, "tranches")
    assert (h["state"], h["entry_date"], h["fill_price"], h["excluded"]) == ("FILLED", "2026-07-27", 650.0, "outcome not recorded")
    assert h["r_hybrid"] is None and h["price_return_pct"] is None
    assert rec["summary"]["n_in_averages"] == rec["summary"]["filled"] - rec["summary"]["outcome_lost"]


def test_a_lost_outcome_survives_a_rebuild_and_a_found_fill_wins():
    card = {"ticker": "X", "signal_date": "2026-12-04", "buy_window_until": "2026-12-11", "status": "FRESH", "tier": "signal",
            "entry": 100.0, "entry_low": 90.0, "entry_high": 110.0, "stop": 90.0, "target": 120.0, "ext_pct_over_sma44": 5.0}
    snaps = [("2026-12-04", {"signals": [card]})]
    note = [{"id": "X:2026-12-04", "mode": "outcome_lost", "entry_date": "2026-12-07", "fill_price": "101.0", "evidence": "e"}]
    r = IC.build_rows(snaps, [], "2026-12-11", restated=note)[0]
    assert (r["state"], r["fill_price"], r["fill_restated"]["mode"]) == ("FILLED", 101.0, "outcome_lost")
    led = [{"ticker": "X", "signal_date": "2026-12-08", "status": "ACTIVE", "entry": 99.0, "current_price": 100.0}]
    r = IC.build_rows(snaps, led, "2026-12-11", restated=note)[0]
    assert r["fill_price"] == 99.0 and r["fill_restated"] is None, "the ledger's own fill is never replaced"
