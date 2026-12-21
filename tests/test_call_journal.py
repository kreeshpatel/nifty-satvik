"""Call journal (swing desk step 2): grades each closed call once with the RP-06 grade, never rewrites an entry, and
reports the RP-06 anchor match. Hermetic: synthetic prices, no network."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics"), str(ROOT)]
import call_journal as J  # noqa: E402
from frozen import FROZEN, redirect  # noqa: E402  dated copies of bot-written files


def _px(start="2026-05-01", end="2026-08-31", base=100.0):
    d = pd.bdate_range(start, end)
    c = base + np.arange(len(d)) * 0.0
    return pd.DataFrame({"Open": c, "High": c + 1, "Low": c - 1, "Close": c, "Volume": 2e6}, index=d)


def _row(i="AAA:2026-07-24", exit_price=95.0, reason="stop", r=-1.0):
    return {"id": i, "ticker": i.split(":")[0], "state": "EXITED", "entry_date": "2026-07-27", "fill_price": 100.0,
            "card_entry": 100.0, "stop0": 95.0, "stop": 95.0, "buy_zone_low": 99.0, "buy_zone_high": 101.0,
            "band_low": 99.0, "band_high": 101.0, "size_inr": 200000.0, "exit_date": "2026-08-03",
            "exit_price": exit_price, "exit_reason": reason, "r_multiple": r}


def _tri():
    d = pd.bdate_range("2025-01-01", "2026-08-31")
    return pd.Series(np.linspace(100, 120, len(d)), index=d)


def test_grade_is_the_rp06_grade_unchanged():
    import diag_rp06_post_trade_2026_12 as G
    import diag_stop_forensics_2026_12 as F
    raw = {"AAA": _px()}
    cl, _ = J.load_clusters()
    mine = J.grade_calls([_row()], raw, _tri(), cl)[0]
    ref = G.grade(_row(), {"AAA": G.norm(raw["AAA"])}, _tri(), cl, F.Px(raw))
    for k in ("process_score", "p_in_zone", "p_size_rule", "p_exit_rule", "R", "good_process"):
        assert mine[k] == (ref[k].item() if hasattr(ref[k], "item") else ref[k])


def test_a_call_without_prices_or_tri_cover_is_deferred_not_frozen():
    cl, _ = J.load_clusters()
    assert J.grade_calls([_row()], {}, _tri(), cl) == []                                   # download failed
    assert J.grade_calls([_row()], {"AAA": _px(end="2026-07-31")}, _tri(), cl) == []      # history stops before exit
    assert J.grade_calls([_row()], {"AAA": _px()}, _tri()[:"2026-07-15"], cl) == []       # TRI stops before exit
    g = J.grade_calls([_row()], {"AAA": _px()}, _tri(), cl)[0]
    assert any("cluster share n/a" in n for n in g["notes"])


def test_a_dividend_during_the_hold_is_noted():
    cl, _ = J.load_clusters()
    g = J.grade_calls([{**_row(), "dividends_ps": 2.5}], {"AAA": _px()}, _tri(), cl)[0]
    assert any("dividend during the hold" in n for n in g["notes"])


def test_entries_are_append_only_and_record_changes_are_noted():
    meta = {"run_at": "t0", "inputs": {}}
    g = {"id": "AAA:2026-07-24", "process_score": 5, "record": {"exit_date": "2026-08-03", "exit_price": 95.0}}
    doc = J.merge({}, [g], [_row()], meta)
    assert doc["last_run"]["added"] == ["AAA:2026-07-24"]
    g2 = {**g, "process_score": 1}
    doc = J.merge(doc, [g2], [_row(exit_price=94.0)], {"run_at": "t1", "inputs": {}})
    assert doc["entries"]["AAA:2026-07-24"]["process_score"] == 5 and doc["entries"]["AAA:2026-07-24"]["graded_at"] == "t0"
    assert doc["last_run"]["added"] == []
    assert "record now exits 2026-08-03 at 94.0" in doc["last_run"]["record_changed_since_graded"][0]


def test_anchor_check_reproduces_the_committed_rp06_file_from_its_own_rows():
    a = pd.read_csv(J.ANCHOR_CSV)
    grades = a.to_dict("records")
    res = J.anchor_check(grades)
    assert res["ok"] and res["matches"] == "raw headline" and res["n_both"] == 22 and res["per_call_differences"] == []
    assert abs(res["market_share_of_losses"] - 0.7027) < 1e-3 and res["market_share_ok"]


def test_anchor_check_names_a_differing_call():
    a = pd.read_csv(J.ANCHOR_CSV)
    grades = a.to_dict("records")
    grades[0] = {**grades[0], "process_score": grades[0]["process_score"] - 1}
    res = J.anchor_check(grades)
    assert not res["ok"] and grades[0]["id"] in res["per_call_differences"][0]


def test_the_journal_never_writes_the_record():
    src = (ROOT / "scripts" / "call_journal.py").read_text()
    assert "ISSUED.write" not in src and "issued_calls.json\").write" not in src
    assert json.loads((FROZEN / "results" / "issued_calls.json").read_text())["rows"]


def test_the_flagged_manappuram_difference_reproduces_the_corrected_figures():
    a = pd.read_csv(J.ANCHOR_CSV)
    grades = a.to_dict("records")
    for g in grades:
        if g["id"] == "MANAPPURAM:2026-09-25":
            g.update({"process_score": 4, "p_slippage_band": 1, "good_process": True})
    res = J.anchor_check(grades)
    assert res["ok"] and res["matches"] == "corrected figures"
    assert all(d.endswith("(known, flagged in advance)") for d in res["per_call_differences"])


def test_a_failed_anchor_writes_nothing(tmp_path, monkeypatch):
    import diag_stop_forensics_2026_12 as F
    redirect(monkeypatch, J, F)                       # the record and the TRI from the dated copy, not the live files
    out = tmp_path / "call_journal.json"
    monkeypatch.setattr(J, "OUT", out)
    monkeypatch.setattr(J, "anchor_check", lambda grades, *a, **k: {"ok": False})
    a = pd.read_csv(J.ANCHOR_CSV)
    monkeypatch.setattr(J, "grade_calls", lambda rows, raw, tri, cl: [
        {"id": r["id"], "record": {"exit_date": str(r["exit_date"])[:10], "exit_price": r["exit_price"]}} for r in rows])
    monkeypatch.setattr(J, "load_clusters", lambda: (None, "n/a"))
    monkeypatch.setattr(pd, "read_pickle", lambda p: {t: None for t in a["ticker"]})
    J.main(["--ohlcv", "x.pkl"])
    assert not out.exists()
