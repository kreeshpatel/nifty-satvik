"""GET /api/admin/risk-scan: the daily end-of-day risk scan is owner-only and report-only (Build track item 2)."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

DOC = {"scans": {
    "2026-12-02": {"date": "2026-12-02", "level": "AMBER", "counts": {"RED": 0, "AMBER": 2, "GREEN": 1}, "red_names": [],
                   "book": {}, "positions": []},
    "2026-12-03": {"date": "2026-12-03", "level": "RED", "counts": {"RED": 1, "AMBER": 1, "GREEN": 1},
                   "red_names": ["A"], "book": {"heat_pct": 8.1}, "positions": [{"ticker": "A", "level": "RED"}]}}}


@pytest.fixture(autouse=True)
def _doc(monkeypatch):
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: DOC if p == "results/daily_risk_scan.json" else None)


def test_members_are_refused_and_the_owner_gets_the_latest_scan(client: TestClient, make_user: Any,
                                                                 auth_cookies: Any) -> None:
    member, owner = make_user(name="M", is_admin=False), make_user(name="O", is_admin=True)
    assert client.get("/api/admin/risk-scan", cookies=auth_cookies(member)).status_code == 403
    body = client.get("/api/admin/risk-scan", cookies=auth_cookies(owner)).json()
    assert body["latest"]["date"] == "2026-12-03" and body["latest"]["red_names"] == ["A"]
    assert [h["date"] for h in body["history"]] == ["2026-12-03", "2026-12-02"]


def test_no_scan_yet_is_an_empty_answer(client: TestClient, make_user: Any, auth_cookies: Any, monkeypatch) -> None:
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: None)
    owner = make_user(name="O", is_admin=True)
    assert client.get("/api/admin/risk-scan", cookies=auth_cookies(owner)).json() == {"latest": None, "history": []}
