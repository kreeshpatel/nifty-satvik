"""Circuit-lock realism for NEW engines (IDEA-33; owner standard 2026-12-06, CLAUDE.md research standards).

A session is LOCKED at a band when the exchange bhavcopy shows high == low == close and the close-to-previous-close
move is within LOCK_TOL of a price band (2, 5, 10 or 20%): lower-locked if negative, upper-locked if positive. This
is the definition measured in diagnostics/research/2026-12_circuit_lock (97-99% agreement with NSE's band-hitter list
on EQ names).

Policy for any NEW engine (0153 included): ON. A buy at an upper-locked open is refused (the order stays live) and an
exit on a lower-locked session is deferred to the first session that trades above the lower band. Existing engines
(the weekly swing engine, the 0001 rebalance book) keep it OFF by default so their golden masters are unchanged; they
accept these hooks through `lock_exit=` / `pretrade_refusal=` and `RebalanceConfig.lock`.
"""
from __future__ import annotations

import pandas as pd

BANDS = (0.02, 0.05, 0.10, 0.20)
LOCK_TOL = 0.001


def lock_kind(high: float, low: float, close: float, prev_close: float) -> str | None:
    """'lower' / 'upper' if the session is locked at a band, else None."""
    if not (prev_close and prev_close > 0) or not (high == low == close):
        return None
    m = close / prev_close - 1
    for b in BANDS:
        if abs(abs(m) - b) <= LOCK_TOL:
            return "lower" if m < 0 else "upper"
    return None


def lock_table(bhav: pd.DataFrame) -> set:
    """{(symbol, session, 'lower'|'upper')} from a bhavcopy frame (symbol, date, high, low, close, prev_close)."""
    out = set()
    for r in bhav.itertuples(index=False):
        k = lock_kind(r.high, r.low, r.close, r.prev_close)
        if k:
            out.add((r.symbol, pd.Timestamp(r.date).normalize(), k))
    return out


class ExitDefer:
    """lock_exit hook for the swing engine: True (defer) while the name is lower-locked on the session."""

    def __init__(self, locks: set):
        self.locks = locks
        self.log: list = []

    def __call__(self, t, d, act=None, rs=None) -> bool:
        d = pd.Timestamp(d).normalize()
        if (t, d, "lower") in self.locks:
            self.log.append({"tkr": t, "date": str(d.date()), "act": act, "reason": rs})
            return True
        return False


class EntryRefusal:
    """pretrade_refusal-compatible hook: refuse a fill at an upper-locked open (the order stays live)."""

    def __init__(self, locks: set):
        self.locks = locks

    def reason(self, t, d, s=None, i=None):
        return "upper lock" if (t, pd.Timestamp(d).normalize(), "upper") in self.locks else None


class RebalanceLock:
    """RebalanceConfig.lock hook: skip a sell on a lower-locked session and a buy on an upper-locked one."""

    def __init__(self, locks: set):
        self.locks = locks

    def __call__(self, tkr, t, delta) -> bool:
        return (tkr, pd.Timestamp(t).normalize(), "lower" if delta < 0 else "upper") in self.locks
