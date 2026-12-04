"""Formula library, stage 1 (IDEA-20; Build track item 4; owner 2026-12-03). LIBRARY ONLY: no live code reads it yet.

One definition per quantity, so the per-script re-derivations of the same numbers (each with its own window, warm-up
and week convention) can later be retired in favour of these, after an owner-approved switch-over PR.

Conventions
  * Pure and deterministic: no I/O, no clock, no globals.
  * Vectorised over dates x stocks: price inputs are wide DataFrames (index = trading dates ascending, columns =
    stocks); an index series is a Series on the same dates.
  * No hidden defaults: every window and parameter is a required keyword argument.
  * No peeking: every value at date t is a function of data at dates <= t only (tested by appending later data).
  * NaN means "no data": a window containing a NaN yields NaN unless ``min_periods`` says otherwise.
  * Prices must already be adjusted for splits and bonuses (``adjust_prices`` builds them from raw exchange prices and
    corporate-action factors); every function here is then unchanged by a split.

Week definition (owner): a week ends on the LAST TRADING DAY of its calendar week (Monday to Sunday), so a holiday
Friday makes Thursday the week's close. This equals the repo's ISO-week grouping in nq/data/weekly.py and
scripts/run_bhanushali_weekly_rank.prep_weekly_rank. It DIFFERS from ``resample("W-FRI")`` / ``to_period("W-FRI")``
(nq/data/risk_features.fridays, nq/research/breadth50, nq/research/layer_gate) only for a weekend session (a
Saturday budget or Sunday Muhurat session): W-FRI files it in the next week; the calendar week keeps it in its own.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

__all__ = ["adjust_prices", "weekly_candles", "sma", "true_range", "atr", "returns", "beta", "excess_return",
           "hybrid_r_unit", "circuit_lock_loss"]


# --------------------------------------------------------------------------------------------- adjustment
def adjust_prices(raw: pd.DataFrame, event_factors: pd.DataFrame) -> pd.DataFrame:
    """Back-adjust raw exchange prices. ``event_factors`` is a dates x stocks frame holding, on each ex-date, the
    multiplicative factor of that event (1:1 bonus -> 0.5; FV 10 -> 2 split -> 0.2) and 1 or NaN elsewhere. A price
    on date d is multiplied by the product of the factors of every ex-date strictly after d, so the latest prices
    are unchanged and history is restated onto today's share basis."""
    f = event_factors.reindex(index=raw.index, columns=raw.columns).fillna(1.0).astype(float)
    later = f.iloc[::-1].cumprod().iloc[::-1]          # product over dates >= d
    return raw * later.shift(-1).fillna(1.0)            # strictly after d


# --------------------------------------------------------------------------------------------- weeks
def _week_key(idx: pd.DatetimeIndex) -> np.ndarray:
    iso = pd.DatetimeIndex(idx).isocalendar()
    return iso["year"].to_numpy().astype(np.int64) * 100 + iso["week"].to_numpy().astype(np.int64)


