"""Blind replica of the 2026-12 sizing / cluster / active-share MEASUREMENT.

Written from diagnostics/research/2026-12_sizing_cluster_METHOD.md only. Does not read the study script,
its json/md/csv outputs or its calibration.json. Engine outputs (.cache/sizing_cluster/*.pkl) are inputs.
Run from repo root:  python diagnostics/research/2026-12_sizing_cluster/replica/replica.py
"""
from __future__ import annotations

import glob
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics"), str(ROOT / "pipelines" / "research")]
OUT = Path(__file__).resolve().parent
CACHE = ROOT / ".cache" / "sizing_cluster"
W0, W1 = pd.Timestamp("2019-03-01"), pd.Timestamp("2024-06-28")
TEN_L = 1_000_000.0
CONFIGS = ["cap_a", "cap_b", "cap_b_nocl", "cap_a_cl1", "cap_a_cl2", "cap_a_cl3", "unc_a", "unc_b"]
LIVE_OHLCV = Path("C:/ns-techm/data/ohlcv.pkl")


def load(cfg, path):
    return pd.read_pickle(CACHE / f"{cfg}__{path}.pkl")


def is_unc(cfg):
    return cfg.startswith("unc")


# ---------------------------------------------------------------- indicators
def weekly_atr13(df: pd.DataFrame) -> pd.Series:
    """Weekly true-range ATR(13), simple mean of 13 TRs; index = W-FRI week label."""
    w = pd.DataFrame({"h": df["High"].resample("W-FRI").max(), "l": df["Low"].resample("W-FRI").min(),
                      "c": df["Close"].resample("W-FRI").last()}).dropna()
    pc = w["c"].shift(1)
    tr = pd.concat([w["h"] - w["l"], (w["h"] - pc).abs(), (w["l"] - pc).abs()], axis=1).max(axis=1)
    tr.iloc[0] = w["h"].iloc[0] - w["l"].iloc[0]
    return tr.rolling(13).mean()


def atr_before(atr: pd.Series, d: pd.Timestamp) -> float:
    """ATR over completed weeks strictly before the ISO week containing d (signal week = prior week)."""
    week_label = d.normalize() + pd.Timedelta(days=(4 - d.dayofweek) % 7)
    s = atr[atr.index < week_label - pd.Timedelta(days=6)]
    s = s.dropna()
    return float(s.iloc[-1]) if len(s) else np.nan


def adv20_before(df: pd.DataFrame, d: pd.Timestamp) -> float:
    rv = (df["Close"] * df["Volume"]).rolling(20).mean()
    s = rv[rv.index < d].dropna()
    return float(s.iloc[-1]) if len(s) else np.nan


