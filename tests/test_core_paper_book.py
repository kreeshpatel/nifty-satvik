"""Core allocator paper book (Build track item 3, PROVISIONAL): FIFO redemption over several lots; the short/long
split at the 12-month boundary, including a 29 February and a 31 March that falls on a weekend; the Rs 1.25L
long-term exemption once per financial year; the drift trigger at 34.9% / 45.1% and not at 35.0% / 45.0%; an
idempotent daily re-run; fail-open AMBER when a NAV is missing."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import core_paper_book as C  # noqa: E402

NAV = {"MOM50": 10.0, "MID150": 20.0, "ARB": 30.0}


def _navs(start="2026-01-01", end="2026-12-31", drift=None):
    """Daily NAVs on business days; drift(fund, i) -> multiplier."""
    d = pd.bdate_range(start, end)
    return {f: [(str(x.date()), NAV[f] * (drift(f, i) if drift else 1.0)) for i, x in enumerate(d)] for f in C.FUNDS}


# ------------------------------------------------------------------------------------------------ FIFO and tax
def test_fifo_redeems_the_oldest_lot_first():
    b = C.Book()
    b.cash = 3_000.0
    b.buy("MOM50", 1_000.0, 10.0, "2025-01-10")
    b.buy("MOM50", 1_000.0, 20.0, "2025-06-10")
    b.buy("MOM50", 1_000.0, 25.0, "2026-03-10")
    u1, u2 = b.lots["MOM50"][0][0], b.lots["MOM50"][1][0]
    out = b.sell_units("MOM50", u1 + u2 / 2, 30.0, "2026-04-15")
    # lot 1 (Jan 2025) is long-term, half of lot 2 (Jun 2025) is short-term; lot 3 untouched
    assert out["lt"] == pytest.approx(u1 * (30.0 * (1 - C.STT) - b.trades[0]["value"] / u1), rel=1e-9)
    assert out["st"] > 0
    assert len(b.lots["MOM50"]) == 2 and b.lots["MOM50"][0][2] == "2025-06-10"
    assert b.lots["MOM50"][0][0] == pytest.approx(u2 / 2)
    assert b.lots["MOM50"][1][2] == "2026-03-10"


@pytest.mark.parametrize("buy,sell,long_term", [
    ("2026-03-31", "2027-03-31", False),     # exactly 12 months: not MORE than 12 months
    ("2026-03-31", "2027-04-01", True),
    ("2023-03-01", "2024-03-01", False),     # 366 days across 29 Feb 2024: "> 365 days" would wrongly say long
    ("2023-03-01", "2024-03-04", True),
    ("2024-02-29", "2025-02-28", False),     # buy on 29 Feb: 12 months later is 28 Feb
    ("2024-02-29", "2025-03-03", True),
    ("2025-03-28", "2026-03-30", True),      # bought Fri before a weekend 31 Mar, sold the Monday a year on
])
def test_short_long_split_at_the_12_month_boundary(buy, sell, long_term):
    assert C.is_long_term(buy, sell) is long_term


def test_a_redemption_after_a_weekend_31_march_lands_in_the_next_financial_year():
    # 31 March 2029 is a Saturday: the next NAV date, Monday 2 April 2029, belongs to FY 2029-30
    assert pd.Timestamp("2029-03-31").dayofweek == 5
    assert C.fy_of("2029-03-30") == 2029 and C.fy_of("2029-04-02") == 2030
    b = C.Book()
    b.cash = 1_000.0
    b.buy("MID150", 1_000.0, 10.0, "2027-01-04")
    b.sell_units("MID150", 10.0, 20.0, "2029-04-02")
    assert set(b.realised) == {2030}


def test_the_long_term_exemption_applies_once_per_financial_year():
    assert C.tax_on(0.0, 125_000.0) == 0.0
    assert C.tax_on(0.0, 225_000.0) == pytest.approx(0.125 * 100_000 * 1.04)
    b = C.Book()
    b.realised = {2027: {"st": 0, "lt": 125_000.0, "arb": 0, "arb_st": 0, "arb_lt": 0},
                  2028: {"st": 0, "lt": 125_000.0, "arb": 0, "arb_st": 0, "arb_lt": 0}}
    assert b.fy_tax(2027) == 0.0 and b.fy_tax(2028) == 0.0          # each year has its own Rs 1.25L
    b.realised[2027]["arb_lt"] = 100_000.0                           # the arbitrage fund shares it (equity branch)
    assert b.fy_tax(2027) == pytest.approx(0.125 * 100_000 * 1.04)
    assert b.fy_tax(2027, "debt") == pytest.approx(0.30 * 0 * 1.04)  # arb taxed in the 'arb' bucket only
    b.realised[2027]["arb"] = 100_000.0
    assert b.fy_tax(2027, "debt") == pytest.approx(0.30 * 100_000 * 1.04)


def test_short_term_loss_offsets_long_term_gain_same_year():
    assert C.tax_on(-50_000.0, 200_000.0) == pytest.approx(0.125 * 25_000 * 1.04)
    assert C.tax_on(100_000.0, -80_000.0) == pytest.approx(0.20 * 100_000 * 1.04)   # LT loss does not offset ST


# ------------------------------------------------------------------------------------------------ rebalancing
@pytest.mark.parametrize("share,trig", [(0.349, True), (0.451, True), (0.35, False), (0.45, False), (0.40, False)])
def test_drift_trigger_band(share, trig):
    assert C.drift_breach(share) is trig


def _book_with_equity_share(target_share):
    """A book whose equity legs move on the last day so the equity share is exactly target_share."""
    # equity fraction e at start 0.40; multiply equity NAVs by m: e' = 0.4m / (0.4m + 0.6) -> m = 0.6e'/(0.4(1-e'))
    m = 0.6 * target_share / (0.4 * (1 - target_share))
    navs = _navs("2026-06-01", "2026-06-10")
    for f in C.EQUITY_LEGS:
        d, v = navs[f][-1]
        navs[f][-1] = (d, v * m)
    return navs


@pytest.mark.parametrize("share,acts", [(0.349, True), (0.451, True), (0.350, False), (0.450, False)])
def test_the_book_rebalances_only_outside_35_45(share, acts):
    doc = C.run(_book_with_equity_share(share), "2026-05-29", "2026-06-10")
    assert doc["state"] == "RUNNING"
    assert (doc["instructions"]["action"] == "rebalance") is acts
    assert bool(doc["rebalances"]) is acts
    if acts:
        steps = doc["instructions"]["steps"]
        assert {s["side"] for s in steps} == {"BUY", "SELL"} and all(s["units"] > 0 for s in steps)
        assert all("tax_cost" in s for s in steps)
        assert abs(doc["mark"]["equity_share"] - 0.40) < 0.002                   # the paper book did it


def test_anniversary_rebalance_once_a_year():
    doc = C.run(_navs("2025-01-01", "2026-12-31", drift=lambda f, i: 1 + 0.0002 * i if f == "MOM50" else 1.0),
                "2024-12-31", "2026-12-31")
    ann = [r for r in doc["rebalances"] if r["why"].startswith("anniversary")]
    assert [r["date"] for r in ann] == ["2026-01-01"]
    assert doc["start"] == "2025-01-01"


def test_new_cash_goes_to_the_most_underweight_leg_first():
    b = C.Book()
    b.cash = 1_000.0
    for f in C.FUNDS:
        b.buy(f, C.TARGET[f] * 1_000.0, NAV[f], "2026-01-02")
    nav = dict(NAV, ARB=NAV["ARB"] * 0.9)                                     # ARB underweight
    out = C.allocate_new_cash(b, 30.0, nav)
    assert out[0][0] == "ARB" and sum(x for _, x in out) == pytest.approx(30.0)


# ------------------------------------------------------------------------------------------------ run / output
def test_idempotent_daily_rerun(tmp_path):
    navs = _navs("2026-01-01", "2026-03-31", drift=lambda f, i: 1 + 0.001 * i if f != "ARB" else 1 + 0.0002 * i)
    out = tmp_path / "core.json"
    C.write(C.run(navs, "2025-12-31", "2026-03-31"), out)
    first = out.read_bytes()
    C.write(C.run(navs, "2025-12-31", "2026-03-31"), out)
    assert out.read_bytes() == first


def test_a_missing_nav_fails_open_amber_with_no_trade_instruction():
    navs = _book_with_equity_share(0.46)
    navs["MID150"] = navs["MID150"][:-5]                                     # MID150 last NAV 7 days old
    doc = C.run(navs, "2026-05-29", "2026-06-10")
    assert doc["status"] == "AMBER" and doc["data_missing"] == ["MID150"]
    assert doc["instructions"]["action"] == "none" and "data missing" in doc["instructions"]["text"]
    doc = C.run({f: [] if f == "ARB" else v for f, v in _navs("2026-06-01", "2026-06-10").items()},
                "2026-05-29", "2026-06-10")
    assert doc["status"] == "AMBER" and doc["state"] == "PENDING_START" and "ARB" in doc["data_missing"]


def test_the_book_waits_for_the_first_nav_after_its_first_run_and_is_labelled_provisional():
    navs = _navs("2026-06-01", "2026-06-10")
    doc = C.run(navs, "2026-06-10", "2026-06-10")
    assert doc["state"] == "PENDING_START" and doc["provisional"] is True and "PROVISIONAL" in doc["label"]
    doc = C.run(navs, "2026-06-04", "2026-06-10")
    assert doc["start"] == "2026-06-05"
    assert doc["mark"]["value"] == pytest.approx(C.CAPITAL * (1 - C.STAMP), rel=1e-9)
    assert {f: h["weight"] for f, h in doc["holdings"].items()} == pytest.approx(C.TARGET, abs=1e-4)


def test_comparators_are_rebased_to_the_book_start():
    navs = _navs("2026-06-01", "2026-06-10")
    comp = {"after_tax_60_40_st01": [("2026-05-29", 200.0), ("2026-06-05", 210.0)],
            "midcap150_momentum50_tri": [("2026-06-01", 50.0), ("2026-06-10", 55.0)]}
    doc = C.run(navs, "2026-05-31", "2026-06-10", comparators=comp)
    c = doc["comparators"]
    assert c["after_tax_60_40_st01"]["rows"][0]["index"] == 100.0
    assert c["after_tax_60_40_st01"]["rows"][-1]["index"] == pytest.approx(105.0)
    assert c["midcap150_momentum50_tri"]["rows"][-1]["index"] == pytest.approx(110.0)
    json.dumps(doc)


# ------------------------------------------------------------------------------------------------ AMFI cross-check
def test_amfi_cross_check_uses_amfi_and_flags_a_difference_above_0_01pct():
    mf = {"MOM50": [("2026-06-01", 10.0), ("2026-06-02", 10.0)], "MID150": [("2026-06-01", 20.0)],
          "ARB": [("2026-06-01", 30.0), ("2026-06-02", 30.0)]}
    amfi = {150738: [("2026-06-01", 10.0009), ("2026-06-02", 10.002)],      # 0.009% passes, 0.02% flags
            147622: [("2026-06-01", 20.0), ("2026-06-02", 20.1)],          # AMFI-only on 06-02: fallback
            119771: [("2026-06-01", 30.0)]}                                 # mfapi-only on 06-02: unchecked
    navs, chk = C.reconcile_navs(mf, amfi, "2026-05-25")
    assert dict(navs["MOM50"]) == {"2026-06-01": 10.0009, "2026-06-02": 10.002}
    assert [m["date"] for m in chk["mismatches"]] == ["2026-06-02"] and chk["compared"] == 4
    assert dict(navs["MID150"])["2026-06-02"] == 20.1
    flags = {(x["fund"], d): x["flag"] for d, xs in chk["flags_by_date"].items() for x in xs}
    assert "AMFI used" in flags[("MOM50", "2026-06-02")] and ("MOM50", "2026-06-01") not in flags
    assert "AMFI only" in flags[("MID150", "2026-06-02")] and "unchecked" in flags[("ARB", "2026-06-02")]


def test_the_flag_shows_on_the_book_row_and_amfi_down_leaves_mfapi_unflagged():
    navs = _navs("2026-06-01", "2026-06-10")
    amfi = {C.FUNDS[f]: list(v) for f, v in navs.items()}
    d, v = amfi[150738][3]
    amfi[150738][3] = (d, v * 1.001)
    merged, chk = C.reconcile_navs(navs, amfi, "2026-05-25")
    doc = C.run(merged, "2026-05-29", "2026-06-10", nav_check=chk)
    row = next(r for r in doc["curve"] if r["date"] == d)
    assert row["nav_flags"][0]["fund"] == "MOM50" and doc["nav_check"]["mismatches"][0]["date"] == d
    assert "flags_by_date" not in doc["nav_check"]
    merged, chk = C.reconcile_navs(navs, None, "2026-05-25")
    assert merged == {f: sorted(v) for f, v in navs.items()} and chk["amfi_reachable"] is False


def test_fetch_amfi_parses_only_the_three_schemes_in_windows():
    calls = []

    class Resp:
        status_code = 200
        text = ("Scheme Code;NAV Name;Plan;Option;ISIN;ISIN2;Net Asset Value;Date\n\nOpen Ended\n"
                "150738;Tata;Direct Plan;Growth;X;;18.5;02-Jun-2026\n999999;Other;D;G;Y;;1.0;02-Jun-2026\n")

    class Sess:
        def get(self, url, params=None, **kw):
            calls.append(params)
            return Resp()
    out = C.fetch_amfi(C.FUNDS.values(), "2026-01-01", "2026-06-10", session=Sess(), sleep=lambda s: None)
    assert len(calls) == 2 and out[150738][0] == ("2026-06-02", 18.5) and 999999 not in out
