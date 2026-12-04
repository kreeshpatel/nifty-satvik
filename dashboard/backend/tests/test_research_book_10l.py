"""GET /api/research/book-10l and the Rs 10L fields of /api/signals/issued-calls.

The Rs 10L paper book is owner-only (ADR 0011) until the BOOK_10L_PUBLIC flag is on AND the closed-trade file
holds >= 10 scan-recorded trades (owner decision 2026-11-29).
"""
from __future__ import annotations

from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import config
from routers import research, signals

T = lambda tid, prov="inferred", entry=100.0, exit_price=110.0: {  # noqa: E731
    "trade_id": tid, "kind": "trade", "provenance": prov, "entry": entry, "shares": 100.0,
    "r_multiple": None if exit_price is None else round((exit_price - entry) / 5.0, 2),
    "exit_price": exit_price, "exit_date": "2026-11-20" if exit_price is not None else None}
TRADES = [T("A:1", exit_price=110.0), T("B:1", exit_price=95.0), T("C:1", exit_price=None)]
BOOK = {"total_value": 814257.48, "positions": {"X": {}, "Y": {}}}
BENCH = [{"week": 1, "friday": "2026-11-27", "pre_tax_nav": 2000000.0, "after_tax_nav": 1999880.0, "status": "OK"},
         {"week": 2, "friday": "2026-12-04", "pre_tax_nav": 2020000.0, "after_tax_nav": 2015000.0, "status": "OK"}]
NAV = pd.DataFrame({"date": ["2026-11-26", "2026-11-27", "2026-12-03"], "total_value": [800000.0, 814257.48, 830542.63]})
CAUSES = {"title": "Why each stop happened", "owner_only": True, "tally": {"market": 1},
          "rows": [{"ticker": "X", "exit_date": "2026-10-05", "cause": "market", "r": -1.2}]}
ISSUED = {"as_of": "2026-11-27", "rows": [{"id": "A:x", "ticker": "A", "state": "FILLED", "book_10l_held": True, "standalone_size_inr": 99000.0, "book_size_fills": [{"binding_cap": "heat"}],
                                           "shadow_grade": "B", "shadow_p_win": 0.4946, "shadow_grade_score": 9,
                                           "shadow_grade_factors": {"ext": {"score": 1}}, "shadow_grade_missing": [],
                                           "shadow_grade_source": "backfilled",
                                           "book_10l": [{"trade_id": "A:1"}], "book_10l_exit_unrecorded": False}]}


@pytest.fixture(autouse=True)
def _artifacts(monkeypatch):
    def jsonl(path):
        return {research.TRADES: TRADES, research.BENCH: BENCH}.get(path)
    monkeypatch.setattr(research, "fetch_github_jsonl", jsonl)
    monkeypatch.setattr(research, "fetch_github_json", lambda p: {research.BOOK: BOOK, research.STOP_CAUSES: CAUSES}.get(p))
    monkeypatch.setattr(research, "fetch_github_csv", lambda p: NAV if p == research.NAV else None)
    monkeypatch.setattr("github_data.fetch_github_jsonl", jsonl)
    monkeypatch.setattr(signals, "_read_json_with_fallback", lambda *a, **k: ISSUED)
    monkeypatch.setattr(config, "BOOK_10L_PUBLIC", False, raising=False)


def test_member_gets_nothing_admin_gets_the_book(client: TestClient, make_user: Any, auth_cookies: Any) -> None:
    member, admin = make_user(name="M", is_admin=False), make_user(name="O", is_admin=True)
    assert client.get("/api/research/book-10l", cookies=auth_cookies(member)).json() == {"visible": False}
    body = client.get("/api/research/book-10l", cookies=auth_cookies(admin)).json()
    assert body["visible"] is True and body["public"] is False
    s = body["summary"]
    assert (s["closed"], s["closed_exit_known"], s["closed_exit_unknown"], s["open"]) == (3, 2, 1, 2)
    assert s["avg_return_pct"] == 2.5 and s["win_rate_pct"] == 50.0      # (+10% and -5%) / 2; 1 of 2 won
    assert s["inferred"] == 3 and s["recorded"] == 0
    k = s["risk"]                                                        # R = +2.0 and -1.0 on a 5-rupee risk
    assert (k["n"], k["expectancy_r"], k["win_rate_pct"], k["profit_factor"]) == (2, 0.5, 50.0, 2.0)
    assert k["pnl_inr"] == 500.0 and k["deployed_inr"] == 20000.0 and k["too_early"] is True