# ---------------------------------------------------------------- part 1: B calibration
def calibrate(u):
    out = {}
    for book in ("CAP", "UNC"):
        cfg = "cap_a" if book == "CAP" else "unc_a"
        d = load(cfg, "base")
        led, nav = d["ledger"].copy(), d["nav"]
        rows = []
        for _, r in led.iterrows():
            df = u.get(r.tkr)
            risk = r.entry - r.stop0
            if df is None or risk <= 0:
                continue
            atr = atr_before(weekly_atr13(df), r.entry_date)
            adv = adv20_before(df, r.entry_date)
            E = TEN_L if book == "UNC" else float(nav[nav.index < r.entry_date].iloc[-1])
            rows.append(dict(tkr=r.tkr, entry_date=r.entry_date, entry=r.entry, risk=risk, atr=atr, adv=adv, E=E))
        f = pd.DataFrame(rows)
        f["runit"] = np.maximum(f.risk, f.atr.fillna(0))
        a_risk = np.minimum(0.02, 0.20 * f.risk / f.entry)            # shares_a * risk / E
        target = float(a_risk.mean())

        def b_risk(B):
            x = np.minimum.reduce([B * f.risk / f.runit, 0.20 * f.risk / f.entry,
                                   0.05 * f.adv.fillna(np.inf) * f.risk / (f.entry * f.E)])
            return float(np.mean(x))

        lo, hi = 1e-5, 0.5
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            (lo, hi) = (mid, hi) if b_risk(mid) < target else (lo, mid)
        B = 0.5 * (lo + hi)
        # window-only variant (entries in 2019-03-01..2024-06-28)
        m = (f.entry_date >= W0) & (f.entry_date <= W1)
        tgt_w = float(a_risk[m].mean())
        fw = f[m]

        def b_risk_w(B):
            x = np.minimum.reduce([B * fw.risk / fw.runit, 0.20 * fw.risk / fw.entry,
                                   0.05 * fw.adv.fillna(np.inf) * fw.risk / (fw.entry * fw.E)])
            return float(np.mean(x))
        lo, hi = 1e-5, 0.5
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            (lo, hi) = (mid, hi) if b_risk_w(mid) < tgt_w else (lo, mid)
        Bw = 0.5 * (lo + hi)
        # actual (a) risk from the base plog first row of each position
        act_a = achieved_risk(cfg)
        act_b = achieved_risk(cfg.replace("_a", "_b"))
        out[book] = dict(n_fills=int(len(f)), n_atr_nan=int(f.atr.isna().sum()), target_mean_risk=target,
                         B=B, B_rupees_at_10L=B * TEN_L, achieved_mean_risk_a_plog=act_a,
                         achieved_mean_risk_b_run=act_b, window_only_B=Bw, window_only_target=tgt_w,
                         notional_binds_share_a=float((0.20 * f.risk / f.entry < 0.02).mean()))
    return out


def achieved_risk(cfg):
    d = load(cfg, "base")
    p, nav = d["plog"], d["nav"]
    first = p.sort_values("date").groupby(["tkr", "entry"], as_index=False).first()
    vals = []
    for _, r in first.iterrows():
        E = TEN_L if is_unc(cfg) else float(nav[nav.index < r.date].iloc[-1])
        vals.append(r.shares * r.risk0 / E)
    return float(np.mean(vals))


# ---------------------------------------------------------------- part 2: path metrics
def daily_ret(cfg, nav):
    s = nav[(nav.index >= W0 - pd.Timedelta(days=10)) & (nav.index <= W1)]
    if is_unc(cfg):
        r = s.diff() / TEN_L
    else:
        r = s.pct_change()
    return r[r.index >= W0].dropna()


def sharpe(r):
    return float(r.mean() / r.std(ddof=1) * np.sqrt(252))


def weekly(cfg, nav):
    s = nav[nav.index <= W1]
    wk = s.resample("W-FRI").last()
    r = (wk.diff() / TEN_L) if is_unc(cfg) else wk.pct_change()
    return r[r.index >= W0].dropna()


def max_dd(cfg, nav):
    s = nav[(nav.index >= W0) & (nav.index <= W1)]
    if is_unc(cfg):
        eq = 1 + (s - s.iloc[0]) / TEN_L
    else:
        eq = s / s.iloc[0]
    return float((1 - eq / eq.cummax()).max() * 100)


def after_tax_cagr(cfg, nav, led):
    s = nav[(nav.index >= W0) & (nav.index <= W1)]
    realised = led[(led.reason != "eos") & (led.exit_date >= W0) & (led.exit_date <= W1)]
    by_year = realised.groupby(realised.exit_date.dt.year)["net_pnl"].sum()
    years_days = (s.index[-1] - s.index[0]).days / 365.25
    if is_unc(cfg):
        vals = []
        for y, g in s.groupby(s.index.year):
            start = float(nav[nav.index < g.index[0]].iloc[-1]) if (nav.index < g.index[0]).any() else g.iloc[0]
            pnl = float(g.iloc[-1] - start)
            vals.append((pnl - 0.2 * max(0.0, float(by_year.get(y, 0.0)))) / TEN_L)
        total = sum((float(g.iloc[-1] - (nav[nav.index < g.index[0]].iloc[-1])) - 0.2 * max(0.0, float(by_year.get(y, 0.0))))
                    for y, g in s.groupby(s.index.year)) / TEN_L
        return float(np.mean(vals)), float(total / years_days)
    r = s.pct_change().fillna(0.0)
    A = (1 + r).cumprod()
    for y, g in s.groupby(s.index.year):
        tax = 0.2 * max(0.0, float(by_year.get(y, 0.0)))
        frac = tax / float(g.iloc[-1])
        A.loc[A.index > g.index[-1]] *= (1 - frac)
        A.loc[g.index[-1]] *= (1 - frac)
    return float(A.iloc[-1] ** (1 / years_days) - 1), None