def weekly_candles(*, open: pd.DataFrame, high: pd.DataFrame, low: pd.DataFrame, close: pd.DataFrame,  # noqa: A002
                   volume: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Weekly OHLCV, dates x stocks, labelled by each calendar week's last trading date in the panel. Per stock:
    open = first non-NaN daily open of the week, high = max, low = min, close = last non-NaN close, volume = sum,
    days = number of sessions the stock traded. A week in which the stock never traded is NaN (days 0)."""
    idx = pd.DatetimeIndex(close.index)
    key = _week_key(idx)
    label = pd.Series(idx, index=idx).groupby(key).max()               # last trading date of each week
    g = lambda df: df.groupby(key)                                      # noqa: E731
    out = {"open": g(open).first(), "high": g(high).max(), "low": g(low).min(), "close": g(close).last(),
           "volume": g(volume).sum(min_count=1), "days": g(close.notna()).sum()}
    for k in out:
        out[k].index = pd.DatetimeIndex(label.loc[out[k].index].values, name=close.index.name)
    return out


# --------------------------------------------------------------------------------------------- averages
def sma(x: pd.DataFrame | pd.Series, *, n: int, min_periods: int) -> pd.DataFrame | pd.Series:
    """Trailing simple moving average over the last n rows (days for daily input, weeks for weekly input)."""
    return x.rolling(n, min_periods=min_periods).mean()


def true_range(*, high, low, close, first: str):
    """max(H - L, |H - C_prev|, |L - C_prev|). ``first`` sets the bar with no previous close: "hl" uses H - L
    (Pine ta.tr, nq/data/features.true_range); "nan" leaves it NaN (scripts/call_metrics.weekly_atr13_at)."""
    pc = close.shift(1)
    a, b, c = high - low, (high - pc).abs(), (low - pc).abs()
    tr = np.maximum(a, np.maximum(b, c))                                # NaN where pc is NaN
    if first == "hl":
        tr = tr.where(pc.notna(), a)
    elif first != "nan":
        raise ValueError("first must be 'hl' or 'nan'")
    return tr


def atr(*, high, low, close, n: int, method: str, first: str, min_periods: int):
    """Average true range over n bars. method "sma": the simple mean of the last n true ranges (the #244 / hybrid-R
    weekly ATR13). method "wilder": Wilder's RMA, alpha = 1/n, seeded with the simple mean of the first n true ranges
    (Pine ta.atr, nq/data/indicators.atr). Daily or weekly by what is passed in."""
    tr = true_range(high=high, low=low, close=close, first=first)
    if method == "sma":
        return tr.rolling(n, min_periods=min_periods).mean()
    if method == "wilder":
        return tr.apply(lambda s: _rma(s, n))
    raise ValueError("method must be 'sma' or 'wilder'")


def _rma(s: pd.Series, n: int) -> pd.Series:
    v = s.to_numpy(float)
    out = np.full(len(v), np.nan)
    ok = np.flatnonzero(np.isfinite(v))
    if len(ok) < n:
        return pd.Series(out, index=s.index)
    start = ok[0]
    seg = v[start:]
    if not np.isfinite(seg[:n]).all():                                   # a gap in the seed window: no value
        return pd.Series(out, index=s.index)
    acc = seg[:n].mean()
    out[start + n - 1] = acc
    for i in range(n, len(seg)):
        if not np.isfinite(seg[i]):
            break                                                         # a gap ends the recursion: NaN onward
        acc = (acc * (n - 1) + seg[i]) / n
        out[start + i] = acc
    return pd.Series(out, index=s.index)


# --------------------------------------------------------------------------------------------- returns and beta
def returns(close, *, freq: str):
    """Simple returns of adjusted closes. freq "D": day on day. freq "W": week on week on calendar-week closes."""
    if freq == "W":
        idx = pd.DatetimeIndex(close.index)
        close = close.groupby(_week_key(idx)).last()
        close.index = pd.DatetimeIndex(pd.Series(idx, index=idx).groupby(_week_key(idx)).max().values)
    elif freq != "D":
        raise ValueError("freq must be 'D' or 'W'")
    return close.pct_change(fill_method=None)


def beta(*, stock_close: pd.DataFrame, index_close: pd.Series, freq: str, window: int, dimson_lags: int,
         min_periods: int) -> pd.DataFrame:
    """Rolling OLS beta of each stock's return on the index return over the last ``window`` returns at ``freq``.
    dimson_lags = 0: cov(r_s, r_m) / var(r_m). dimson_lags = k >= 1 (Dimson 1979): r_s is regressed on r_m(t),
    r_m(t-1) .. r_m(t-k) jointly and beta is the SUM of the k + 1 slopes, which corrects the downward bias of thinly
    traded names. Per stock, a window uses only rows where the stock and every regressor are present; fewer than
    ``min_periods`` such rows gives NaN."""
    rs = returns(stock_close, freq=freq)
    rm = returns(index_close.to_frame("m"), freq=freq)["m"].reindex(rs.index)
    X = np.column_stack([rm.shift(j).to_numpy(float) for j in range(dimson_lags + 1)])     # T x K
    Y = rs.to_numpy(float)                                                                 # T x N
    T, N = Y.shape
    K = X.shape[1]
    m = np.isfinite(Y) & np.isfinite(X).all(axis=1)[:, None]                               # T x N
    Xz = np.where(np.isfinite(X), X, 0.0)
    Yz = np.where(m, Y, 0.0)
    mf = m.astype(float)

    def roll(a):                                                                           # trailing window sums
        c = np.cumsum(np.concatenate([np.zeros((1,) + a.shape[1:]), a], axis=0), axis=0)
        return c[window:] - c[:-window] if T >= window else np.zeros((0,) + a.shape[1:])

    cnt = roll(mf)                                                                         # (T-w+1) x N
    sx = np.stack([roll(mf * Xz[:, [i]]) for i in range(K)], axis=-1)                      # .. x N x K
    sy = roll(Yz)
    sxx = np.stack([np.stack([roll(mf * (Xz[:, [i]] * Xz[:, [j]])) for j in range(K)], -1) for i in range(K)], -2)
    sxy = np.stack([roll(Yz * Xz[:, [i]]) for i in range(K)], axis=-1)
    with np.errstate(invalid="ignore", divide="ignore"):
        cxx = sxx - sx[..., :, None] * sx[..., None, :] / cnt[..., None, None]
        cxy = sxy - sx * (sy / cnt)[..., None]
        det_ok = np.abs(np.linalg.det(np.where(np.isfinite(cxx), cxx, 0.0))) > 1e-18
        coef = np.full(cxy.shape, np.nan)
        good = det_ok & (cnt >= max(min_periods, K + 1))
        if good.any():
            coef[good] = np.linalg.solve(cxx[good], cxy[good][..., None])[..., 0]
    out = np.full((T, N), np.nan)
    if T >= window:
        out[window - 1:] = coef.sum(axis=-1)
    return pd.DataFrame(out, index=rs.index, columns=rs.columns)


def excess_return(*, stock_close: pd.DataFrame, index_close: pd.Series, start, end) -> pd.Series:
    """Per stock: stock return minus index return between the last closes on or before ``start`` and ``end``
    (arithmetic difference of simple returns). ``start`` / ``end`` are dates, or Series of dates by stock."""
    cols = stock_close.columns
    st = start if isinstance(start, pd.Series) else pd.Series(pd.Timestamp(start), index=cols)
    en = end if isinstance(end, pd.Series) else pd.Series(pd.Timestamp(end), index=cols)
    sc, ic = stock_close.ffill(), index_close.ffill()
    out = {}
    for c in cols:
        a, b = sc[c].loc[:st[c]], sc[c].loc[:en[c]]
        ia, ib = ic.loc[:st[c]], ic.loc[:en[c]]
        if not (len(a) and len(b) and len(ia) and len(ib)) or not all(np.isfinite([a.iloc[-1], b.iloc[-1]])):
            out[c] = np.nan
            continue
        out[c] = (b.iloc[-1] / a.iloc[-1] - 1.0) - (ib.iloc[-1] / ia.iloc[-1] - 1.0)
    return pd.Series(out, dtype=float)


# --------------------------------------------------------------------------------------------- risk units
def hybrid_r_unit(*, entry, stop, atr_weekly13, atr_mult: float):
    """Hybrid R per share = max(entry - stop, atr_mult x weekly ATR13). With no finite ATR it is entry - stop.
    Elementwise over scalars, arrays, Series or DataFrames."""
    dist = np.asarray(entry, dtype=float) - np.asarray(stop, dtype=float)
    a = np.asarray(atr_weekly13, dtype=float) * atr_mult
    a = np.where(np.isfinite(a) & (a > 0), a, 0.0)
    out = np.maximum(dist, a)
    if isinstance(entry, (pd.Series, pd.DataFrame)):
        return entry.__class__(out, index=entry.index, **({"columns": entry.columns} if isinstance(entry, pd.DataFrame) else {}))
    return out if np.ndim(out) else float(out)


def circuit_lock_loss(*, price, band, sessions: int):
    """Loss per share from ``price`` if the stock closes at its lower price band for ``sessions`` sessions in a row:
    price x (1 - (1 - band) ** sessions). Elementwise."""
    out = np.asarray(price, dtype=float) * (1.0 - (1.0 - np.asarray(band, dtype=float)) ** sessions)
    if isinstance(price, (pd.Series, pd.DataFrame)):
        return price.__class__(out, index=price.index, **({"columns": price.columns} if isinstance(price, pd.DataFrame) else {}))
    return out if np.ndim(out) else float(out)
