"""The landing page's "new calls this week" counts FRESH buy cards only (2026-12-16 audit).

The weekly envelope also carries every HOLD and SELL card. Counting all of it showed visitors "30 fresh setups" in a
week with 2 new buys.
"""
from __future__ import annotations

import github_data
from routers import landing_stats as L


def test_only_fresh_cards_are_counted(monkeypatch):
    env = {"generated_at": "2026-12-11", "signals": [
        {"ticker": "A", "status": "FRESH", "grade": "A", "entry": 100.0, "target": 120.0, "buy_window_until": "2026-12-18"},
        {"ticker": "B", "status": "FRESH", "grade": "A", "entry": 50.0, "target": 55.0, "buy_window_until": "2026-12-18"},
        {"ticker": "C", "status": "ACTIVE", "grade": "A", "entry": 10.0, "target": 30.0},
        {"ticker": "D", "status": "HIT_STOP", "grade": "A", "entry": 10.0, "target": 30.0},
    ]}
    monkeypatch.setattr(github_data, "fetch_github_json", lambda path: env)
    b = L._weekly_swing_block()
    assert b["n_signals"] == 2 and b["grade_a"] == 2
    assert b["avg_target_upside_pct"] == 15.0            # (20% + 10%) / 2, the held cards excluded
    assert b["buy_window_until"] == "2026-12-18"


def test_a_week_with_no_new_calls_reports_zero(monkeypatch):
    monkeypatch.setattr(github_data, "fetch_github_json",
                        lambda path: {"signals": [{"ticker": "C", "status": "ACTIVE", "grade": "A"}]})
    assert L._weekly_swing_block()["n_signals"] == 0