def path_metrics():
    from explore_blend_drawdown_sizing import boot_dd
    res = {}
    for cfg in CONFIGS:
        rows = []
        for k in range(20):
            d = load(cfg, f"p{k}")
            nav, led = d["nav"], d["ledger"]
            wk = weekly(cfg, nav).to_numpy(float)
            atc, atc2 = after_tax_cagr(cfg, nav, led)
            rows.append(dict(path=k, sharpe=sharpe(daily_ret(cfg, nav)), at_cagr=atc, at_alt=atc2,
                             p95_dd=float(np.percentile(boot_dd(wk, 156, 8, n=10_000), 95)),
                             max_dd=max_dd(cfg, nav)))
        res[cfg] = pd.DataFrame(rows)
    summ = {}
    for cfg, df in res.items():
        q = lambda c: [float(df[c].median()), float(df[c].quantile(.05)), float(df[c].quantile(.95))]
        e = dict(sharpe=q("sharpe"), at_cagr=q("at_cagr"), p95_dd=q("p95_dd"), max_dd=q("max_dd"))
        if is_unc(cfg):
            e["at_alt_total_per_year"] = q("at_alt")
        base = res["unc_a"] if is_unc(cfg) else res["cap_a"]
        if cfg not in ("cap_a", "unc_a"):
            dif = df.sharpe - base.sharpe
            e["paired_sharpe_diff"] = [float(dif.median()), float(dif.quantile(.05)), float(dif.quantile(.95))]
            e["paths_sharpe_up"] = int((dif > 0).sum())
            for c in ("at_cagr", "p95_dd", "max_dd"):
                dd = df[c] - base[c]
                e[f"paired_{c}_diff"] = [float(dd.median()), float(dd.quantile(.05)), float(dd.quantile(.95))]
            # per-year paired return difference
            yrs = []
            for k in range(20):
                ya = yearly_ret(cfg, load(cfg, f"p{k}")["nav"])
                yb = yearly_ret(cfg, load("unc_a" if is_unc(cfg) else "cap_a", f"p{k}")["nav"])
                yrs.append(ya - yb)
            yd = pd.concat(yrs, axis=1).median(axis=1)
            e["per_year_median_diff"] = {int(y): float(v) for y, v in yd.items()}
            e["positive_years"] = int((yd > 0).sum())
        summ[cfg] = e
    # also cap/uncap paired vs cap_a explicitly for cap_b vs cap_a is above
    return summ, {k: v.to_dict(orient="list") for k, v in res.items()}


def yearly_ret(cfg, nav):
    s = nav[nav.index <= W1]
    out = {}
    for y in range(2019, 2025):
        g = s[(s.index.year == y) & (s.index >= W0)]
        prev = s[s.index < g.index[0]]
        st = float(prev.iloc[-1]) if len(prev) else float(g.iloc[0])
        out[y] = (g.iloc[-1] - st) / TEN_L if is_unc(cfg) else g.iloc[-1] / st - 1
    return pd.Series(out)


