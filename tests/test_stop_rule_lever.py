"""Research lever `stop_rule` (2026-12-03 measurement; never set live).

"engine" (default) is byte-identical. "card" sets every initial stop to the card/record stop
max(card stop, fill x 0.90), the record's `call_metrics.stop0`. Hermetic: the synthetic golden fixture.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import run_bhanushali_cron as C  # noqa: E402
import run_bhanushali_weekly_rank as R94  # noqa: E402

LIVE = {**C.LIVE_DISCIPLINE, **C.LIVE_EXIT, **C.LIVE_STALENESS, **C.LIVE_FILL_GUARD}
MR = C.LIVE_DISCIPLINE["max_risk_pct"]


@pytest.fixture(scope="module")
def ctx():
    from build_r94_golden_fixture import synth_universe
    ohlcv, _ = synth_universe()
    P = R94.prep_weekly_rank(ohlcv, **C.LIVE_PREP)
    mem = {t: [(date(2000, 1, 1), date(2100, 1, 1))] for t in ohlcv}
    return P, mem


def _run(P, mem, **extra):
    led: list = []
    out = R94.backtest(P, mem, ledger=led, uncapped=True, a_grade=R94.grade_a_entries(P), **{**LIVE, **extra})
    return out, pd.DataFrame(led)


def test_engine_rule_is_byte_identical(ctx):
    P, mem = ctx
    o1, l1 = _run(P, mem)
    o2, l2 = _run(P, mem, stop_rule="engine")
    assert len(l1) > 0
    pd.testing.assert_frame_equal(l1, l2)
    pd.testing.assert_series_equal(o1["curve"], o2["curve"])


def test_card_rule_sets_the_record_stop(ctx):
    P, mem = ctx
    _, led = _run(P, mem, stop_rule="card")
    assert len(led) > 0
    n_checked = 0
    for r in led.itertuples():
        s = P[r.tkr]
        i = int(pd.DatetimeIndex(s["dates"]).normalize().searchsorted(pd.Timestamp(r.entry_date).normalize()))
        win = [k for k in s["entry_win"] if i in s["entry_win"][k][0] or k == i]
        if not win:
            continue
        k = max(w for w in win if w <= i)
        _, lo, hi, *_ = s["entry_win"][k]
        c = float(s["c"][k - 1])
        card_entry = c if lo < c < hi else (lo + hi) / 2.0
        card_stop = max(lo, card_entry * (1 - MR))
        fill = float(s["o"][i])
        assert float(r.stop0) == pytest.approx(round(max(card_stop, fill * (1 - MR)), 2), abs=0.011)
        n_checked += 1
    assert n_checked > 0


def test_card_rule_never_sits_below_the_engine_stop(ctx):
    P, mem = ctx
    _, eng = _run(P, mem)
    _, card = _run(P, mem, stop_rule="card")
    m = eng.merge(card, on=["tkr", "entry_date", "entry"], suffixes=("_e", "_c"))
    assert len(m) > 0
    assert (m.stop0_c >= m.stop0_e - 0.011).all()


def test_an_unknown_rule_is_refused(ctx):
    P, mem = ctx
    with pytest.raises(ValueError):
        _run(P, mem, stop_rule="tight")
