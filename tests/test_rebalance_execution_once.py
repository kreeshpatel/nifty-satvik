"""execution="once" (0001-m, owner 2026-12-04; fault register row 31) vs the default "persistent" execution."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nq.engine.rebalance_book import RebalanceConfig, simulate_rebalance_book

DATES = pd.bdate_range("2024-01-01", periods=130)


def _panel(drop_quote=None):
    """Three names with diverging drift so equal weights drift apart between rebalances."""
    rows = []
    for k, mu in enumerate((0.004, 0.0, -0.004)):
        t = np.arange(len(DATES), dtype=float)
        c = 100.0 * np.exp(mu * t)
        df = pd.DataFrame({"date": DATES, "ticker": f"N{k}", "open": c, "high": c * 1.005, "low": c * 0.995,
                           "close": c, "adv_rupees_20d": 1e11, "rank": float(k + 1)})
        if drop_quote is not None and drop_quote[0] == k:
            df = df[~df["date"].isin(drop_quote[1])]
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


def _run(panel, execution, **kw):
    cfg = RebalanceConfig(top_n=3, buffer_mult=2.0, max_position_pct=50.0, cadence="M", min_trade_pct=0.05,
                          execution=execution, **kw)
    return simulate_rebalance_book(panel, cfg=cfg, initial_capital=1_000_000.0)


def test_default_is_persistent():
    assert RebalanceConfig().execution == "persistent"


def test_unknown_execution_raises():
    with pytest.raises(ValueError, match="execution must be"):
        _run(_panel(), "weekly")


def test_persistent_retrades_drift_between_rebalances_once_does_not():
    p, o = _run(_panel(), "persistent"), _run(_panel(), "once")
    # trims: sell rows that are not full exits. Persistent re-trades drift daily; once trades each name once per month.
    assert len(p["trades"]) > len(o["trades"])
    reb = pd.Series(sorted({t["exit_date"] for t in o["trades"]}))
    first_sessions = {str(d.date()) for d in pd.Series(DATES).groupby(pd.Series(DATES).dt.to_period("M")).min()}
    assert set(reb) <= first_sessions, "once: every sell lands on the first session after a month-end rank"


def test_once_unquoted_name_retries_until_it_trades():
    # the first rank is at the end of January; N2 has no quote on the first two February sessions, so its buy
    # must wait for the third session instead of being dropped for the month
    feb = [d for d in DATES if d.month == 2]
    o = _run(_panel(drop_quote=(2, feb[:2])), "once")
    npos = {e["date"]: e["n_positions"] for e in o["equity_curve"]}
    assert npos[str(feb[0].date())] == 2 and npos[str(feb[1].date())] == 2 and npos[str(feb[2].date())] == 3


def test_once_equals_persistent_until_the_first_retrade():
    p, o = _run(_panel(), "persistent"), _run(_panel(), "once")
    first_sell = min(t["exit_date"] for t in p["trades"])          # persistent's first daily re-trade
    ep = [e for e in p["equity_curve"] if e["date"] < first_sell]
    eo = [e for e in o["equity_curve"] if e["date"] < first_sell]
    assert ep == eo and len(ep) > 20