# ---------------------------------------------------------------- part 3: base trade metrics
def trade_metrics(cfg):
    d = load(cfg, "base")
    led, nav, p = d["ledger"], d["nav"], d["plog"]
    s = led[led.reason.isin(["stop", "stop_part"]) & (led.entry_date >= W0) & (led.entry_date <= W1)]
    s = s[(s.entry - s.stop0) / s.entry > 0.005]
    x = s.net_pnl
    q = {f"p{k}": float(x.quantile(k / 100)) for k in (5, 25, 50, 75, 95)}
    out = dict(n=int(len(x)), mean=float(x.mean()), sd=float(x.std(ddof=1)),
               cv=float(x.std(ddof=1) / abs(x.mean())), worst=float(x.min()), iqr=q["p75"] - q["p25"], **q)
    if not is_unc(cfg):
        eq = np.array([float(nav[nav.index < r].iloc[-1]) for r in s.entry_date])
        pct = x.to_numpy() / eq * 100
        out["pct_equity"] = dict(mean=float(pct.mean()), sd=float(pct.std(ddof=1)), worst=float(pct.min()))
    days = nav[(nav.index >= W0) & (nav.index <= W1)].index
    pw = p[(p.date >= W0) & (p.date <= W1)]
    npos = pw.groupby("date").size().reindex(days, fill_value=0)
    out["mean_positions"] = float(npos.mean())
    out["median_positions"] = float(npos.median())
    out["share_days_ge5"] = float((npos >= 5).mean())
    if not is_unc(cfg):
        inv = (pw.groupby("date")["notional"].sum() / pw.groupby("date")["equity"].first()).reindex(days, fill_value=0)
        out["idle_cash"] = float(1 - inv.mean())
    first = p.sort_values("date").groupby(["tkr", "entry"], as_index=False).first()
    first = first[(first.date >= W0) & (first.date <= W1)]
    E = np.array([TEN_L if is_unc(cfg) else float(nav[nav.index < r].iloc[-1]) for r in first.date])
    w = first.shares * first.entry / E
    out["notional_cap_bind_share_at_entry"] = float((w >= 0.199).mean())
    out["skipped_cash"], out["cl_skips"] = d["skipped_cash"], d["cl_skips"]
    return out


# ---------------------------------------------------------------- clusters
class Clusters:
    def __init__(self):
        c = pd.read_parquet(ROOT / "data" / "peer_clusters.parquet")
        self.me = np.array(sorted(c.month_end.unique()))
        self.map = {m: dict(zip(g.symbol, g.cluster)) for m, g in c.groupby("month_end")}

    def of(self, tkr, d):
        d = np.datetime64(pd.Timestamp(d))
        prev = self.me[self.me < d]
        if not len(prev):
            return None
        return self.map[pd.Timestamp(prev[-1])].get(tkr)


def stat_boot_mean_diff(flag, r, block=8, n=5000, seed=7):
    rng = np.random.default_rng(seed)
    T = len(r)
    flag, r = np.asarray(flag, bool), np.asarray(r, float)
    diffs = []
    for _ in range(n):
        idx = np.empty(T, int)
        idx[0] = rng.integers(0, T)
        for k in range(1, T):
            idx[k] = rng.integers(0, T) if rng.random() < 1 / block else (idx[k - 1] + 1) % T
        f, x = flag[idx], r[idx]
        if f.any() and (~f).any():
            diffs.append(x[f].mean() - x[~f].mean())
    return [float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))]


