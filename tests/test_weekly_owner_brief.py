"""Weekly owner brief (scripts/weekly_owner_brief.py, Build track item 7). Report-only."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import weekly_owner_brief as WB  # noqa: E402


def _write(d: Path, name: str, obj) -> None:
    (d / name).write_text(json.dumps(obj), encoding="utf-8")


@pytest.fixture
def state(tmp_path):
    _write(tmp_path, "core_paper_book.json", {
        "state": "RUNNING", "start": "2026-12-04", "data_missing": [], "mark": {"value": 1001234.5},
        "instructions": {"action": "rebalance", "text": "Rebalance to 20/20/60 (drift).",
                         "steps": [{"fund": "MOM50", "side": "SELL", "units": 300.5, "value": 5623.4, "tax_cost": 1169.67},
                                   {"fund": "ARB", "side": "BUY", "units": 128.1, "value": 5623.0, "tax_cost": 0}]},
        "comparators": {"after_tax_60_40_st01": {"available": True, "rows": [{"date": "2026-12-04", "index": 100.4}]},
                        "midcap150_momentum50_tri": {"available": True, "rows": [{"date": "2026-12-04", "index": 101.2}]}}})
    _write(tmp_path, "signals_today_weekly.json", {"generated_at": "2026-12-05", "signals": [
        {"ticker": "ABB", "status": "FRESH", "signal_date": "2026-12-05", "buy_zone_low": 7443, "buy_zone_high": 7530,
         "no_chase_above": 7666.29, "stop": 7052, "buy_window_until": "2026-12-11", "crs_rank": 0.1, "grade": "A"},
        {"ticker": "OLD", "status": "ACTIVE", "signal_date": "2026-11-01", "stop": 1}]})
    _write(tmp_path, "issued_calls.json", {"rows": [
        {"id": "ABB:2026-12-05", "standalone_size_shares": 12, "standalone_size_inr": 90000,
         "standalone_size_risk_inr": 4700, "standalone_size_binding_cap": "risk_budget", "shadow_grade": "B",
         "book_size_fills": [{"shares": 9, "inr": 67000, "binding_cap": "heat", "open_heat_pct": 5.5}]},
        {"id": "TECHM:2026-10-16", "ca_restated": {"factor": 0.5, "ex_dates": ["2026-11-30"], "subjects": ["Bonus 1:1"]}}]})
    _write(tmp_path, "pretrade_refusals.json", {"refused": [{"ticker": "XYZ", "reason": "GSM stage 1"}], "missing": []})
    _write(tmp_path, "degenerate_stops.json", {"refused": []})
    _write(tmp_path, "ca_confirm_shadow.json", {"held": 6, "gaps": 1, "decisions": [
        {"symbol": "PQR", "date": "2026-12-02", "action": "normal", "v2final_action": "exit_pending_ca",
         "v2final_red": True, "v2final_exit_session": "2026-12-04", "triggered": True}]})
    _write(tmp_path, "daily_risk_scan.json", {"scans": {"2026-12-04": {
        "date": "2026-12-04", "level": "AMBER", "counts": {"RED": 0, "AMBER": 1, "GREEN": 5},
        "book": {"heat_pct": 6.2, "flags": {"red": [], "amber": []}},
        "positions": [{"ticker": "MCX", "level": "AMBER", "flags": {"red": [], "amber": ["results within 5 sessions"]}}],
        "sources": {"reachable": {"bhavcopy": True, "results_calendar": False}}}}})
    _write(tmp_path, "filings_reader.json", {"days": {"2026-12-04": {
        "date": "2026-12-04", "data_missing": False, "ai": {"calls": 1, "usd": 0.0002, "cap_hit": False},
        "labels": [{"symbol": "MCX", "file_date": "2026-12-04", "category": "Resignation of Statutory Auditors",
                    "label": "RED", "kind": "auditor_resignation", "by": "keywords"},
                   {"symbol": "ABB", "file_date": "2026-12-04", "category": "Trading Window", "label": "OTHER",
                    "kind": "other", "by": "keywords"},
                   {"symbol": "CDE", "file_date": "2026-12-04", "category": "Updates", "label": "AMBER",
                    "kind": "not_classified", "by": "none"},
                   {"symbol": "FGH", "file_date": "2026-12-04", "category": "Updates", "label": "AMBER",
                    "kind": "not_classified", "by": "none"}]}}})
    _write(tmp_path, "weekly_review_scorecard.json", {"status": "KILL (pre-committed)", "headline": "41/40 closed",
                                                      "forward": {"n_closed": 41, "expectancy_R": -1.28,
                                                                  "win_rate_pct": 4.9, "maxdd_pct": -14.5}})
    _write(tmp_path, "scan_health.json", {"status": "AMBER", "checks": [
        {"name": "calendar-coverage", "status": "AMBER", "findings": [{"message": "calendar ends 2026-12-31"}]},
        {"name": "history-drift", "status": "GREEN", "findings": []}]})
    return tmp_path


def _sec(brief, key):
    return next(s for s in brief["sections"] if s["key"] == key)


def test_renders_every_section_from_a_fixture_state(state):
    b = WB.build(state)
    assert b["title"] == "Weekly brief 2026-12-05" and all(s["ok"] for s in b["sections"] if s["key"] not in ("ops", "audit"))
    core = " ".join(_sec(b, "core")["lines"])
    assert "SELL 300.500 units of Midcap150 Momentum 50" in core and "tax cost Rs 1,170" in core
    calls = _sec(b, "calls")
    assert calls["lines"][0].startswith("ABB: buy 7,443.00-7,530.00") and "stop 7,052.00" in calls["lines"][0]
    assert not any("OLD" in x for x in calls["lines"])                      # only FRESH calls are new
    assert "standalone 12 shares" in calls["owner_lines"][0] and "book-aware 9 shares" in calls["owner_lines"][0]
    assert any("XYZ refused - GSM stage 1" in x for x in _sec(b, "refusals")["lines"])
    ca = " ".join(_sec(b, "ca")["lines"])
    assert "TECHM:2026-10-16: restated for Bonus 1:1" in ca and "PQR 2026-12-02: shadow would exit at 2026-12-04" in ca
    assert any(x.startswith("AMBER MCX: results within 5 sessions") for x in _sec(b, "risk")["lines"])
    fl = _sec(b, "filings")["lines"]
    assert fl[0].startswith("RED MCX 2026-12-04: auditor resignation") and not any("ABB" in x for x in fl)
    assert "model calls 1" in fl[-1]
    assert any("2 filing(s) not classified" in x for x in fl) and not any("CDE" in x or "FGH" in x for x in fl)
    sc = " ".join(_sec(b, "scorecard")["lines"])
    assert "KILL (pre-committed)" in sc and "after-tax 60/40 100.40" in sc and "Momentum 50 TRI 101.20" in sc
    h = " ".join(_sec(b, "health")["lines"])
    assert "AMBER calendar-coverage: calendar ends 2026-12-31" in h and "results_calendar" in h
    assert "history-drift" not in h


def test_shadow_grade_is_never_shown(state):
    b = WB.build(state)
    assert "shadow_grade" not in json.dumps(b) and "grade B" not in json.dumps(b)
    assert " B " not in WB.render_markdown(b, owner=True)


def test_every_section_fails_open_with_a_data_missing_line(tmp_path):
    b = WB.build(tmp_path, as_of="2026-12-05")
    for s in b["sections"]:
        assert any(WB.MISSING in x for x in s["lines"]), s["key"]
    md = WB.render_markdown(b, owner=False)
    assert md.count(WB.MISSING) >= len(b["sections"])


def test_a_corrupt_input_fails_open_for_its_section_only(state):
    (state / "daily_risk_scan.json").write_text("{not json", encoding="utf-8")
    b = WB.build(state)
    assert not _sec(b, "risk")["ok"] and WB.MISSING in _sec(b, "risk")["lines"][0]
    assert _sec(b, "core")["ok"] and _sec(b, "calls")["ok"]


def test_public_issue_carries_no_owner_only_field_and_no_secret(state, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", "ghp_" + "a" * 36)
    b = WB.build(state)
    md = WB.render_markdown(b, owner=False)
    assert "standalone 12 shares" not in md and "book-aware 9 shares" not in md and "owner page" in md
    assert os.environ["GH_TOKEN"] not in md and not WB._SECRET.search(md)
    assert "standalone 12 shares" in WB.render_markdown(b, owner=True)


def test_secret_patterns_are_refused(state):
    (state / "scan_health.json").write_text(json.dumps({"status": "AMBER", "checks": [
        {"name": "x", "status": "AMBER", "findings": [{"message": "token=abc123secret"}]}]}), encoding="utf-8")
    with pytest.raises(ValueError):
        WB.build(state)


class FakeGH:
    def __init__(self, issues):
        self.issues = issues          # [{number, title, state, body}]
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        if args[:2] == ["issue", "list"]:
            return json.dumps([{"number": i["number"], "title": i["title"]} for i in self.issues if i["state"] == "open"])
        if args[:2] == ["issue", "create"]:
            n = max([i["number"] for i in self.issues] + [0]) + 1
            self.issues.append({"number": n, "title": args[args.index("--title") + 1], "state": "open",
                                "body": args[args.index("--body") + 1]})
        elif args[:2] == ["issue", "edit"]:
            i = next(i for i in self.issues if i["number"] == int(args[2]))
            i["body"] = args[args.index("--body") + 1]
        elif args[:2] == ["issue", "close"]:
            next(i for i in self.issues if i["number"] == int(args[2]))["state"] = "closed"
        return ""


def test_issue_opens_closes_the_previous_and_reruns_idempotently(state):
    gh = FakeGH([{"number": 7, "title": "Weekly brief 2026-11-28", "state": "open", "body": "old"},
                 {"number": 8, "title": "RED risk flags 2026-12-03", "state": "open", "body": "x"}])
    b = WB.build(state)
    assert WB.sync_issue(b, gh) == "opened, closed #7"
    open_briefs = [i for i in gh.issues if i["state"] == "open" and i["title"].startswith("Weekly brief")]
    assert [i["title"] for i in open_briefs] == ["Weekly brief 2026-12-05"]
    assert next(i for i in gh.issues if i["number"] == 8)["state"] == "open"     # other issues untouched
    body = open_briefs[0]["body"]
    assert WB.sync_issue(b, gh).startswith("updated #9")                            # re-run: same issue, edited
    assert len([i for i in gh.issues if i["title"] == "Weekly brief 2026-12-05"]) == 1
    assert open_briefs[0]["body"] == body                                           # same input, same body


def test_main_writes_the_json_and_skips_the_issue(state):
    assert WB.main(["--results", str(state), "--no-issue"]) == 0
    doc = json.loads((state / WB.OUT_NAME).read_text(encoding="utf-8"))
    assert doc["as_of"] == "2026-12-05" and len(doc["sections"]) == 10
    first = (state / WB.OUT_NAME).read_text(encoding="utf-8")
    WB.main(["--results", str(state), "--no-issue"])
    assert (state / WB.OUT_NAME).read_text(encoding="utf-8") == first              # idempotent re-run


def test_the_audit_section_shows_open_record_audit_failures(tmp_path):
    import record_audit as RA
    rows = [{"number": 5, "title": RA.ISSUE_PREFIX + " 2026-12-25", "body": "- `a`\n- `b`", "html_url": "u"},
            {"number": 6, "title": "Weekly brief 2026-12-19", "body": ""}]
    lines, owner = WB.audit_section(tmp_path, api=lambda m, p, pl=None: rows)
    assert owner == [] and len(lines) == 1 and lines[0].startswith("AMBER record audit: 2 failing") and "#5" in lines[0]
    lines, _ = WB.audit_section(tmp_path, api=lambda m, p, pl=None: [])
    assert lines[0].startswith("No open record-audit failure issue") and "GREEN" not in lines[0]
    with pytest.raises(RuntimeError):
        WB.audit_section(tmp_path, token="")
