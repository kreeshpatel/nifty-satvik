"""Sizing engine (SYS-04 Build 1, shadow): L1 property tests and L2 gap-stress tests on synthetic cards.

Spec (owner 2026-12-03): R_unit = max(entry - stop, 1 x weekly ATR13); shares = floor(min(1% budget / R_unit,
20% notional / price, 2% median 20-session traded value / price, heat headroom (6%) / R_unit)).
"""
from __future__ import annotations

import math

from hypothesis import assume, given, settings
from hypothesis import strategies as st

from nq.risk import sizing as S

price = st.floats(min_value=5.0, max_value=50_000.0, allow_nan=False, allow_infinity=False)
frac = st.floats(min_value=0.001, max_value=0.10)
atr_frac = st.one_of(st.none(), st.floats(min_value=0.0005, max_value=0.20))
equity = st.floats(min_value=1e5, max_value=1e8)
open_frac = st.floats(min_value=0.0, max_value=0.08)
mtv = st.one_of(st.none(), st.floats(min_value=1e5, max_value=1e10))


def _call(p, stop_f, a_f, eq, of, tv, params=S.DEFAULT):
    card = {"entry": p, "stop": p * (1 - stop_f), "atr13": None if a_f is None else p * a_f}
    return S.size(card, {"equity": eq, "open_risk_inr": of * eq}, {"price": p, "median_traded_value_20": tv}, params)


# ---------------------------------------------------------------------------------------------- L1 properties
@settings(max_examples=400, deadline=None)
@given(price, frac, atr_frac, equity, open_frac, mtv)
def test_every_cap_holds(p, stop_f, a_f, eq, of, tv):
    r = _call(p, stop_f, a_f, eq, of, tv)
    tol = 1e-6 * eq
    assert isinstance(r["shares"], int) and r["shares"] >= 0
    assert r["risk_inr"] <= 0.01 * eq + tol                                  # risk budget
    assert r["inr"] <= 0.20 * eq + tol                                       # notional cap
    if tv is not None:
        assert r["inr"] <= 0.02 * tv + p * 1e-6 + tol                        # liquidity cap
    assert r["risk_inr"] <= max(0.0, 0.06 * eq - of * eq) + tol              # heat headroom
    assert r["risk_inr"] == r["shares"] * r["r_unit"]
    assert r["binding_cap"] in S.CAPS


@settings(max_examples=200, deadline=None)
@given(price, frac, atr_frac, equity, mtv)
def test_zero_when_heat_headroom_is_zero(p, stop_f, a_f, eq, tv):
    r = _call(p, stop_f, a_f, eq, 0.06, tv)
    assert r["shares"] == 0 and r["risk_inr"] == 0 and r["binding_cap"] == "heat"
    r = _call(p, stop_f, a_f, eq, 0.07, tv)                                  # over the cap: still zero
    assert r["shares"] == 0


@settings(max_examples=300, deadline=None)
@given(price, frac, atr_frac, equity, open_frac, mtv, st.integers(min_value=2, max_value=10))
def test_split_proof(p, stop_f, a_f, eq, of, tv, k):
    """A k-for-1 split divides price, stop and ATR history by k; traded value in rupees is unchanged. The rupee
    size is the same up to one share's rounding (floor)."""
    a = _call(p, stop_f, a_f, eq, of, tv)
    b = _call(p / k, stop_f, a_f, eq, of, tv)
    assert abs(a["inr"] - b["inr"]) <= p + 1e-6 * eq
    assert a["binding_cap"] == b["binding_cap"] or abs(a["inr"] - b["inr"]) <= p


@settings(max_examples=300, deadline=None)
@given(price, frac, atr_frac, equity, open_frac, mtv, st.floats(min_value=0.001, max_value=0.05),
       st.floats(min_value=0.0, max_value=0.05))
def test_monotone_non_decreasing_in_budget(p, stop_f, a_f, eq, of, tv, b1, db):
    lo = _call(p, stop_f, a_f, eq, of, tv, S.SizingParams(risk_budget_pct=b1))
    hi = _call(p, stop_f, a_f, eq, of, tv, S.SizingParams(risk_budget_pct=b1 + db))
    assert hi["shares"] >= lo["shares"]