def cluster_backtest(CL):
    d = load("cap_a", "base")
    p, nav = d["plog"], d["nav"]
    s = nav[nav.index <= W1]
    wk = s.resample("W-FRI").last()
    lastday = s.groupby(s.resample("W-FRI").last().reindex(s.index, method="bfill").index).size()  # unused
    # last trading day of each W-FRI week
    lbl = s.index.to_series().resample("W-FRI").last()
    rows = []
    for w_lbl, day in lbl.items():
        if day < W0 or day > W1:
            continue
        held = p[p.date == day]
        cl = [CL.of(t, day) for t in held.tkr]
        cnt = pd.Series([c for c in cl if c is not None]).value_counts()
        rows.append(dict(week=w_lbl, day=day, npos=len(held), maxcl=int(cnt.max()) if len(cnt) else 0))
    f = pd.DataFrame(rows).set_index("week")
    f["flag"] = f.maxcl >= 3
    nxt = wk.pct_change().shift(-1)
    f["next_ret"] = nxt.reindex(f.index)
    g = f.dropna(subset=["next_ret"])
    diff = float(g.next_ret[g.flag].mean() - g.next_ret[~g.flag].mean())
    ci = stat_boot_mean_diff(g.flag.values, g.next_ret.values)
    lr = np.log1p(g.next_ret)
    neg = lr < 0
    dd_share = float(-lr[neg & g.flag].sum() / -lr[neg].sum())
    # variant: only weeks starting underwater (NAV at the Friday below its prior peak)
    wkw = wk.reindex(g.index)
    peak = wk.cummax().reindex(g.index)
    uw = wkw < peak
    dd_share_uw = float(-lr[neg & g.flag & uw].sum() / -lr[neg & uw].sum())
    per_year = {}
    for y, gy in g.groupby(g.index.year):
        if gy.flag.any() and (~gy.flag).any():
            per_year[int(y)] = float(gy.next_ret[gy.flag].mean() - gy.next_ret[~gy.flag].mean())
    return dict(n_weeks=int(len(f)), share_flagged=float(f.flag.mean()), mean_next_diff=diff, ci95=ci,
                mean_flagged=float(g.next_ret[g.flag].mean()), mean_rest=float(g.next_ret[~g.flag].mean()),
                dd_contribution_share=dd_share, dd_contribution_share_underwater_at_start=dd_share_uw,
                dd_count_share=float((neg & g.flag).sum() / neg.sum()),
                share_weeks_flagged_in_returns=float(g.flag.mean()), per_year_diff=per_year)


# ---------------------------------------------------------------- live
def live_snapshots():
    folders = sorted(glob.glob(str(ROOT / "results" / "archive" / "*" / "paper_portfolio_weekly.json")))
    by_date = {}
    for f in folders:
        name = Path(f).parent.name
        by_date[name[:10]] = f          # sorted -> last folder per date wins
    out = {}
    for dte, f in sorted(by_date.items()):
        out[pd.Timestamp(dte)] = json.load(open(f))
    return out


