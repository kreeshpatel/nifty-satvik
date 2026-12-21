"""results/paper_trades_10l.jsonl — the Rs 10L paper book's closed trades, append-only (owner 2026-11-28)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import paper_trades_10l as PT  # noqa: E402

REC = {"tkr": "X", "entry_date": "2026-11-02", "entry": 100.0, "stop0": 90.0, "exit_date": "2026-11-16",
       "exit_px": 95.0, "reason": "stop", "R": -0.5, "net_pnl": -1000.0, "held_weeks": 2}


def test_lines_are_never_rewritten_and_a_disagreement_is_a_restatement_line(tmp_path):
    f = tmp_path / PT.OUT_FILE
    assert PT.write_from_scan(tmp_path, [REC], "2026-11-20") == {"appended": 1, "restatements": 0}
    first = f.read_bytes()
    assert PT.write_from_scan(tmp_path, [REC], "2026-11-27") == {"appended": 0, "restatements": 0}
    assert f.read_bytes() == first                                   # a re-run writes nothing
    changed = dict(REC, exit_px=94.0, R=-0.6)
    assert PT.write_from_scan(tmp_path, [changed], "2026-12-04") == {"appended": 0, "restatements": 1}
    assert f.read_bytes().startswith(first)                          # the original bytes are untouched
    lines = PT.read_lines(f)
    assert lines[0]["exit_price"] == 95.0 and lines[0]["provenance"] == "recorded"
    assert lines[1]["kind"] == "restatement" and lines[1]["new"] == {"exit_price": 94.0, "r_multiple": -0.6}
    assert PT.write_from_scan(tmp_path, [changed], "2026-12-11")["restatements"] == 0   # logged once


def test_rebuild_dropping_a_trade_never_deletes_it(tmp_path):
    PT.write_from_scan(tmp_path, [REC], "2026-11-20")
    PT.write_from_scan(tmp_path, [], "2026-11-27")
    assert list(PT.trades_written(tmp_path / PT.OUT_FILE)) == ["X:2026-11-02"]


def test_backfill_marks_inferred_and_matches_exits_only_on_same_fill(tmp_path):
    a = tmp_path / "archive"
    for name, pos in (("2026-11-06", {"X": {"entry_date": "2026-11-02", "entry_price": 100.0, "shares": 10, "atr_stop": 90}}),
                      ("2026-11-13", {"Y": {"entry_date": "2026-11-09", "entry_price": 50.0, "shares": 5, "atr_stop": 45}}),
                      ("2026-11-20", {"Z": {"entry_date": "2026-11-16", "entry_price": 20.0, "shares": 1, "atr_stop": 18}})):
        (a / name).mkdir(parents=True)
        (a / name / "paper_portfolio_weekly.json").write_text(json.dumps({"positions": pos}), encoding="utf-8")
    ledger = [{"ticker": "X", "signal_date": "2026-11-02", "entry": 100.0, "status": "HIT_STOP", "close_date": "2026-11-09",
               "close_price": 95.0, "exit_reason": "stop", "r_multiple": -0.5},
              {"ticker": "Y", "signal_date": "2026-11-09", "entry": 51.0, "status": "HIT_STOP"}]   # different fill
    rows = {r["ticker"]: r for r in PT.rows_from_archives(a, {"positions": {"Z": {"entry_date": "2026-11-16"}}}, ledger)}
    assert set(rows) == {"X", "Y"}                                   # Z is still held: not a closed trade
    assert rows["X"]["provenance"] == "inferred" and rows["X"]["exit_source"] == "signal_ledger_match"
    assert rows["X"]["exit_price"] == 95.0
    assert rows["Y"]["exit_source"] is None and rows["Y"]["exit_price"] is None
    # a recorded line later lands beside an inferred one as a restatement, never over it
    f = tmp_path / PT.OUT_FILE
    PT.append(f, list(rows.values()), "2026-11-20")
    PT.append(f, PT.rows_from_engine([dict(REC, exit_px=96.0)]), "2026-11-27")
    first = PT.trades_written(f)["X:2026-11-02"]
    assert first["provenance"] == "inferred" and first["exit_price"] == 95.0


def test_cron_appends_after_the_history_and_never_aborts(tmp_path, monkeypatch):
    import run_bhanushali_cron as CR
    assert CR.write_paper_trades(tmp_path, [REC], "2026-11-20") is True
    monkeypatch.setattr(PT, "write_from_scan", lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    assert CR.write_paper_trades(tmp_path, [REC], "2026-11-20") is False
    src = Path(CR.__file__).read_text(encoding="utf-8")
    main_src = src[src.index("def main("):]
    assert "write_paper_trades(sd, led_paper, generated_at)" in main_src
    assert main_src.index("signals_history_weekly.json\").write_text") < main_src.index("write_paper_trades(")


def test_committed_file_is_well_formed():
    lines = PT.read_lines(FROZEN / "results" / PT.OUT_FILE)
    trades = [r for r in lines if r.get("kind") == "trade"]
    assert trades and len({r["trade_id"] for r in trades}) == len(trades)
    assert all(r["provenance"] in ("recorded", "inferred") for r in trades)


def test_unmatched_backfill_keeps_exit_null_with_the_reason_and_a_mismatch_line(tmp_path):
    a = tmp_path / "archive" / "2026-11-13"
    a.mkdir(parents=True)
    (a / "paper_portfolio_weekly.json").write_text(json.dumps({"positions": {
        "Y": {"entry_date": "2026-11-09", "entry_price": 50.0, "shares": 5, "atr_stop": 45}}}), encoding="utf-8")
    ledger = [{"ticker": "Y", "signal_date": "2026-11-09", "entry": 49.9, "status": "HIT_STOP"}]
    (row,) = PT.rows_from_archives(tmp_path / "archive", {"positions": {}}, ledger)
    assert row["exit_date"] is None and row["exit_price"] is None and row["r_multiple"] is None
    assert row["exit_reason"] == "exit_unknown: archived fill matches no ledger row"
    assert "same fill date" in row["mismatch"] and "49.9" in row["mismatch"]


def test_a_recorded_exit_later_restates_an_unknown_one_without_touching_it(tmp_path):
    f = tmp_path / PT.OUT_FILE
    PT.append(f, [{"trade_id": "X:2026-11-02", "ticker": "X", "entry_date": "2026-11-02", "entry": 100.0,
                   "exit_price": None, "exit_reason": PT.EXIT_UNKNOWN, "provenance": "inferred"}], "2026-11-20")
    first = f.read_bytes()
    PT.append(f, PT.rows_from_engine([REC]), "2026-11-27")
    assert f.read_bytes().startswith(first)
    cur = PT.trades_current(f)["X:2026-11-02"]
    assert cur["exit_price"] == 95.0 and cur["exit_reason"] == "stop"


def test_committed_unknown_exits_are_kept_with_a_reason():
    trades = [r for r in PT.read_lines(FROZEN / "results" / PT.OUT_FILE) if r.get("kind") == "trade"]
    unknown = [r for r in trades if r.get("exit_source") is None]
    assert all(r["exit_price"] is None and r["exit_reason"] == PT.EXIT_UNKNOWN and r.get("mismatch") for r in unknown)