def test_benchmark_and_book_are_indexed_to_100_on_the_first_friday() -> None:
    out = research.benchmark_rows(BENCH, [(d, v) for d, v in zip(NAV["date"], NAV["total_value"])])
    assert out["start_date"] == "2026-11-27"
    w1, w2 = out["rows"]
    assert (w1["pre_tax_index"], w1["after_tax_index"], w1["book_index"]) == (100.0, 100.0, 100.0)
    assert w2["pre_tax_index"] == 101.0 and w2["after_tax_index"] == round(2015000 / 1999880 * 100, 2)
    assert w2["book_nav"] == 830542.63 and w2["book_index"] == round(830542.63 / 814257.48 * 100, 2)
    assert research.benchmark_rows([], [])["rows"] == []


def test_public_needs_the_flag_and_ten_recorded_closed_trades(monkeypatch) -> None:
    ten = [T(f"R:{i}", prov="recorded") for i in range(10)]
    assert not research.is_public(ten)                                   # flag off
    monkeypatch.setattr(config, "BOOK_10L_PUBLIC", True, raising=False)
    assert research.is_public(ten)
    assert not research.is_public(ten[:9] + [T("I:1")])                   # inferred trades do not count
    assert not research.is_public(ten[:9] + [T("O:1", prov="recorded", exit_price=None) | {"exit_date": None}])


def test_restatement_applies_new_values_and_annotations_never_change_a_trade() -> None:
    cur = research.current_trades([T("A:1", exit_price=None),
                                   {"kind": "restatement", "trade_id": "A:1", "new": {"exit_price": 120.0}},
                                   {"kind": "annotation", "trade_id": "A:1", "code": "vendor_price_entry", "note": "x"}])
    assert len(cur) == 1 and cur[0]["exit_price"] == 120.0 and cur[0]["kind"] == "trade"


def test_excluding_annotated_is_a_separate_line() -> None:
    book = {"total_value": 814257.48, "positions": {"GRAPHITE": {"entry_date": "2026-11-20", "unrealised_pnl": 1364.71},
                                                     "CUB": {"entry_date": "2026-07-06", "unrealised_pnl": 5000.0}}}
    notes = [{"kind": "annotation", "ticker": "GRAPHITE", "entry_date": "2026-11-20", "trade_id": "GRAPHITE:2026-11-20"}]
    x = research.excluding_annotated(book, notes, 1_000_000.0)
    assert x["tickers"] == ["GRAPHITE"] and x["value"] == 812892.77
    assert x["return_pct"] == -18.71 and x["record_return_pct"] == -18.57
    assert research.excluding_annotated(book, [], 1_000_000.0) is None
    # an annotation for a different entry of the same ticker does not match
    assert research.excluding_annotated(book, [dict(notes[0], entry_date="2026-01-01")], 1_000_000.0) is None


def test_issued_calls_strip_book_fields_for_members(client: TestClient, make_user: Any, auth_cookies: Any) -> None:
    member, admin = make_user(name="M2", is_admin=False), make_user(name="O2", is_admin=True)
    m = client.get("/api/signals/issued-calls", cookies=auth_cookies(member)).json()
    assert m["book_10l_visible"] is False and not any(k.startswith("book_10l") for k in m["rows"][0])
    a = client.get("/api/signals/issued-calls", cookies=auth_cookies(admin)).json()
    assert a["book_10l_visible"] is True and a["rows"][0]["book_10l_held"] is True


def test_issued_calls_shadow_sizing_is_owner_only(client: TestClient, make_user: Any, auth_cookies: Any) -> None:
    member, admin = make_user(name="M3", is_admin=False), make_user(name="O3", is_admin=True)
    m = client.get("/api/signals/issued-calls", cookies=auth_cookies(member)).json()
    assert not any(k.startswith(("standalone_size_", "book_size_")) for r in m["rows"] for k in r)
    a = client.get("/api/signals/issued-calls", cookies=auth_cookies(admin)).json()
    assert a["rows"][0]["standalone_size_inr"] == 99000.0 and a["rows"][0]["book_size_fills"][0]["binding_cap"] == "heat"