def live(CL, B_unc):
    a = pd.read_csv(ROOT / "results" / "attribution_ledger.csv", parse_dates=["bought_date", "close_date", "signal_date"])
    a = a[(a.bought_date >= "2026-07-01") & a.state.isin(["closed", "open"])].copy()
    lo = pd.read_pickle(LIVE_OHLCV)
    tri = pd.read_csv(ROOT / "diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv", parse_dates=["date"]).set_index("date")["tri"]
    snaps = live_snapshots()
    rows = []
    for _, r in a.iterrows():
        df = lo.get(r.ticker)
        risk = r.entry - r.stop
        atr = atr_before(weekly_atr13(df), r.bought_date) if df is not None else np.nan
        runit = max(risk, atr) if np.isfinite(atr) else risk
        closed = r.state == "closed"
        if closed:
            exit_d, exit_px = r.close_date, r.close_price
            dR = r.designed_r if pd.notna(r.designed_r) else r.r_multiple
        else:
            exit_d = df.index.max() if df is not None else pd.NaT
            exit_px = float(df.Close.iloc[-1]) if df is not None else np.nan
            dR = (exit_px - r.entry) / risk
        ret = exit_px / r.entry - 1
        # tri excess
        if pd.notna(exit_d) and exit_d <= tri.index.max():
            t0 = tri[tri.index < r.bought_date].iloc[-1]
            t1 = tri[tri.index <= exit_d].iloc[-1]
            xr = (ret - (t1 / t0 - 1)) * r.entry / risk
        else:
            xr = np.nan
        # money R: 10L book shares if it held the call
        sh = None
        for dte, s in snaps.items():
            pos = s["positions"].get(r.ticker)
            if pos and pos.get("entry_date") == str(r.bought_date.date()):
                sh = float(pos["shares"])
        held = sh is not None
        if sh is None:
            sh = 200000.0 / r.entry
        money_R = sh * (exit_px - r.entry) / (B_unc * TEN_L)
        rows.append(dict(ticker=r.ticker, bought=r.bought_date, state=r.state, exit=exit_d, reason=r.exit_reason,
                         entry=r.entry, stop=r.stop, risk=risk, atr13w=atr, runit=runit,
                         call_shares=float(r.shares) if pd.notna(r.shares) else 200000.0 / r.entry,
                         rupee_risk=(float(r.shares) if pd.notna(r.shares) else 200000.0 / r.entry) * risk,
                         designed_R=dR, hybrid_R=dR * risk / runit, excess_R=xr, money_R=money_R, held_10l=held))
    t = pd.DataFrame(rows)
    t.to_csv(OUT / "replica_live_r_table.csv", index=False)
    c = t[t.state == "closed"]
    res = dict(n_rows=int(len(t)), n_closed=int(len(c)), rupee_risk_min=float(c.rupee_risk.min()),
               rupee_risk_max=float(c.rupee_risk.max()),
               rupee_risk_card_2L_min=float((200000 * c.risk / c.entry).min()),
               rupee_risk_card_2L_max=float((200000 * c.risk / c.entry).max()),
               mean_designed_R=float(c.designed_R.mean()), mean_hybrid_R=float(c.hybrid_R.mean()),
               mean_excess_R=float(c.excess_R.mean()), n_excess=int(c.excess_R.notna().sum()),
               mean_money_R=float(c.money_R.mean()), n_atr_binds=int((c.atr13w > c.risk).sum()))
    # shared stops
    st = c[c.reason.isin(["stop", "stop_part"])].copy()
    st["isowk"] = st.exit.dt.strftime("%G-W%V")
    st["cluster"] = [CL.of(tk, d) for tk, d in zip(st.ticker, st.exit)]
    grp = st.dropna(subset=["cluster"]).groupby(["isowk", "cluster"])
    shared = [dict(week=k[0], cluster=int(k[1]), names=sorted(g.ticker)) for k, g in grp if len(g) >= 2]
    res["n_stops"] = int(len(st))
    res["shared_stop_groups"] = shared
    res["n_stops_in_shared_groups"] = int(sum(len(s["names"]) for s in shared))
    # 10L book heat
    hw = []
    for dte, s in snaps.items():
        tv = float(s["total_value"])
        per = {}
        for tk, pos in s["positions"].items():
            cl = CL.of(tk, dte)
            mark = float(pos["current_price"])
            rk = max(0.0, float(pos["shares"]) * (mark - float(pos["atr_stop"])))
            e = per.setdefault(cl, [0, 0.0])
            e[0] += 1
            e[1] += rk / tv
        for cl, (n, h) in per.items():
            hw.append(dict(date=dte, cluster=cl, n=n, heat=h))
    hw = pd.DataFrame(hw)
    res["book_max_positions_one_cluster"] = int(hw.n.max())
    res["book_max_cluster_heat"] = float(hw.heat.max())
    res["book_weeks_ge3_one_cluster"] = int(hw[hw.n >= 3].date.nunique())
    res["book_n_snapshots"] = len(snaps)
    res["hottest5"] = hw.sort_values("heat", ascending=False).head(5).assign(date=lambda x: x.date.astype(str)).to_dict(orient="records")
    return res


# ---------------------------------------------------------------- active share
def index_weights(lo, d, mode="POINT"):
    top = json.load(open(ROOT / "diagnostics/research/2026-12_sizing_cluster/inputs/factsheet_top10_20261130.json"))
    lst = pd.read_csv(ROOT / "diagnostics/research/2026-12_sizing_cluster/inputs/ind_niftymidcap150momentum50_list.csv")
    syms = list(lst.Symbol)
    rest = [s for s in syms if s not in top]
    w0 = {s: v / 100 for s, v in top.items()}
    rem = 1 - sum(w0.values())
    for s in rest:
        w0[s] = rem / len(rest) if mode == "POINT" else (0.0 if mode == "UPPER" else min(top.values()) / 100)
    ref = pd.Timestamp("2026-11-30")
    w = {}
    for s, v in w0.items():
        df = lo.get(s)
        if df is None:
            w[s] = v
            continue
        c = df.Close
        p_ref = c[c.index <= ref].iloc[-1]
        p_d = c[c.index <= d].iloc[-1]
        w[s] = v * p_d / p_ref
    if mode == "POINT":
        tot = sum(w.values())
        w = {k: v / tot for k, v in w.items()}
    return w