@settings(max_examples=200, deadline=None)
@given(price, frac, st.floats(min_value=0.0005, max_value=0.20))
def test_r_unit_is_the_hybrid_floor(p, stop_f, a_f):
    u = S.r_unit(p, p * (1 - stop_f), p * a_f)
    assert u == max(p * stop_f, p * a_f) or math.isclose(u, max(p * stop_f, p * a_f), rel_tol=1e-12)
    assert u >= p * stop_f - 1e-9


# ---------------------------------------------------------------------------------------------- L2 gap stress
def test_vmart_like_tiny_stop_the_hybrid_floor_binds():
    # VMART 2019-05-06: entry 676.74, stop 676.69 (Rs 0.05). A weekly ATR of ~Rs 30.
    r = S.size({"entry": 676.74, "stop": 676.69, "atr13": 30.0}, {"equity": 1_000_000, "open_risk_inr": 0},
               {"price": 676.74, "median_traded_value_20": 5e8})
    assert r["r_unit"] == 30.0                                 # not 0.05: the hybrid floor binds
    assert "hybrid floor binds" in " ".join(r["notes"])
    assert r["risk_inr"] <= 10_000 + 1e-6
    # without the floor, 10,000 / 0.05 = 200,000 shares (Rs 13.5 crore); the floor and the notional cap keep it sane
    assert r["inr"] <= 200_000 + 1e-6
    g = r["gap_stress"]
    assert g["gap3x_loss_inr"] == r["shares"] * 90.0
    assert g["worst_loss_x_budget"] >= g["gap3x_loss_x_budget"]


def test_gap_stress_is_report_only():
    base = S.size({"entry": 100.0, "stop": 92.0, "atr13": 5.0}, {"equity": 1_000_000, "open_risk_inr": 0},
                  {"price": 100.0, "median_traded_value_20": 1e9})
    lock = S.size({"entry": 100.0, "stop": 92.0, "atr13": 5.0}, {"equity": 1_000_000, "open_risk_inr": 0},
                  {"price": 100.0, "median_traded_value_20": 1e9, "circuit_band": 0.05})
    assert base["shares"] == lock["shares"]                     # the band changes the stress, never the size
    assert base["gap_stress"]["circuit_loss_inr"] > lock["gap_stress"]["circuit_loss_inr"]


def test_gap_stress_figures_on_a_plain_card():
    # stop 8%, ATR 5: R_unit 8; budget 10,000 -> 1,250 sh; notional 200,000 / 100 = 2,000 sh; risk binds
    r = S.size({"entry": 100.0, "stop": 92.0, "atr13": 5.0}, {"equity": 1_000_000, "open_risk_inr": 0},
               {"price": 100.0, "median_traded_value_20": 1e9, "circuit_band": 0.20})
    assert r["shares"] == 1250 and r["binding_cap"] == "risk_budget"
    g = r["gap_stress"]
    assert g["gap2x_loss_x_budget"] == 2.0 and g["gap3x_loss_x_budget"] == 3.0
    assert math.isclose(g["circuit_loss_inr"], 1250 * 100 * (1 - 0.8 ** 3))
    assert math.isclose(g["worst_loss_x_budget"], 1250 * 100 * (1 - 0.8 ** 3) / 10_000)


def test_liquidity_cap_binds_on_a_thin_name():
    r = S.size({"entry": 100.0, "stop": 92.0, "atr13": 5.0}, {"equity": 1_000_000, "open_risk_inr": 0},
               {"price": 100.0, "median_traded_value_20": 2_000_000})
    assert r["binding_cap"] == "liquidity" and r["shares"] == 400        # 2% of Rs 20L = Rs 40,000


def test_unknown_liquidity_is_noted_not_capped():
    r = S.size({"entry": 100.0, "stop": 92.0, "atr13": 5.0}, {"equity": 1_000_000, "open_risk_inr": 0},
               {"price": 100.0})
    assert r["caps"]["liquidity"] is None and "liquidity unknown" in " ".join(r["notes"])


def test_degenerate_inputs_size_zero():
    r = S.size({"entry": 100.0, "stop": 100.0, "atr13": None}, {"equity": 1_000_000}, {"price": 100.0})
    assert r["shares"] == 0
    r = S.size({"entry": 100.0, "stop": 101.0, "atr13": None}, {"equity": 1_000_000}, {"price": 100.0})
    assert r["shares"] == 0
