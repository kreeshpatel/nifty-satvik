"""Formula library (IDEA-20, Build track item 4). For each function the tests cover a hand-computed known answer,
no peeking (the value at t does not change when later data is appended), split-proofing (a 1:1 bonus applied
through adjustment factors leaves the result unchanged), and holiday / NaN handling."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from nq.formulas import library as F


def _days(start, n):
    return pd.bdate_range(start, periods=n)


def _panel(n=60, seed=0, cols=("A", "B")):
    rng = np.random.default_rng(seed)
    idx = _days("2025-01-06", n)
    c = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.02, (n, len(cols))), axis=0)), index=idx, columns=list(cols))
    h = c * (1 + rng.uniform(0, 0.02, c.shape))
    lo = c * (1 - rng.uniform(0, 0.02, c.shape))
    o = (h + lo) / 2
    v = pd.DataFrame(rng.integers(1_000, 5_000, c.shape), index=idx, columns=list(cols)).astype(float)
    return o, h, lo, c, v


def _bonus(df, on, factor=0.5):
    """Raw exchange prices for a stock that had a bonus ex on `on`: history before it is 1/factor higher."""
    raw = df.copy()
    raw.loc[raw.index < pd.Timestamp(on)] = raw.loc[raw.index < pd.Timestamp(on)] / factor
    ev = pd.DataFrame(1.0, index=df.index, columns=df.columns)
    ev.loc[pd.Timestamp(on)] = factor
    return raw, ev


# ------------------------------------------------------------------------------------------------ adjustment
def test_adjust_prices_restates_history_onto_todays_basis():
    idx = _days("2026-01-05", 4)
    raw = pd.DataFrame({"A": [200.0, 210.0, 105.0, 106.0]}, index=idx)
    ev = pd.DataFrame({"A": [1.0, 1.0, 0.5, 1.0]}, index=idx)
    assert F.adjust_prices(raw, ev)["A"].tolist() == [100.0, 105.0, 105.0, 106.0]


# ------------------------------------------------------------------------------------------------ weekly candles
def test_weekly_candles_known_answer_and_a_holiday_friday_closes_on_thursday():
    idx = pd.DatetimeIndex(["2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05",      # Fri 6 Mar a holiday
                            "2026-03-09", "2026-03-10", "2026-03-11", "2026-03-12", "2026-03-13"])
    c = pd.DataFrame({"A": [10, 11, 12, 13, 14, 15, 16, 17, 18.0]}, index=idx)
    w = F.weekly_candles(open=c - 0.5, high=c + 1, low=c - 1, close=c, volume=c * 0 + 100)
    assert list(w["close"].index) == [pd.Timestamp("2026-03-05"), pd.Timestamp("2026-03-13")]
    assert w["open"]["A"].tolist() == [9.5, 13.5] and w["high"]["A"].tolist() == [14.0, 19.0]
    assert w["low"]["A"].tolist() == [9.0, 13.0] and w["close"]["A"].tolist() == [13.0, 18.0]
    assert w["volume"]["A"].tolist() == [400.0, 500.0] and w["days"]["A"].tolist() == [4, 5]


def test_weekly_candles_keep_a_saturday_session_in_its_own_week_unlike_w_fri():
    idx = pd.DatetimeIndex(["2020-01-27", "2020-01-31", "2020-02-01", "2020-02-03"])   # Sat 1 Feb 2020 budget session
    c = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0]}, index=idx)
    w = F.weekly_candles(open=c, high=c, low=c, close=c, volume=c)
    assert w["close"].loc[pd.Timestamp("2020-02-01"), "A"] == 3.0
    assert c["A"].resample("W-FRI").last().loc["2020-02-07"] == 4.0     # W-FRI moves the Saturday into next week


def test_weekly_candles_skip_nan_days_and_a_week_with_no_trade_is_nan():
    idx = _days("2026-03-02", 10)
    c = pd.DataFrame({"A": [1, 2, np.nan, 4, np.nan] + [np.nan] * 5, "B": np.arange(10.0)}, index=idx)
    w = F.weekly_candles(open=c, high=c, low=c, close=c, volume=c)
    assert w["close"]["A"].iloc[0] == 4.0 and w["days"]["A"].iloc[0] == 3
    assert np.isnan(w["close"]["A"].iloc[1]) and w["days"]["A"].iloc[1] == 0 and np.isnan(w["volume"]["A"].iloc[1])


def test_weekly_candles_no_peek():
    o, h, lo, c, v = _panel(40)
    full = F.weekly_candles(open=o, high=h, low=lo, close=c, volume=v)
    part = F.weekly_candles(open=o[:22], high=h[:22], low=lo[:22], close=c[:22], volume=v[:22])
    done = part["close"].index[:-1]                                         # completed weeks
    pd.testing.assert_frame_equal(part["close"].loc[done], full["close"].loc[done])


# ------------------------------------------------------------------------------------------------ sma
def test_sma_known_answer_nan_and_no_peek():
    x = pd.DataFrame({"A": [1.0, 2.0, 3.0, 4.0, np.nan, 6.0, 7.0, 8.0]})
    s = F.sma(x, n=3, min_periods=3)["A"]
    assert s.iloc[2] == 2.0 and s.iloc[3] == 3.0 and s.iloc[4:7].isna().all() and s.iloc[7] == 7.0
    assert F.sma(x.iloc[:4], n=3, min_periods=3)["A"].iloc[3] == s.iloc[3]


def test_sma_split_proof():
    _, _, _, c, _ = _panel(30)
    raw, ev = _bonus(c, c.index[15])
    pd.testing.assert_frame_equal(F.sma(F.adjust_prices(raw, ev), n=5, min_periods=5), F.sma(c, n=5, min_periods=5))


# ------------------------------------------------------------------------------------------------ atr
def test_true_range_and_atr_known_answers():
    h = pd.DataFrame({"A": [10.0, 12.0, 11.0, 15.0]})
    lo = pd.DataFrame({"A": [8.0, 9.0, 7.0, 12.0]})
    c = pd.DataFrame({"A": [9.0, 11.0, 8.0, 14.0]})
    # TR: bar0 = 2 ("hl") or NaN; bar1 = max(3, 3, 0) = 3; bar2 = max(4, 0, 4) = 4; bar3 = max(3, 7, 4) = 7
    assert F.true_range(high=h, low=lo, close=c, first="hl")["A"].tolist() == [2.0, 3.0, 4.0, 7.0]
    assert np.isnan(F.true_range(high=h, low=lo, close=c, first="nan")["A"].iloc[0])
    a = F.atr(high=h, low=lo, close=c, n=3, method="sma", first="nan", min_periods=3)["A"]
    assert a.iloc[:3].isna().all() and a.iloc[3] == pytest.approx(14 / 3)
    w = F.atr(high=h, low=lo, close=c, n=3, method="wilder", first="hl", min_periods=3)["A"]
    assert w.iloc[2] == pytest.approx(3.0) and w.iloc[3] == pytest.approx((3.0 * 2 + 7.0) / 3)


def test_wilder_atr_matches_the_repo_indicator():
    from nq.data.indicators import atr as atr_repo
    o, h, lo, c, v = _panel(80)
    mine = F.atr(high=h, low=lo, close=c, n=14, method="wilder", first="hl", min_periods=14)["A"].to_numpy()
    repo = atr_repo(h["A"].to_numpy(), lo["A"].to_numpy(), c["A"].to_numpy(), 14)
    np.testing.assert_allclose(mine, repo, rtol=1e-12, equal_nan=True)


@pytest.mark.parametrize("method,first", [("sma", "nan"), ("wilder", "hl")])
def test_atr_no_peek_and_split_proof_up_to_scale(method, first):
    o, h, lo, c, v = _panel(60)
    full = F.atr(high=h, low=lo, close=c, n=10, method=method, first=first, min_periods=10)
    part = F.atr(high=h[:35], low=lo[:35], close=c[:35], n=10, method=method, first=first, min_periods=10)
    pd.testing.assert_frame_equal(part, full.iloc[:35])
    on = c.index[30]
    rh, ev = _bonus(h, on)
    rl, _ = _bonus(lo, on)
    rc, _ = _bonus(c, on)
    adj = F.atr(high=F.adjust_prices(rh, ev), low=F.adjust_prices(rl, ev), close=F.adjust_prices(rc, ev), n=10,
                method=method, first=first, min_periods=10)
    pd.testing.assert_frame_equal(adj, full)


def test_wilder_atr_a_gap_stops_the_recursion():
    h = pd.DataFrame({"A": [2.0, 2, 2, np.nan, 2, 2]})
    a = F.atr(high=h, low=h * 0, close=h * 0 + 1, n=2, method="wilder", first="hl", min_periods=2)["A"]
    assert a.iloc[1] == 2.0 and a.iloc[3:].isna().all()


# ------------------------------------------------------------------------------------------------ returns, beta
def test_beta_known_answer_plain_and_dimson():
    idx = _days("2026-01-05", 9)
    m = pd.Series(100.0, index=idx) * np.cumprod([1, 1.01, 0.98, 1.03, 0.99, 1.02, 0.97, 1.04, 1.0])
    rm = m.pct_change()
    s = pd.DataFrame({"A": 50 * (1 + 2.0 * rm.fillna(0)).cumprod(),             # r_s = 2 r_m exactly
                      "B": 50 * (1 + 1.0 * rm.fillna(0) + 0.5 * rm.shift(1).fillna(0)).cumprod()})   # lagged response
    b0 = F.beta(stock_close=s, index_close=m, freq="D", window=8, dimson_lags=0, min_periods=8)
    assert b0["A"].iloc[-1] == pytest.approx(2.0, abs=1e-9)
    b1 = F.beta(stock_close=s, index_close=m, freq="D", window=8, dimson_lags=1, min_periods=7)
    assert b1["B"].iloc[-1] == pytest.approx(1.5, abs=1e-9)                     # Dimson sums 1.0 + 0.5
    assert b1["A"].iloc[-1] == pytest.approx(2.0, abs=1e-9)


def test_beta_equals_rolling_cov_over_var_and_respects_min_periods():
    _, _, _, c, _ = _panel(150, cols=("A", "B", "C"))
    m = c.mean(axis=1)
    rs, rm = c.pct_change(fill_method=None), m.pct_change()
    ref = rs.rolling(60, min_periods=50).cov(rm).div(rm.rolling(60, min_periods=50).var(), axis=0)
    mine = F.beta(stock_close=c, index_close=m, freq="D", window=60, dimson_lags=0, min_periods=50)
    np.testing.assert_allclose(mine.iloc[60:].to_numpy(), ref.iloc[60:].to_numpy(), rtol=1e-9)
    c2 = c.copy()
    c2.iloc[100:115, 0] = np.nan                                                  # 15 missing days -> < 50 valid
    m2 = F.beta(stock_close=c2, index_close=m, freq="D", window=60, dimson_lags=0, min_periods=50)
    assert np.isnan(m2["A"].iloc[120]) and np.isfinite(m2["B"].iloc[120])


def test_beta_no_peek_split_proof_and_weekly():
    _, _, _, c, _ = _panel(200, cols=("A", "B"))
    m = c.mean(axis=1)
    full = F.beta(stock_close=c, index_close=m, freq="D", window=60, dimson_lags=1, min_periods=55)
    part = F.beta(stock_close=c.iloc[:120], index_close=m.iloc[:120], freq="D", window=60, dimson_lags=1, min_periods=55)
    pd.testing.assert_frame_equal(part, full.iloc[:120])
    raw, ev = _bonus(c, c.index[90])
    adj = F.beta(stock_close=F.adjust_prices(raw, ev), index_close=m, freq="D", window=60, dimson_lags=1, min_periods=55)
    np.testing.assert_allclose(adj.to_numpy(), full.to_numpy(), rtol=1e-9, equal_nan=True)
    wk = F.beta(stock_close=c, index_close=m, freq="W", window=20, dimson_lags=0, min_periods=20)
    assert wk.index.equals(F.weekly_candles(open=c, high=c, low=c, close=c, volume=c)["close"].index)


def test_excess_return_known_answer_holiday_and_split_proof():
    idx = pd.DatetimeIndex(["2026-03-02", "2026-03-03", "2026-03-05", "2026-03-09"])      # 4 Mar a holiday
    s = pd.DataFrame({"A": [100.0, 102.0, 110.0, 121.0]}, index=idx)
    m = pd.Series([1000.0, 1000.0, 1050.0, 1100.0], index=idx)
    e = F.excess_return(stock_close=s, index_close=m, start="2026-03-04", end="2026-03-09")  # start -> 3 Mar
    assert e["A"] == pytest.approx((121 / 102 - 1) - (1100 / 1000 - 1))
    raw, ev = _bonus(s, "2026-03-05")
    assert F.excess_return(stock_close=F.adjust_prices(raw, ev), index_close=m, start="2026-03-02",
                           end="2026-03-09")["A"] == pytest.approx((121 / 100 - 1) - 0.10)
    assert np.isnan(F.excess_return(stock_close=s, index_close=m, start="2026-02-01", end="2026-03-09")["A"])


# ------------------------------------------------------------------------------------------------ risk units
def test_hybrid_r_unit_known_answers_and_nan_atr():
    assert F.hybrid_r_unit(entry=100.0, stop=95.0, atr_weekly13=8.0, atr_mult=1.0) == 8.0
    assert F.hybrid_r_unit(entry=100.0, stop=90.0, atr_weekly13=8.0, atr_mult=1.0) == 10.0
    assert F.hybrid_r_unit(entry=100.0, stop=95.0, atr_weekly13=np.nan, atr_mult=1.0) == 5.0
    s = F.hybrid_r_unit(entry=pd.Series([100.0, 50.0]), stop=pd.Series([95.0, 49.0]),
                        atr_weekly13=pd.Series([4.0, 3.0]), atr_mult=1.0)
    assert s.tolist() == [5.0, 3.0]


def test_hybrid_r_unit_matches_sizing_r_unit():
    from nq.risk.sizing import r_unit
    for e, s, a in [(100, 95, 8), (100, 90, 8), (100, 95, None), (321.5, 300.2, 18.7)]:
        assert F.hybrid_r_unit(entry=e, stop=s, atr_weekly13=np.nan if a is None else a, atr_mult=1.0) == \
            pytest.approx(r_unit(e, s, a, 1.0))


def test_circuit_lock_loss_known_answer_and_matches_gap_stress():
    assert F.circuit_lock_loss(price=100.0, band=0.20, sessions=3) == pytest.approx(48.8)
    assert F.circuit_lock_loss(price=100.0, band=0.05, sessions=1) == pytest.approx(5.0)
    from nq.risk.sizing import gap_stress
    g = gap_stress(10, 250.0, 12.0, 1000.0, 0.10, 3)
    assert g["circuit_loss_inr"] == pytest.approx(10 * F.circuit_lock_loss(price=250.0, band=0.10, sessions=3))


def test_every_parameter_is_required():
    import inspect
    for name in F.__all__:
        fn = getattr(F, name)
        defaults = [p for p in inspect.signature(fn).parameters.values() if p.default is not inspect.Parameter.empty]
        assert not defaults, f"{name} has hidden defaults: {[p.name for p in defaults]}"
