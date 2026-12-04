"""Parity report: nq.formulas.library against every existing implementation, each at ITS OWN parameters
(Build track item 4, stage 1; owner 2026-12-03). Measurement only: no existing implementation is changed.

Data: the vendor OHLCV cache data/ohlcv.pkl (adjusted, 2019-09..2026-06 as cached; gitignored), the live universe =
every name in the point-in-time Nifty 500 membership (nq.data.membership) at any time 2019-2026 that the cache holds,
the uncapped swing substrate's entries (research/substrate/tv_review/all_trades_uncapped.csv) for the per-trade
quantities, and the 2026-12-03 end-of-day scan rows for excess return.

    python pipelines/diagnostics/parity_formula_library_2026_12.py
Writes diagnostics/research/2026-12_formula_parity.json (summary statistics only; no prices).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from nq.formulas import library as F  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_formula_parity.json"
TOL = 1e-9


def _stat(a, b, *, rel=False):
    a, b = np.asarray(a, float), np.asarray(b, float)
    both_nan = np.isnan(a) & np.isnan(b)
    one_nan = np.isnan(a) ^ np.isnan(b)
    ok = ~np.isnan(a) & ~np.isnan(b)
    d = np.abs(a[ok] - b[ok])
    if rel:
        d = d / np.maximum(np.abs(b[ok]), 1e-12)
    return {"rows": int(a.size), "compared": int(ok.sum()), "both_nan": int(both_nan.sum()),
            "nan_mismatch": int(one_nan.sum()), "max_abs_diff" if not rel else "max_rel_diff": float(d.max()) if d.size else 0.0,
            "mismatch_rows": int((d > TOL).sum() + one_nan.sum())}


def load():
    from nq.data.membership import load_membership
    from nq.data.ohlcv import load_ohlcv_cache
    ohlcv = load_ohlcv_cache()
    mem = load_membership() or {}
    names = sorted(t for t in ohlcv if t in mem and any(b.year >= 2019 for _, b in mem[t]))
    ohlcv = {t: ohlcv[t].loc["2019-01-01":] for t in names if len(ohlcv[t].loc["2019-01-01":])}
    return ohlcv, mem


def wide(ohlcv, col):
    return pd.DataFrame({t: df[col] for t, df in ohlcv.items()}).sort_index()


def parity_weekly(ohlcv):
    from nq.data.weekly import build_weekly_panel
    panel = build_weekly_panel(ohlcv)
    names = sorted(panel["ticker"].unique())
    sub = {t: ohlcv[t] for t in names}
    w = F.weekly_candles(open=wide(sub, "Open"), high=wide(sub, "High"), low=wide(sub, "Low"),
                         close=wide(sub, "Close"), volume=wide(sub, "Volume"))
    key = lambda idx: F._week_key(pd.DatetimeIndex(idx))  # noqa: E731
    out, label_diff = {}, 0
    p = panel.copy()
    p["k"] = key(p["week_end"])
    for col, mine in (("o", "open"), ("h", "high"), ("l", "low"), ("c", "close"), ("v", "volume")):
        m = w[mine].copy()
        m.index = key(m.index)
        s = m.stack().rename("mine").reset_index()
        s.columns = ["k", "ticker", "mine"]
        j = p[["ticker", "k", col]].merge(s, on=["ticker", "k"], how="left")
        out[col] = _stat(j["mine"], j[col])
    lab = w["close"].stack().rename("c").reset_index()
    lab.columns = ["my_label", "ticker", "c"]
    lab["k"] = key(lab["my_label"])
    j = p[["ticker", "k", "week_end"]].merge(lab, on=["ticker", "k"], how="left")
    label_diff = int((pd.to_datetime(j["week_end"]) != pd.to_datetime(j["my_label"])).sum())
    sma = F.sma(w["close"], n=44, min_periods=44)
    sma.index = key(sma.index)
    s = sma.stack().rename("mine").reset_index()
    s.columns = ["k", "ticker", "mine"]
    j = p[["ticker", "k", "sma44"]].merge(s, on=["ticker", "k"], how="left")
    out["sma44"] = _stat(j["mine"], j["sma44"])
    return {"impl": "nq/data/weekly.build_weekly_panel (ISO week, = prep_weekly_rank)", "params": "ISO week; sma44 n=44",
            "fields": out, "week_label_differs_rows": label_diff,
            "cause_hint": "week label: the library labels a week by the PANEL's last trading date, weekly.py by the "
                          "stock's own last trading date; values are compared on the calendar-week key"}


def parity_daily_atr(ohlcv):
    from nq.data.indicators import atr as atr_repo
    h, lo, c = wide(ohlcv, "High"), wide(ohlcv, "Low"), wide(ohlcv, "Close")
    mine = F.atr(high=h, low=lo, close=c, n=14, method="wilder", first="hl", min_periods=14)
    a, b, gap_names = [], [], 0
    for t, df in ohlcv.items():
        r = pd.Series(atr_repo(df["High"].to_numpy(float), df["Low"].to_numpy(float), df["Close"].to_numpy(float), 14),
                      index=df.index)
        m = mine[t].reindex(df.index)
        a.append(m.to_numpy())
        b.append(r.to_numpy())
        gap_names += int(c[t].loc[df.index.min():df.index.max()].isna().any())
    return {"impl": "nq/data/indicators.atr (Wilder, Pine ta.atr)", "params": "daily, n=14, tr[0]=H-L",
            "stat": _stat(np.concatenate(a), np.concatenate(b), rel=True),
            "names_with_panel_gaps": gap_names,
            "cause_hint": "the repo runs each stock on its own dates (a missing day is skipped); the library runs on "
                          "the panel's dates and stops the Wilder recursion at a gap"}


def parity_weekly_atr13_and_r(ohlcv):
    import call_metrics as CM
    from nq.risk.sizing import r_unit
    tr = pd.read_csv(ROOT / "research" / "substrate" / "tv_review" / "all_trades_uncapped.csv")
    tr["t"] = tr["tv_symbol"].str.replace("NSE:", "", regex=False)
    tr = tr[(tr["t"].isin(ohlcv)) & (pd.to_datetime(tr["entry_date"]) >= "2019-01-01")]
    a_cm, a_lib, u_sz, u_lib = [], [], [], []
    for t, g in tr.groupby("t"):
        df = ohlcv[t]
        col = lambda k: df[[k]].set_axis([t], axis=1)                  # noqa: E731 - one shared column name
        w = F.weekly_candles(open=col("Open"), high=col("High"), low=col("Low"), close=col("Close"),
                             volume=col("Volume"))
        at = F.atr(high=w["high"], low=w["low"], close=w["close"], n=13, method="sma", first="nan", min_periods=13)
        at = at.iloc[:, 0]
        for e, en, st in zip(g["entry_date"], g["entry"], g["stop"]):
            x = CM.weekly_atr13_at(df.index, df["High"], df["Low"], df["Close"], e)
            ek = F._week_key(pd.DatetimeIndex([pd.Timestamp(e)]))[0]
            prior = at[F._week_key(at.index) < ek]
            y = float(prior.iloc[-1]) if len(prior) and np.isfinite(prior.iloc[-1]) else np.nan
            a_cm.append(np.nan if x is None else x)
            a_lib.append(y)
            u_sz.append(r_unit(en, st, x, 1.0))
            u_lib.append(F.hybrid_r_unit(entry=en, stop=st, atr_weekly13=np.nan if x is None else x, atr_mult=1.0))
    return [{"impl": "scripts/call_metrics.weekly_atr13_at (#244; EOD scan atr13 calls it)",
             "params": "weekly ISO, TR SMA n=13, completed weeks before the entry week",
             "stat": _stat(a_lib, a_cm, rel=True), "trades": len(a_cm)},
            {"impl": "nq/risk/sizing.r_unit", "params": "max(entry-stop, 1.0 x ATR13)",
             "stat": _stat(u_lib, u_sz), "trades": len(u_sz)}]


def parity_beta(ohlcv, mem):
    from nq.data import risk_features as RF
    c = wide(ohlcv, "Close")
    v = wide(ohlcv, "Volume")
    member = pd.DataFrame(False, index=c.index, columns=c.columns)
    for t in c.columns:
        for a, b in mem.get(t, []):
            member.loc[pd.Timestamp(a):pd.Timestamp(b), t] = True
    rs = c.pct_change(fill_method=None)
    mk = rs.where(member).mean(axis=1)
    idx_close = (1 + mk.fillna(0)).cumprod()
    dates = pd.DatetimeIndex(c.index)
    try:
        ref = RF.price_features(c, v, member, dates)["beta126"].unstack()
    except Exception as exc:  # noqa: BLE001 - the holdout guard or a shape change: report it
        return {"impl": "nq/data/risk_features.price_features beta126", "error": f"{type(exc).__name__}: {exc}"}
    mine = F.beta(stock_close=c, index_close=idx_close, freq="D", window=126, dimson_lags=0, min_periods=100)
    mine = mine.reindex(index=ref.index, columns=ref.columns).where(ref.notna() | ref.isna())
    mask = member.reindex(index=ref.index, columns=ref.columns).fillna(False)
    # cause check: the repo divides a PAIRWISE covariance (rows where the stock and the index both exist) by the
    # index variance over ALL rows of the window; the library uses the same rows for both. Rebuild the repo's
    # number from that definition and see whether it explains every mismatch.
    rm = mk
    repo_def = rs.rolling(126, min_periods=100).cov(rm).div(rm.rolling(126, min_periods=100).var(), axis=0)
    repo_def = repo_def.reindex(index=ref.index, columns=ref.columns)
    holes = rs.isna().rolling(126, min_periods=1).sum().reindex(index=ref.index, columns=ref.columns) > 0
    a, b = mine.where(mask).to_numpy(), ref.where(mask).to_numpy()
    diff = np.abs(a - b) / np.maximum(np.abs(b), 1e-12) > 1e-9
    diff |= np.isnan(a) ^ np.isnan(b)
    cause = {"mismatch_rows": int(diff.sum()),
             "of_which_window_has_missing_stock_days": int((diff & holes.to_numpy()).sum()),
             "repo_definition_rebuilt_max_rel_diff_vs_repo": float(np.nanmax(np.abs(repo_def.where(mask).to_numpy() - b)
                                                                  / np.maximum(np.abs(b), 1e-12)))}
    return {"cause_check": cause, "impl": "nq/data/risk_features.price_features beta126", "params": "daily, 126 sessions, min 100, vs EW members",
            "stat": _stat(mine.where(mask).to_numpy().ravel(), ref.where(mask).to_numpy().ravel(), rel=True),
            "cause_hint": "pandas rolling cov/var vs the library's masked OLS: differences are floating-point unless "
                          "a window's valid-row set differs"}


def parity_circuit():
    from nq.risk.sizing import gap_stress
    a, b = [], []
    for px in (50.0, 333.3, 2500.0):
        for band in (0.02, 0.05, 0.10, 0.20):
            for n in (1, 2, 3, 5):
                a.append(F.circuit_lock_loss(price=px, band=band, sessions=n) * 7)
                b.append(gap_stress(7, px, 1.0, 1000.0, band, n)["circuit_loss_inr"])
    return {"impl": "nq/risk/sizing.gap_stress circuit leg", "params": "price x (1-(1-band)^sessions) x shares",
            "stat": _stat(a, b), "grid_rows": len(a)}


def parity_excess():
    import call_metrics as CM
    d = json.loads((ROOT / "results" / "daily_risk_scan.json").read_text(encoding="utf-8"))
    day = sorted(d["scans"])[-1]
    tri = CM.load_tri()
    ts = pd.Series({pd.Timestamp(x): v for x, v in tri})
    a, b = [], []
    for p in d["scans"][day]["positions"]:
        if p.get("excess_pct") is None or p.get("pnl_pct") is None:
            continue
        s = pd.DataFrame({"x": [1.0, 1.0 + p["pnl_pct"] / 100.0]},
                         index=pd.DatetimeIndex([p["entry_date"], p.get("last_date") or day]))
        e = F.excess_return(stock_close=s, index_close=ts, start=p["entry_date"], end=p.get("last_date") or day)
        a.append(100 * e["x"])
        b.append(p["excess_pct"])
    return {"impl": f"scripts/eod_risk_scan excess_pct (scan {day})", "params": "pnl% - Midcap 150 TRI % same dates",
            "stat": _stat(np.round(a, 3), b), "rows": len(a)}


def main() -> int:
    ohlcv, mem = load()
    rep = {"universe_names": len(ohlcv), "window": [str(min(df.index.min() for df in ohlcv.values()).date()),
                                                    str(max(df.index.max() for df in ohlcv.values()).date())],
           "tolerance": TOL}
    rep["weekly_candles_vs_weekly_py"] = parity_weekly(ohlcv)
    rep["atr_daily_wilder_vs_indicators"] = parity_daily_atr(ohlcv)
    rep["atr13_weekly_vs_call_metrics"], rep["hybrid_r_unit_vs_sizing"] = parity_weekly_atr13_and_r(ohlcv)
    rep["beta_vs_risk_features_beta126"] = parity_beta(ohlcv, mem)
    rep["circuit_vs_gap_stress"] = parity_circuit()
    rep["excess_vs_eod_scan"] = parity_excess()
    OUT.write_text(json.dumps(rep, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(rep, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
