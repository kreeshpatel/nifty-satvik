"""Blind replica of the 2026-12 stop-forensics comparison table.

Written from diagnostics/research/2026-12_stop_forensics_METHOD.md sections 1, 3, 4, 5 only.
Does not import nq/ and does not read the original script or its outputs.
Interpretations of ambiguous spec points are listed in RESULT.md beside this file.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(r"C:/nifty-satvik")
HERE = ROOT / "diagnostics/research/2026-12_stop_forensics/replica"
PX_BT = ROOT / ".cache/stop_forensics/replica_px_backtest.pkl"
PX_LIVE = Path(r"C:/ns-techm/data/ohlcv.pkl")
SEED = 7_331_2026  # replica's own seed, deliberately not the spec's
NBOOT = 2000

FEATURES = ["mkt20_beta", "clx20", "sig_day_ret", "sig_week_ret", "dist_44d", "zone_pos",
            "mon_gap", "stop_pct", "stop_atr", "ev_results20", "ev_ca20", "ev_surv20",
            "ev_limit20", "reg_dd252", "reg_trend_up"]


# ---------------------------------------------------------------- reference data
def load_refs():
    tri = pd.read_csv(ROOT / "diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv",
                      parse_dates=["date"]).set_index("date")["tri"].sort_index()
    cl = pd.read_parquet(ROOT / "data/peer_clusters.parquet", columns=["month_end", "symbol", "cluster"])
    res = pd.read_parquet(ROOT / "data/events_results.parquet", columns=["symbol", "first_tradable_session"])
    res_by = {s: np.sort(g["first_tradable_session"].values.astype("datetime64[D]"))
              for s, g in res.groupby("symbol")}
    asm = pd.read_parquet(ROOT / "data/asm_events.parquet", columns=["symbol", "eff_date", "stage"])
    asm = asm.sort_values(["symbol", "eff_date"])
    asm_by = {s: (g["eff_date"].values.astype("datetime64[D]"), g["stage"].values)
              for s, g in asm.groupby("symbol")}
    bh = pd.read_parquet(ROOT / "data/nse_bands/band_hitters.parquet", columns=["date", "symbol"])
    bh_by = {s: np.sort(g["date"].values.astype("datetime64[D]")) for s, g in bh.groupby("symbol")}

    def rd(p):
        return pd.read_csv(p, comment="#", skipinitialspace=True)
    r1 = rd(ROOT / "data/corporate_actions_demerger_register.csv")[["ticker", "ex_date"]]
    r2 = rd(ROOT / "data/corporate_actions_demergers.csv")
    r2.columns = [c.strip() for c in r2.columns]
    r2 = r2[["ticker", "date"]].rename(columns={"date": "ex_date"})
    r3 = rd(ROOT / "data/corporate_actions_post_harvest.csv")[["symbol", "ex_date"]].rename(columns={"symbol": "ticker"})
    ca = pd.concat([r1, r2, r3])
    ca["ticker"] = ca["ticker"].astype(str).str.strip()
    ca["ex_date"] = pd.to_datetime(ca["ex_date"].astype(str).str.strip())
    ca_by = {s: np.sort(g["ex_date"].values.astype("datetime64[D]")) for s, g in ca.groupby("ticker")}

    months = np.sort(cl["month_end"].unique())
    cl_by_month = {m: g for m, g in cl.groupby("month_end")}
    return dict(tri=tri, months=months, cl_by_month=cl_by_month, res=res_by, asm=asm_by, bh=bh_by, ca=ca_by)


def any_in(arr, a, b):
    if arr is None or len(arr) == 0:
        return 0
    i = np.searchsorted(arr, a, side="left")
    return int(i < len(arr) and arr[i] <= b)


def asof(series: pd.Series, d):
    """Value at the last index <= d."""
    i = series.index.searchsorted(d, side="right") - 1
    return np.nan if i < 0 else float(series.iloc[i])


# ---------------------------------------------------------------- per-trade features
class Px:
    def __init__(self, d):
        self.d = d
        self.c = {}

    def get(self, t):
        if t not in self.c:
            df = self.d.get(t)
            if df is None or len(df) == 0:
                self.c[t] = None
            else:
                df = df.sort_index()
                df.index = pd.DatetimeIndex(df.index).normalize()
                self.c[t] = df
        return self.c[t]


def peers_of(refs, tkr, e_date):
    months = refs["months"]
    i = np.searchsorted(months, np.datetime64(e_date), side="left") - 1  # strictly before e
    if i < 0:
        return None
    g = refs["cl_by_month"][months[i]]
    row = g[g["symbol"] == tkr]
    if row.empty:
        return None
    k = row["cluster"].iloc[0]
    return [s for s in g.loc[g["cluster"] == k, "symbol"] if s != tkr]


def peer_ret(px: Px, peers, d0, d1):
    rs = []
    for p in peers or []:
        df = px.get(p)
        if df is None:
            continue
        c = df["Close"]
        if d0 in c.index and d1 in c.index:
            a, b = c.loc[d0], c.loc[d1]
            if a > 0 and np.isfinite(a) and np.isfinite(b):
                rs.append(b / a - 1)
    return float(np.mean(rs)) if rs else np.nan


def trade_features(row, px: Px, refs):
    out = {}
    tkr = row["tkr"]
    df = px.get(tkr)
    entry, stop0 = row["entry"], row["stop0"]
    risk = entry - stop0
    out["stop_pct"] = risk / entry
    if df is None:
        return out
    idx = df.index
    C, O, H, L = df["Close"].values, df["Open"].values, df["High"].values, df["Low"].values
    e_date = pd.Timestamp(row["entry_date"])
    e = int(idx.searchsorted(e_date, side="left"))
    if e >= len(idx):
        return out
    tri = refs["tri"]

    # beta: 126 sessions before e (sessions e-126..e-1), returns vs previous close
    beta = np.nan
    if e >= 2:
        lo = max(1, e - 126)
        dates = idx[lo - 1:e]
        sc = C[lo - 1:e]
        tc = np.array([asof(tri, d) for d in dates])
        sr = sc[1:] / sc[:-1] - 1
        tr = tc[1:] / tc[:-1] - 1
        ok = np.isfinite(sr) & np.isfinite(tr)
        if ok.sum() >= 100:
            x, y = tr[ok], sr[ok]
            beta = float(np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1))
    out["beta"] = beta
    peers = peers_of(refs, tkr, e_date)
    out["n_peers"] = len(peers) if peers else 0

    # fixed 20-session window: close before e -> close at e+19
    if e >= 1 and e + 19 < len(idx):
        d0, d1 = idx[e - 1], idx[e + 19]
        trir = asof(tri, d1) / asof(tri, d0) - 1
        out["mkt20_beta"] = beta * trir
        out["clx20"] = peer_ret(px, peers, d0, d1) - trir
    # events window [e, min(e+19, last bar)]
    ea = np.datetime64(idx[e].date())
    eb = np.datetime64(idx[min(e + 19, len(idx) - 1)].date())
    out["ev_results20"] = any_in(refs["res"].get(tkr), ea, eb)
    out["ev_ca20"] = any_in(refs["ca"].get(tkr), ea, eb)
    out["ev_limit20"] = any_in(refs["bh"].get(tkr), ea, eb)
    out["ev_surv20"] = surv_change(refs["asm"].get(tkr), ea, eb)

    # signal week = ISO week before win0's ISO week
    w0 = pd.Timestamp(row["win0"])
    wk_start = (w0 - pd.Timedelta(days=w0.weekday())).normalize() - pd.Timedelta(days=7)
    wk_end = wk_start + pd.Timedelta(days=6)
    m = (idx >= wk_start) & (idx <= wk_end)
    pos = np.flatnonzero(m)
    if len(pos):
        s_first, s_end = pos[0], pos[-1]
        if s_end >= 1:
            out["sig_day_ret"] = C[s_end] / C[s_end - 1] - 1
        if s_first >= 1:
            out["sig_week_ret"] = C[s_end] / C[s_first - 1] - 1
        if s_end >= 43:
            out["dist_44d"] = C[s_end] / C[s_end - 43:s_end + 1].mean() - 1
        if s_end + 1 < len(idx):
            out["mon_gap"] = O[s_end + 1] / C[s_end] - 1
        lo_, hi_ = L[pos].min(), H[pos].max()
        out["zone_lo"], out["zone_hi"] = lo_, hi_
        out["zone_pos"] = (entry - lo_) / (hi_ - lo_) if hi_ > lo_ else np.nan
        out["fill_loc"] = "inside" if lo_ < entry < hi_ else ("below" if entry <= lo_ else "above")

    # ATR63: simple mean TR over sessions e-63..e-1
    if e >= 64:
        tr_ = [max(H[t] - L[t], abs(H[t] - C[t - 1]), abs(L[t] - C[t - 1])) for t in range(e - 63, e)]
        atr = float(np.mean(tr_))
        out["atr63"] = atr
        out["stop_atr"] = risk / atr if atr > 0 else np.nan

    # regime from TRI at the session before e
    tri_b = tri[tri.index < e_date]
    if len(tri_b) >= 200:
        cl_ = tri_b.iloc[-1]
        out["reg_dd252"] = cl_ / tri_b.iloc[-252:].max() - 1
        s50, s200 = tri_b.iloc[-50:].mean(), tri_b.iloc[-200:].mean()
        up = cl_ > s50 > s200
        out["reg_trend_up"] = int(up)
        out["reg_trend"] = "up" if up else ("down" if cl_ < s50 < s200 else "mixed")

    # holding window and gap (closed trades)
    if pd.notna(row.get("exit_date")) and pd.notna(row.get("exit_px")):
        x_date = pd.Timestamp(row["exit_date"])
        x = int(idx.searchsorted(x_date, side="left"))  # first bar >= exit date
        r_trade = row["exit_px"] / entry - 1
        out["r_trade"] = r_trade
        if e >= 1 and x - 1 >= e - 1 and x - 1 < len(idx):
            d0, d1 = idx[e - 1], idx[x - 1]
            trir = asof(tri, d1) / asof(tri, d0) - 1
            mpart = beta * trir
            cpart = peer_ret(px, peers, d0, d1) - trir
            out["m_hold"], out["c_hold"] = mpart, cpart
            out["idio_hold"] = r_trade - mpart - cpart
            if r_trade < 0 and np.isfinite(mpart) and np.isfinite(cpart):
                out["share_mc"] = float(np.clip((mpart + cpart) / r_trade, 0, 1))
        if row["group"] == "S":
            out["gap_r"] = max(0.0, row["stop_exit"] - row["exit_px"]) / risk if risk > 0 else np.nan
    return out


def surv_change(rec, a, b):
    if rec is None:
        return 0
    dates, stages = rec
    i = np.searchsorted(dates, a, side="left")  # rows strictly before e
    st0 = stages[i - 1] if i > 0 else 0.0
    j = np.searchsorted(dates, b, side="right")
    return int(any(stages[k] != st0 for k in range(i, j)))


# ---------------------------------------------------------------- stats
def iso_week(s):
    d = pd.to_datetime(s)
    ic = d.dt.isocalendar()
    return ic["year"].astype(int) * 100 + ic["week"].astype(int)


def prep_boot(df, f):
    """Per-week sums and counts for S and W, for a fast cluster bootstrap."""
    d = df[df["group"].isin(["S", "W"]) & df[f].notna()]
    g = d.groupby(["wk", "group"])[f].agg(["sum", "count"]).unstack("group", fill_value=0)
    g = g.reindex(columns=pd.MultiIndex.from_product([["sum", "count"], ["S", "W"]]), fill_value=0)
    return g.values  # cols: sumS sumW cntS cntW


def boot_delta(arr, idx):
    s = arr[idx].sum(axis=1)  # (B, 4)
    with np.errstate(invalid="ignore", divide="ignore"):
        return s[:, 0] / s[:, 2] - s[:, 1] / s[:, 3]


def delta(df, f):
    d = df[df[f].notna()]
    return d.loc[d.group == "S", f].mean() - d.loc[d.group == "W", f].mean()


def ci(v):
    v = v[np.isfinite(v)]
    return [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))]


def pval(v):
    v = v[np.isfinite(v)]
    n = len(v)
    p = 2 * min(((v <= 0).sum() + 1) / (n + 1), ((v >= 0).sum() + 1) / (n + 1))
    return float(min(1.0, p))


def holm(ps):
    ps = np.asarray(ps, float)
    o = np.argsort(ps)
    m = len(ps)
    adj = np.empty(m)
    run = 0.0
    for r, i in enumerate(o):
        run = max(run, (m - r) * ps[i])
        adj[i] = min(1.0, run)
    return adj.tolist()


def tally_cause(r):
    flags = []
    if pd.notna(r.get("share_mc")) and r["share_mc"] > 0.60:
        flags.append("market")
    if pd.notna(r.get("stop_atr")) and r["stop_atr"] < 1.0:
        flags.append("stop_inside_noise")
    if pd.notna(r.get("gap_r")) and r["gap_r"] > 0.30:
        flags.append("gap")
    return (flags[0] if flags else "stock_specific"), flags


# ---------------------------------------------------------------- main
def build(book_csv, pxd, refs):
    df = pd.read_csv(HERE / book_csv)
    px = Px(pxd)
    feats = [trade_features(r, px, refs) for r in df.to_dict("records")]
    F = pd.DataFrame(feats, index=df.index)
    df = pd.concat([df, F], axis=1)
    df["degenerate"] = (df["entry"] - df["stop0"]) / df["entry"] < 0.005
    df["wk"] = iso_week(df["entry_date"])
    return df


def main():
    refs = load_refs()
    pxb = pd.read_pickle(PX_BT)
    pxl = pd.read_pickle(PX_LIVE)
    B = build("fills_B_unc.csv", pxb, refs)
    print("B built", len(B))
    C = build("fills_C.csv.gz", pxb, refs)
    print("C built", len(C))
    A = build("fills_A.csv", pxl, refs)
    for name, d in (("B", B), ("C", C), ("A", A)):
        d.to_csv(HERE / f"replica_trades_{name}.csv", index=False)

    Bn, Cn = B[~B.degenerate], C[~C.degenerate]
    out = {"counts": {
        "B_degenerate": int(B.degenerate.sum()), "C_degenerate": int(C.degenerate.sum()),
        "A_degenerate": int(A.degenerate.sum()),
        "B_groups": Bn.group.value_counts().to_dict(), "C_groups": Cn.group.value_counts().to_dict(),
        "B_degenerate_rows": B.loc[B.degenerate, ["tkr", "entry_date", "R"]].to_dict("records"),
        "missing": {f: {"B": int(Bn.loc[Bn.group.isin(["S", "W"]), f].isna().sum()),
                        "C": int(Cn.loc[Cn.group.isin(["S", "W"]), f].isna().sum())} for f in FEATURES},
    }}
    rng = np.random.default_rng(SEED)
    wB, wC = Bn.wk.unique(), Cn.wk.unique()
    rows, ps = [], []
    for f in FEATURES:
        aB = prep_boot(Bn, f)
        aC = prep_boot(Cn, f)
        iB = rng.integers(0, len(aB), size=(NBOOT, len(aB)))
        iC = rng.integers(0, len(aC), size=(NBOOT, len(aC)))
        bB, bC = boot_delta(aB, iB), boot_delta(aC, iC)
        bD = bB - bC
        dB, dC = delta(Bn, f), delta(Cn, f)
        sB = Bn.loc[Bn.group == "S", f].mean()
        sC = Cn.loc[Cn.group == "S", f].mean()
        r = dict(feature=f,
                 mean_S_B=sB, mean_W_B=Bn.loc[Bn.group == "W", f].mean(),
                 mean_S_C=sC, mean_W_C=Cn.loc[Cn.group == "W", f].mean(),
                 d_SW_B=dB, ci_d_SW_B=ci(bB), d_SW_C=dC, ci_d_SW_C=ci(bC),
                 DiD=dB - dC, ci_DiD=ci(bD), S_B_minus_S_C=sB - sC,
                 p_dSW_B=pval(bB), p_DiD=pval(bD))
        r["ci_dSW_B_excl0"] = bool(r["ci_d_SW_B"][0] > 0 or r["ci_d_SW_B"][1] < 0)
        r["ci_DiD_excl0"] = bool(r["ci_DiD"][0] > 0 or r["ci_DiD"][1] < 0)
        rows.append(r)
        ps += [r["p_dSW_B"], r["p_DiD"]]
    adj = holm(ps)
    for k, r in enumerate(rows):
        r["holm_dSW_B"], r["holm_DiD"] = adj[2 * k], adj[2 * k + 1]
        r["candidate"] = bool(r["ci_dSW_B_excl0"] and r["ci_DiD_excl0"]
                              and np.sign(r["d_SW_B"]) == np.sign(r["DiD"])
                              and r["holm_dSW_B"] < 0.05 and r["holm_DiD"] < 0.05)
    out["comparison_table"] = rows
    out["n_weeks"] = {"B": int(len(wB)), "C": int(len(wC))}

    # tally
    def tally(d):
        s = d[(d.group == "S") & ~d.degenerate]
        per = []
        for r in s.to_dict("records"):
            cause, flags = tally_cause(r)
            per.append(dict(tkr=r["tkr"], seed=r.get("seed"), entry_date=r["entry_date"], exit_date=r["exit_date"],
                            R=r["R"], r_trade=r.get("r_trade"), share_mc=r.get("share_mc"),
                            m_hold=r.get("m_hold"), c_hold=r.get("c_hold"), beta=r.get("beta"),
                            n_peers=r.get("n_peers"), stop_atr=r.get("stop_atr"), gap_r=r.get("gap_r"),
                            cause=cause, flags=flags))
        cnt = pd.Series([p["cause"] for p in per]).value_counts().to_dict()
        return per, cnt
    perA, cA = tally(A)
    _, cB = tally(B)
    _, cC = tally(C)
    out["tally"] = {"A": cA, "B_unc": cB, "C": cC}
    out["tally_A_per_trade"] = perA

    # terciles
    closedB = Bn[Bn.group.isin(["S", "W", "O"])]
    terc = {}
    for f in ["sig_day_ret", "sig_week_ret"]:
        q1, q2 = np.quantile(closedB[f].dropna(), [1 / 3, 2 / 3])
        tf = {"edges": [float(q1), float(q2)]}
        for name, d in (("B_unc", Bn), ("C", Cn), ("A", A[~A.degenerate])):
            cd = d[d.group.isin(["S", "W", "O"]) & d[f].notna()].copy()
            cd["T"] = np.where(cd[f] <= q1, "T1", np.where(cd[f] <= q2, "T2", "T3"))
            tab = {}
            for t in ["T1", "T2", "T3"]:
                g = cd[cd["T"] == t]
                tab[t] = dict(n=int(len(g)), mean_R=float(g.R.mean()) if len(g) else None,
                              stop_rate=float((g.group == "S").mean()) if len(g) else None,
                              sum_R=float(g.R.sum()))
            if name == "B_unc":
                wk = cd.wk.unique()
                gR = cd.groupby(["wk", "T"]).R.agg(["sum", "count"]).unstack("T", fill_value=0)
                gS = cd.assign(s=(cd.group == "S").astype(float)).groupby(["wk", "T"]).s.sum().unstack("T", fill_value=0)
                sR = gR["sum"].reindex(columns=["T1", "T3"], fill_value=0).values
                n_ = gR["count"].reindex(columns=["T1", "T3"], fill_value=0).values
                sS = gS.reindex(index=gR.index, columns=["T1", "T3"], fill_value=0).values
                ii = rng.integers(0, len(wk), size=(NBOOT, len(wk)))
                with np.errstate(invalid="ignore", divide="ignore"):
                    mR = sR[ii].sum(1) / n_[ii].sum(1)
                    mS = sS[ii].sum(1) / n_[ii].sum(1)
                dR, dS = mR[:, 1] - mR[:, 0], mS[:, 1] - mS[:, 0]
                tab["T3_minus_T1"] = dict(mean_R=tab["T3"]["mean_R"] - tab["T1"]["mean_R"], ci_mean_R=ci(dR), p_R=pval(dR),
                                          stop_rate=tab["T3"]["stop_rate"] - tab["T1"]["stop_rate"], ci_stop_rate=ci(dS), p_S=pval(dS))
            tf[name] = tab
        terc[f] = tf
    a4 = holm([terc[f]["B_unc"]["T3_minus_T1"][k] for f in terc for k in ("p_R", "p_S")])
    out["tercile_holm4"] = a4
    out["terciles"] = terc

    def clean(o):
        if isinstance(o, dict):
            return {str(k): clean(v) for k, v in o.items()}
        if isinstance(o, list):
            return [clean(v) for v in o]
        if isinstance(o, (np.floating, float)):
            return None if not np.isfinite(o) else float(o)
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, np.bool_):
            return bool(o)
        return o
    (HERE / "replica_results.json").write_text(json.dumps(clean(out), indent=1, default=str))
    print("done")


if __name__ == "__main__":
    main()