def test_issued_calls_shadow_grade_is_owner_only(client: TestClient, make_user: Any, auth_cookies: Any) -> None:
    """IDEA-27 shadow pre-trade grade: members never see shadow_grade* / shadow_p_win*; the owner does."""
    member, admin = make_user(name="M4", is_admin=False), make_user(name="O4", is_admin=True)
    m = client.get("/api/signals/issued-calls", cookies=auth_cookies(member)).json()
    assert m["rows"] and not any(k.startswith(("shadow_grade", "shadow_p_win")) for r in m["rows"] for k in r)
    assert m["rows"][0]["ticker"] == "A"                                     # the rest of the row is untouched
    a = client.get("/api/signals/issued-calls", cookies=auth_cookies(admin)).json()
    assert a["rows"][0]["shadow_grade"] == "B" and a["rows"][0]["shadow_p_win"] == 0.4946
    assert a["rows"][0]["shadow_grade_source"] == "backfilled"


def test_realised_tax_splits_short_and_long_term_and_sets_off_in_order() -> None:
    rates = {"stcg": 0.20, "ltcg": 0.125, "cess": 0.04}
    tr = [{"trade_id": "A", "shares": 100, "entry": 100.0, "exit_price": 90.0, "entry_date": "2026-07-01", "exit_date": "2026-08-01"},
          {"trade_id": "B", "shares": 100, "entry": 100.0, "exit_price": 104.0, "entry_date": "2026-07-01", "exit_date": "2026-09-01"},
          {"trade_id": "C", "shares": 10, "entry": 100.0, "exit_price": 150.0, "entry_date": "2025-01-01", "exit_date": "2026-10-01"},
          {"trade_id": "D", "shares": 10, "entry": 100.0, "exit_price": None, "entry_date": "2026-07-01", "exit_date": None},
          {"trade_id": "E", "shares": 10, "entry": 100.0, "exit_price": 50.0, "entry_date": "2025-06-01", "exit_date": "2026-02-01"}]
    x = research.realised_tax(tr, "2026-11-29", rates)
    assert x["fy"] == "FY2026-27" and (x["stcl"], x["stcg"], x["ltcg"], x["ltcl"]) == (1000, 400, 500, 0)
    # STCL 1000: 400 vs STCG at 20%, then 500 vs LTCG at 12.5%; 100 left to carry forward
    assert x["tax_saved_this_fy"] == round((400 * 0.20 + 500 * 0.125) * 1.04)
    assert x["stcl_available"] == 100 and x["tax_value_if_offset"] == round(100 * 0.20 * 1.04)
    assert x["exit_unknown"] == ["D"] and "CONFIRM WITH CA" in x["caveat"]
    assert research.tax_rates()["stcg"] == 0.20 and research.tax_rates()["ltcg"] == 0.125


def test_days_held_are_nse_sessions_not_weeks_times_five() -> None:
    from services.sessions import sessions_held
    # TECHM entered 2026-10-19; to 2026-11-27 inclusive. NSE holidays in that span are skipped, a special
    # Sunday session (2026-11-08) counts; weeks x 5 would say 30, calendar days 40.
    n = sessions_held("2026-10-19", "2026-11-27")
    assert n == 28
    assert sessions_held(None) is None


def test_stop_causes_are_owner_only_even_when_the_book_is_public(client: TestClient, make_user: Any, auth_cookies: Any,
                                                                monkeypatch) -> None:
    member, admin = make_user(name="M2", is_admin=False), make_user(name="O2", is_admin=True)
    assert client.get("/api/research/book-10l", cookies=auth_cookies(admin)).json()["stop_causes"] == CAUSES
    monkeypatch.setattr(config, "BOOK_10L_PUBLIC", True, raising=False)
    monkeypatch.setattr(research, "is_public", lambda trades: True)
    body = client.get("/api/research/book-10l", cookies=auth_cookies(member)).json()
    assert body["visible"] is True and body["stop_causes"] is None
