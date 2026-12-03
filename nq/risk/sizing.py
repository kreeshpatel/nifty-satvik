"""Sizing engine (SYS-04, Build 1). SHADOW ONLY: nothing live reads it.

Spec pre-stated by the owner on 2026-12-03 and not tuned here:

    R_unit  = max(entry - stop, 1.0 x weekly ATR13 at the signal week)       per share (hybrid R, IDEA-26)
    shares  = floor(min(risk_budget_inr / R_unit,                            risk budget = 1.0% of book equity
                        0.20 x book_equity / price,                          notional cap
                        0.02 x median 20-session traded value / price,       liquidity cap
                        heat_headroom_inr / R_unit))                         book heat: open hybrid risk <= 6%

Gap stress is REPORT ONLY (no size effect): the loss if the stop gaps to 2x and 3x R_unit, and if the name sits
locked at its lower circuit band for 3 sessions, each as a multiple of the risk budget.

Pure functions: no I/O, no clock, no globals read at call time.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping

CAPS = ("risk_budget", "notional", "liquidity", "heat")


@dataclass(frozen=True)
class SizingParams:
    risk_budget_pct: float = 0.010      # owner decision 2026-12-02 (decision B): 1.0% hybrid-R risk budget
    notional_cap_pct: float = 0.20      # the existing per-name notional cap
    liquidity_cap_pct: float = 0.02     # of the median 20-session traded value
    heat_cap_pct: float = 0.06          # total open hybrid risk / book equity
    atr_mult: float = 1.0               # the hybrid-R floor, in weekly ATR13
    circuit_band_default: float = 0.20  # [assumed] when the name's price band is unknown
    circuit_sessions: int = 3


DEFAULT = SizingParams()


def r_unit(entry: float, stop: float, atr13: float | None, atr_mult: float = 1.0) -> float:
    """Hybrid R unit per share: max(entry - stop, atr_mult x ATR13). Falls back to entry - stop with no ATR."""
    dist = float(entry) - float(stop)
    a = float(atr13) * atr_mult if atr13 is not None and math.isfinite(float(atr13)) and atr13 > 0 else 0.0
    return max(dist, a)


def gap_stress(shares: int, price: float, unit: float, budget_inr: float, band: float, sessions: int) -> dict:
    """REPORT ONLY. Losses in rupees and as a multiple of the risk budget."""
    g2 = shares * 2.0 * unit
    g3 = shares * 3.0 * unit
    circ = shares * price * (1.0 - (1.0 - band) ** sessions)
    x = (lambda v: v / budget_inr if budget_inr > 0 else float("nan"))
    worst = max(g2, g3, circ)
    return {"gap2x_loss_inr": g2, "gap3x_loss_inr": g3, "circuit_loss_inr": circ,
            "gap2x_loss_x_budget": x(g2), "gap3x_loss_x_budget": x(g3), "circuit_loss_x_budget": x(circ),
            "worst_loss_x_budget": x(worst), "circuit_band": band, "circuit_sessions": sessions}


def size(card: Mapping, book_state: Mapping, market_data: Mapping, params: SizingParams = DEFAULT) -> dict:
    """card: {entry (fill or card entry), stop, atr13}; book_state: {equity, open_risk_inr};
    market_data: {price (defaults to entry), median_traded_value_20 (rupees, may be None), circuit_band}.

    Returns {shares, inr, risk_inr, r_unit, binding_cap, caps, gap_stress, notes}. risk_inr = shares x R_unit."""
    notes: list[str] = []
    entry = float(card["entry"])
    stop = float(card["stop"])
    price = float(market_data.get("price") or entry)
    equity = float(book_state["equity"])
    open_risk = max(0.0, float(book_state.get("open_risk_inr") or 0.0))
    unit = r_unit(entry, stop, card.get("atr13"), params.atr_mult)
    if card.get("atr13") is None:
        notes.append("ATR13 unavailable: R unit = stop distance")
    elif unit > entry - stop:
        notes.append("hybrid floor binds: stop distance < 1 ATR")
    budget = params.risk_budget_pct * equity
    headroom = max(0.0, params.heat_cap_pct * equity - open_risk)
    if not (unit > 0 and price > 0 and equity > 0):
        notes.append("no size: non-positive R unit, price or equity")
        return {"shares": 0, "inr": 0.0, "risk_inr": 0.0, "r_unit": unit, "binding_cap": None, "caps": {},
                "budget_inr": budget, "heat_headroom_inr": headroom,
                "gap_stress": gap_stress(0, price, max(unit, 0.0), budget, params.circuit_band_default, params.circuit_sessions),
                "notes": notes}
    mtv = market_data.get("median_traded_value_20")
    caps = {"risk_budget": budget / unit,
            "notional": params.notional_cap_pct * equity / price,
            "liquidity": (params.liquidity_cap_pct * float(mtv) / price
                          if mtv is not None and math.isfinite(float(mtv)) else math.inf),
            "heat": headroom / unit}
    if caps["liquidity"] == math.inf:
        notes.append("liquidity unknown: liquidity cap not applied")
    binding = min(CAPS, key=lambda k: (caps[k], CAPS.index(k)))
    shares = max(0, int(math.floor(caps[binding] + 1e-9)))
    band = float(market_data.get("circuit_band") or params.circuit_band_default)
    if market_data.get("circuit_band") is None:
        notes.append(f"circuit band assumed {band:.0%}")
    return {"shares": shares, "inr": shares * price, "risk_inr": shares * unit, "r_unit": unit,
            "binding_cap": binding, "caps": {k: (None if v == math.inf else v) for k, v in caps.items()},
            "budget_inr": budget, "heat_headroom_inr": headroom,
            "gap_stress": gap_stress(shares, price, unit, budget, band, params.circuit_sessions), "notes": notes}
