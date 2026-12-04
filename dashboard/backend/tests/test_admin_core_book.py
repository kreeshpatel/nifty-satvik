"""GET /api/admin/core-book: the core allocator paper book (Build track item 3, PROVISIONAL) is owner-only."""
from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

DOC = {"label": "PROVISIONAL: ...", "provisional": True, "state": "RUNNING", "as_of": "2026-12-04",
       "instructions": {"action": "none", "text": "No action."}, "mark": {"value": 1000000.0},
       "curve": [{"date": f"d{i}"} for i in range(100)], "trades": [{"i": i} for i in range(20)],
       "comparators": {"book_after_tax": {"available": True, "rows": [{"date": "d99", "index": 100.0}]},
                       "after_tax_60_40_st01": {"available": False}}}


@pytest.fixture(autouse=True)
def _doc(monkeypatch):
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: DOC if p == "results/core_paper_book.json" else None)


def test_members_are_refused_and_the_owner_gets_the_book(client: TestClient, make_user: Any, auth_cookies: Any) -> None:
    member, owner = make_user(name="M", is_admin=False), make_user(name="O", is_admin=True)
    assert client.get("/api/admin/core-book", cookies=auth_cookies(member)).status_code == 403
    b = client.get("/api/admin/core-book", cookies=auth_cookies(owner)).json()
    assert b["available"] and b["provisional"] is True and b["instructions"]["text"] == "No action."
    assert len(b["curve_tail"]) == 60 and len(b["recent_trades"]) == 12 and "curve" not in b
    assert b["comparators_last"] == {"book_after_tax": {"date": "d99", "index": 100.0}, "after_tax_60_40_st01": None}


def test_no_book_yet(client: TestClient, make_user: Any, auth_cookies: Any, monkeypatch) -> None:
    monkeypatch.setattr("github_data.fetch_github_json", lambda p: None)
    owner = make_user(name="O", is_admin=True)
    assert client.get("/api/admin/core-book", cookies=auth_cookies(owner)).json() == {"available": False}
