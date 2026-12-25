"""GET /api/admin/desk (swing desk step 4): owner-only, report-only, copies from the result files and fails open."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

SCAN = {"scans": {"2026-12-16": {"date": "2026-12-16", "level": "GREEN"},
                  "2026-12-17": {"date": "2026-12-17", "level": "AMBER", "counts": {"RED": 0, "AMBER": 1, "GREEN": 1},
                                 "book": {"heat_pct": 6.2, "as_of": "2026-12-11", "level": "GREEN", "flags": {}},
                                 "positions": [{"book": "call", "id": "ACE:2026-11-08", "ticker": "ACE", "level": "AMBER",
                                                "last_close": 1329.2, "open_r": 1.4, "shares": 12,
                                                "exit_stage": {"stage": "1 of 3: full position", "next_level": 1392.72,
                                                               "r_to_level": 0.547},
                                                "flags": {"red": [], "amber": ["results on 2026-12-19"]}}]}}}
FILINGS = {"days": {"2026-12-17": {"data_missing": False, "labels": [
    {"symbol": "ACE", "file_date": "2026-12-17", "label": "RED", "kind": "auditor_resignation",
     "category": "Resignation of Statutory Auditors", "text": "", "by": "keywords"},
    {"symbol": "ACE", "file_date": "2026-12-17", "label": "OTHER", "kind": "other", "category": "Trading Window",
     "text": "", "by": "keywords"},
    {"symbol": "ACE", "file_date": "2026-12-17", "label": "AMBER", "kind": "not_classified", "category": "Updates",
     "text": "", "by": "none"}]}}}
BRIEF = {"as_of": "2026-12-12", "sections": [
    {"key": "calls", "title": "New calls", "ok": True, "lines": ["ABB: buy 1-2"], "owner_lines": ["ABB: standalone 10 shares"]},
    {"key": "scorecard", "title": "Scorecard", "ok": True, "lines": ["x"]}]}
JOURNAL = {"entries": {"A:1": {"id": "A:1", "ticker": "A", "exit_date": "2026-08-03", "process_score": 5, "R": -0.57},
                       "B:1": {"id": "B:1", "ticker": "B", "exit_date": "2026-12-10", "process_score": 4, "R": 1.2}}}
PART = {"results/daily_risk_scan.json": "positions", "results/filings_reader.json": "filings",
        "results/weekly_owner_brief.json": "week", "results/call_journal.json": "journal"}
FILES = {"results/daily_risk_scan.json": SCAN, "results/filings_reader.json": FILINGS,
         "results/weekly_owner_brief.json": BRIEF, "results/call_journal.json": JOURNAL}


def _serve(monkeypatch, files, audit=()):
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: files.get(p))
    monkeypatch.setattr("github_data.fetch_open_audit_issues", lambda: list(audit))      # never the network


def test_members_are_refused_and_logged_out_is_refused(client: TestClient, make_user: Any, auth_cookies: Any,
                                                      monkeypatch) -> None:
    _serve(monkeypatch, FILES)
    member = make_user(name="M", is_admin=False)
    assert client.get("/api/admin/desk", cookies=auth_cookies(member)).status_code == 403
    assert client.get("/api/admin/desk").status_code in (401, 403)


def test_the_owner_gets_every_part_copied_from_its_file(client: TestClient, make_user: Any, auth_cookies: Any,
                                                         monkeypatch) -> None:
    _serve(monkeypatch, FILES)
    b = client.get("/api/admin/desk", cookies=auth_cookies(make_user(name="O", is_admin=True))).json()
    assert b["report_only"]
    pos = b["positions"]
    assert pos["date"] == "2026-12-17" and pos["rows"][0]["exit_stage"]["r_to_level"] == 0.547
    assert pos["rows"][0]["open_r"] == 1.4 and pos["rows"][0]["shares"] == 12
    assert [x["kind"] for x in b["filings"]["rows"]] == ["auditor_resignation"]           # RED / AMBER only
    assert b["filings"]["not_classified"] == 1                                          # one count, not a row each
    week = b["week"]["sections"]
    assert [s["key"] for s in week] == ["calls"] and "ABB: standalone 10 shares" in week[0]["lines"]
    assert [g["id"] for g in b["journal"]["rows"]] == ["B:1", "A:1"]                      # newest close first


@pytest.mark.parametrize("missing", list(FILES))
def test_each_missing_file_fails_open(client: TestClient, make_user: Any, auth_cookies: Any, monkeypatch,
                                      missing) -> None:
    _serve(monkeypatch, {k: v for k, v in FILES.items() if k != missing})
    r = client.get("/api/admin/desk", cookies=auth_cookies(make_user(name="O", is_admin=True)))
    assert r.status_code == 200
    b = r.json()
    assert b[PART[missing]]["available"] is False and b[PART[missing]]["note"] == "not available yet"
    assert all(b[k]["available"] for f, k in PART.items() if f != missing)      # the others still render


def test_rows_without_the_new_fields_still_render(client: TestClient, make_user: Any, auth_cookies: Any,
                                                  monkeypatch) -> None:
    old = {"scans": {"2026-12-17": {"date": "2026-12-17", "positions": [{"ticker": "ACE", "level": "GREEN"}]}}}
    _serve(monkeypatch, {"results/daily_risk_scan.json": old})
    b = client.get("/api/admin/desk", cookies=auth_cookies(make_user(name="O", is_admin=True))).json()
    assert b["positions"]["rows"][0]["exit_stage"] is None and b["filings"]["available"] is False


def test_open_record_audit_failures_are_shown(client: TestClient, make_user: Any, auth_cookies: Any,
                                             monkeypatch) -> None:
    issue = {"number": 9, "title": "Record audit failures 2026-12-25", "url": "u", "n_failed": 2}
    _serve(monkeypatch, FILES, audit=[issue])
    b = client.get("/api/admin/desk", cookies=auth_cookies(make_user(name="O", is_admin=True))).json()
    assert b["audit"] == {"available": True, "open": [issue]}


def test_an_unreachable_issue_list_fails_open(client: TestClient, make_user: Any, auth_cookies: Any,
                                             monkeypatch) -> None:
    _serve(monkeypatch, FILES)

    def boom():
        raise RuntimeError("down")
    monkeypatch.setattr("github_data.fetch_open_audit_issues", boom)
    b = client.get("/api/admin/desk", cookies=auth_cookies(make_user(name="O", is_admin=True))).json()
    assert b["audit"] == {"available": False, "note": "not available yet"} and b["positions"]["available"]


def test_the_issue_list_keeps_only_audit_issues(monkeypatch) -> None:
    import github_data as GD

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"number": 1, "title": "Record audit failures 2026-12-25", "body": "- `a`\n- `b`\nx",
                     "html_url": "h"},
                    {"number": 2, "title": "Record audit failures x", "pull_request": {}},
                    {"number": 3, "title": "RED risk flags 2026-12-25", "body": "- `a`"}]
    monkeypatch.setattr(GD.requests, "get", lambda *a, **k: R())
    assert GD.fetch_open_audit_issues() == [{"number": 1, "title": "Record audit failures 2026-12-25", "url": "h",
                                             "n_failed": 2}]