def active_share(book_w, idx_w):
    return float(1 - sum(min(v, idx_w.get(k, 0.0)) for k, v in book_w.items()))


def active_shares():
    lo = pd.read_pickle(LIVE_OHLCV)
    missing = [s for s in pd.read_csv(ROOT / "diagnostics/research/2026-12_sizing_cluster/inputs/ind_niftymidcap150momentum50_list.csv").Symbol if s not in lo]
    snaps = live_snapshots()
    live_rows = []
    for dte, s in snaps.items():
        tv = float(s["total_value"])
        bw = {tk: float(p["shares"]) * float(p["current_price"]) / tv for tk, p in s["positions"].items()}
        live_rows.append(dict(date=dte, friday=dte.dayofweek == 4,
                              **{m: active_share(bw, index_weights(lo, dte, m)) for m in ("POINT", "UPPER", "LOWER")}))
    lv = pd.DataFrame(live_rows)
    # 0001 target book
    import run_0001_xsec_momentum as M
    from nq.data.membership import load_membership
    from nq.universe import build_universe
    first = min(d.index.min() for d in lo.values())
    last = max(d.index.max() for d in lo.values())
    p = M.add_signals(build_universe(lo, load_membership(), start=str(first.date()), end=str(last.date())))
    p["date"] = pd.to_datetime(p["date"])
    elig = p[p["eligible"] & (p["size_band"] == M.BAND) & p["nms"].notna()]
    m_rows = []
    for me in ["2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30", "2026-10-30", "2026-11-27"]:
        me = pd.Timestamp(me)
        dd = elig[elig.date <= me].date.max()
        g = elig[elig.date == dd].sort_values("nms", ascending=False).head(30)
        bw = {t: 1 / 30 for t in g.ticker}
        m_rows.append(dict(date=dd, n=len(g), **{m: active_share(bw, index_weights(lo, dd, m)) for m in ("POINT", "UPPER", "LOWER")}))
    mv = pd.DataFrame(m_rows)

    def summ(df):
        h = len(df) // 2
        x = np.arange(len(df))
        return dict(n=int(len(df)), **{f"median_{m}": float(df[m].median()) for m in ("POINT", "UPPER", "LOWER")},
                    slope_per_step=float(np.polyfit(x, df.POINT, 1)[0]) if len(df) > 1 else None,
                    first_half_median=float(df.POINT.iloc[:h].median()), second_half_median=float(df.POINT.iloc[h:].median()),
                    series=[(str(pd.Timestamp(d).date()), round(v, 4)) for d, v in zip(df.date, df.POINT)])
    return dict(index_names_missing_from_live_cache=missing, live_all_snapshots=summ(lv),
                live_fridays_only=summ(lv[lv.friday].reset_index(drop=True)), m0001=summ(mv))


def main():
    from nq.lab import runs as L
    u = L.cut_universe(L._engine()[3]())
    CL = Clusters()
    res = {}
    res["calibration"] = calibrate(u)
    print(json.dumps(res["calibration"], indent=1, default=str))
    res["paths"], raw = path_metrics()
    print(json.dumps(res["paths"], indent=1, default=str))
    res["trade_metrics"] = {c: trade_metrics(c) for c in ("cap_a", "cap_b", "cap_b_nocl", "unc_a", "unc_b")}
    print(json.dumps(res["trade_metrics"], indent=1, default=str))
    res["cluster_backtest"] = cluster_backtest(CL)
    print(json.dumps(res["cluster_backtest"], indent=1, default=str))
    res["live"] = live(CL, res["calibration"]["UNC"]["B"])
    print(json.dumps(res["live"], indent=1, default=str))
    res["active_share"] = active_shares()
    print(json.dumps(res["active_share"], indent=1, default=str))
    res["raw_paths"] = raw
    json.dump(res, open(OUT / "replica_results.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
