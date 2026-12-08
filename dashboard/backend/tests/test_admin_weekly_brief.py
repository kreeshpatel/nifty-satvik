"""GET /api/admin/weekly-brief: the weekly owner brief is owner-only and report-only (Build track item 7)."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

DOC = {"as_of": "2026-12-05", "title": "Weekly brief 2026-12-05", "sections": [
    {"key": "core", "title": "Core book", "ok": True, "lines": ["No action."], "owner_lines": []},
    {"key": "calls", "title": "New calls", "ok": True, "lines": ["ABB: buy 1-2, stop 0.9"],
     "owner_lines": ["ABB: standalone 10 shares"]},
    {"key": "risk", "title": "End-of-day risk scan", "ok": False, "lines": ["data missing: x"], "owner_lines": []}]}


@pytest.fixture(autouse=True)
def _doc(monkeypatch):
    monkeypatch.setattr("github_data.fetch_github_json",
                        lambda p: DOC if p == "results/weekly_owner_brief.json" else None)


def test_members_are_refused_and_the_owner_gets_the_brief_with_sizes(client: TestClient, make_user: Any,
                                                                     auth_cookies: Any) -> None:
    member, owner = make_user(name="M", is_admin=False), make_user(name="O", is_admin=True)
    assert client.get("/api/admin/weekly-brief", cookies=auth_cookies(member)).status_code == 403
    body = client.get("/api/admin/weekly-brief", cookies=auth_cookies(owner)).json()
    assert body["available"] and body["as_of"] == "2026-12-05"
    calls = next(s for s in body["sections"] if s["key"] == "calls")
    assert calls["lines"] == ["ABB: buy 1-2, stop 0.9", "ABB: standalone 10 shares"]
    assert next(s for s in body["sections"] if s["key"] == "risk")["ok"] is False


def test_no_brief_yet_is_an_empty_answer(client: TestClient, make_user: Any, auth_cookies: Any, monkeypatch) -> None:
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: None)
    owner = make_user(name="O", is_admin=True)
    assert client.get("/api/admin/weekly-brief", cookies=auth_cookies(owner)).json() == {"available": False}
