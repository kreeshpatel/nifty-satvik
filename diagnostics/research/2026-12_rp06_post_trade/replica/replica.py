"""RP-06 blind replica. Built from diagnostics/research/2026-12_rp06_post_trade_METHOD.md only
(plus the #242 / #244 METHOD docs for beta, cluster and ATR13w definitions). Does not import nq/.

Primary choices are marked [A#] and listed in RESULT.md. Variants are computed beside the primary.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/ns-rp06")
OHLCV = Path("C:/ns-techm/data/ohlcv.pkl")
OUT = ROOT / "diagnostics/research/2026-12_rp06_post_trade/replica"

SLIP = {"large": 0.0005, "mid": 0.0022, "small": 0.0040}
EXIT_OK = {"stop", "stop_part", "sma_break", "time", "pattern", "tranche", "pattern/tranche"}
STOP_EXITS = {"stop", "stop_part"}


def load():
    d = json.loads((ROOT / "results/issued_calls.json").read_text())
    calls = [r for r in d["rows"] if r.get("state") == "EXITED"]
    px = pd.read_pickle(OHLCV)
    tri = pd.read_csv(ROOT / "diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv",
                      parse_dates=["date"]).set_index("date")["tri"].sort_index()
    cl = pd.read_parquet(ROOT / "data/peer_clusters.parquet")
    paper = [json.loads(x) for x in (ROOT / "results/paper_trades_10l.jsonl").read_text().splitlines() if x.strip()]
    return d, calls, px, tri, cl, paper


def norm_index(df):
    df = df.copy()
    df.index = pd.to_datetime(df.index).normalize()
    return df.sort_index()


def weekly(df):
    # [A5] ISO week (Mon..Sun) bars; last available session of the week is the weekly close.
    wk = df.groupby(df.index.to_period("W-SUN"))
    w = pd.DataFrame({"High": wk["High"].max(), "Low": wk["Low"].min(), "Close": wk["Close"].last(),
                      "last_day": wk.apply(lambda g: g.index.max())})
    return w


def asof(series, when, strict=True):
    s = series[series.index < when] if strict else series[series.index <= when]
    return (s.index[-1], s.iloc[-1]) if len(s) else (None, np.nan)


def beta_at(stock_close, tri, e):
    # [A7] 126 stock sessions strictly before e; TRI as-of aligned to each stock session date.
    sc = stock_close[stock_close.index < e].iloc[-127:]
    t = tri.reindex(tri.index.union(sc.index)).ffill().reindex(sc.index)
    rs = sc.pct_change().iloc[1:]
    rt = t.pct_change().iloc[1:]
    m = rs.notna() & rt.notna()
    rs, rt = rs[m], rt[m]
    if len(rs) < 100:
        return np.nan, len(rs)
    b = np.cov(rs.values, rt.values, ddof=1)[0, 1] / np.var(rt.values, ddof=1)
    return float(b), len(rs)


def cluster_ret(ticker, e, d0, d1, cl, px):
    me = cl[cl.month_end < e].month_end.max()
    snap = cl[cl.month_end == me]
    row = snap[snap.symbol == ticker]
    if row.empty:
        return np.nan, 0, str(me.date())
    c = int(row.cluster.iloc[0])
    peers = [s for s in snap[snap.cluster == c].symbol if s != ticker]
    rets = []
    for p in peers:
        if p not in px:
            continue
        cc = norm_index(px[p])["Close"]
        if d0 in cc.index and d1 in cc.index and cc[d0] > 0:
            rets.append(cc[d1] / cc[d0] - 1)
    return (float(np.mean(rets)) if rets else np.nan), len(rets), str(me.date())


def atr13w(df, signal_day):
    # [A11] weekly true range, simple mean of the 13 completed ISO weeks up to and including the signal week.
    w = weekly(df)
    w = w[w.index <= pd.Period(signal_day, "W-SUN")]
    pc = w["Close"].shift(1)
    tr = pd.concat([w["High"] - w["Low"], (w["High"] - pc).abs(), (w["Low"] - pc).abs()], axis=1).max(axis=1)
    tr = tr.iloc[1:]
    return float(tr.iloc[-13:].mean()) if len(tr) >= 13 else np.nan


def main():
    d, calls, px, tri, cl, paper = load()
    rows = []
    for r in calls:
        t = r["ticker"]
        df = norm_index(px[t])
        e = pd.Timestamp(r["entry_date"])
        x = pd.Timestamp(r["exit_date"])
        fill, stop0, card_stop = r["fill_price"], r["stop0"], r["stop"]
        card_entry, exit_px, R = r["card_entry"], r["exit_price"], r["r_multiple"]
        reason = r["exit_reason"]
        issued = pd.Timestamp(r["issued_date"])

        # ---- process ----
        # P1 [A1] buy_zone where printed (non-null); variant: only for cards issued >= 2026-08-12.
        if r.get("buy_zone_low") is not None and r.get("buy_zone_high") is not None:
            zlo, zhi, zsrc = r["buy_zone_low"], r["buy_zone_high"], "buy_zone"
        else:
            zlo, zhi, zsrc = r["band_low"], r["band_high"], "band"
        p1 = int(zlo <= fill <= zhi)
        if issued >= pd.Timestamp("2026-08-12") and r.get("buy_zone_low") is not None:
            p1_dategate = int(r["buy_zone_low"] <= fill <= r["buy_zone_high"])
        else:
            p1_dategate = int(r["band_low"] <= fill <= r["band_high"])

        # P2 [A2] rule size in rupees with risk_per_share = fill - stop0.
        rule_inr = min(20000.0 / (fill - stop0) * fill, 200000.0)
        p2 = int(abs(r["size_inr"] / rule_inr - 1) <= 0.01)

        # P3 [A3] stop0 vs card stop within 0.5%; for stop exits also last weekly close before exit < stop0.
        p3_level = abs(stop0 / card_stop - 1) <= 0.005
        w = weekly(df)
        wb = w[w["last_day"] < x]
        last_wc_day, last_wc = (wb["last_day"].iloc[-1], wb["Close"].iloc[-1]) if len(wb) else (None, np.nan)
        if reason in STOP_EXITS:
            p3_trig = bool(last_wc < stop0)
            nxt = df.index[df.index > last_wc_day]
            p3_nextsess = bool(len(nxt) and nxt[0] == x)
        else:
            p3_trig, p3_nextsess = True, True
        p3 = int(p3_level and p3_trig)
        p3_strict = int(p3_level and p3_trig and p3_nextsess)

        # P4 exit reason in set and exit_price within 0.5% of exit_date open.
        x_open = df["Open"].get(x, np.nan)
        p4 = int(reason in EXIT_OK and abs(exit_px / x_open - 1) <= 0.005)

        # P5 [A4] tier from 20-day rupee ADV over the 20 sessions strictly before entry.
        pre = df[df.index < e].iloc[-20:]
        adv_cr = float((pre["Close"] * pre["Volume"]).mean() / 1e7)
        tier = "large" if adv_cr > 100 else ("mid" if adv_cr > 10 else "small")
        e_open = df["Open"].get(e, np.nan)
        slip_obs = abs(fill / e_open - 1)
        p5 = int(slip_obs <= SLIP[tier] + 1e-12)

        score = p1 + p2 + p3 + p4 + p5

        # ---- outcome ----
        risk_card = card_entry - stop0
        risk_fill = fill - stop0
        lev = fill / risk_fill
        R_slip = -(fill - card_entry) / risk_card
        R_gap = -max(0.0, stop0 - exit_px) / risk_fill if reason in STOP_EXITS else 0.0
        beta, nb = beta_at(df["Close"], tri, e)
        d0, t0 = asof(tri, e)            # [A8] TRI close strictly before entry date
        d1, t1 = asof(tri, x)            # TRI close strictly before exit date
        r_mkt = t1 / t0 - 1
        R_mkt = beta * r_mkt * lev
        # [A9] cluster window on the same two dates (stock-session dates == TRI dates here).
        r_clu, npeer, me = cluster_ret(t, e, d0, d1, cl, px)
        R_clu = (r_clu - r_mkt) * lev
        R_stock = R - R_mkt - R_clu - R_gap - R_slip
        atr = atr13w(df, issued)
        hybrid = R * risk_fill / max(risk_fill, atr)
        excess = R - r_mkt * lev

        rows.append(dict(
            ticker=t, issued=r["issued_date"], entry_date=r["entry_date"], exit_date=r["exit_date"],
            exit_reason=reason, fill=fill, card_entry=card_entry, stop=card_stop, stop0=stop0, exit_price=exit_px,
            zone_src=zsrc, zone_lo=zlo, zone_hi=zhi, p1=p1, p1_dategate=p1_dategate,
            size_inr=r["size_inr"], rule_inr=round(rule_inr, 2), p2=p2,
            p3_level=int(p3_level), last_wc_day=str(last_wc_day.date()) if last_wc_day is not None else None,
            last_wc=float(last_wc), p3_trig=int(p3_trig), p3_nextsess=int(p3_nextsess), p3=p3, p3_strict=p3_strict,
            exit_open=float(x_open), p4=p4,
            adv20_cr=round(adv_cr, 2), tier=tier, entry_open=float(e_open), slip_obs=slip_obs, p5=p5,
            score=score, score_p1_dategate=score - p1 + p1_dategate, score_p3_strict=score - p3 + p3_strict,
            R=R, r_net=r["r_net"], beta=beta, beta_n=nb, r_mkt=r_mkt, r_cluster=r_clu, n_peers=npeer, cluster_month=me,
            R_mkt=R_mkt, R_cluster=R_clu, R_stock=R_stock, R_gap=R_gap, R_slip=R_slip,
            atr13w=atr, hybrid_R=hybrid, excess_R=excess, book_10l_held=r["book_10l_held"],
        ))

    T = pd.DataFrame(rows)

    def two_by_two(score_col):
        gp = T[score_col] >= 4
        go = T["R"] > 0
        return {"good_proc_good_out": int((gp & go).sum()), "good_proc_bad_out": int((gp & ~go).sum()),
                "bad_proc_good_out": int((~gp & go).sum()), "bad_proc_bad_out": int((~gp & ~go).sum())}

    los = T[T["R"] <= 0]   # [A12] losing = not a good outcome (R <= 0)
    sR = los["R"].sum()
    shares = {k: float(los[c].sum() / sR) for k, c in
              [("market", "R_mkt"), ("cluster", "R_cluster"), ("stock", "R_stock"), ("gap", "R_gap"),
               ("slippage", "R_slip")]}

    res = {
        "spec": "diagnostics/research/2026-12_rp06_post_trade_METHOD.md",
        "issued_calls_as_of": d["as_of"],
        "ohlcv_sha256": hashlib.sha256(OHLCV.read_bytes()).hexdigest(),
        "n_calls": len(T),
        "two_by_two": two_by_two("score"),
        "two_by_two_variant_p1_dategate": two_by_two("score_p1_dategate"),
        "two_by_two_variant_p3_strict": two_by_two("score_p3_strict"),
        "avg_score": float(T["score"].mean()),
        "avg_score_variant_p1_dategate": float(T["score_p1_dategate"].mean()),
        "avg_score_variant_p3_strict": float(T["score_p3_strict"].mean()),
        "pass_rate": {p: float(T[p].mean()) for p in ["p1", "p2", "p3", "p4", "p5"]},
        "pass_rate_variants": {"p1_dategate": float(T["p1_dategate"].mean()),
                               "p3_strict": float(T["p3_strict"].mean()),
                               "p3_level_only": float(T["p3_level"].mean())},
        "loss_share_losing_calls": shares,
        "n_losing": int(len(los)), "sum_R_losing": float(sR),
        "mean_designed_R": float(T["R"].mean()),
        "mean_hybrid_R": float(T["hybrid_R"].mean()),
        "mean_excess_R": float(T["excess_R"].mean()),
        "per_call": json.loads(T.to_json(orient="records")),
    }
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=1))
    pd.set_option("display.width", 250, "display.max_columns", 60)
    print(T[["ticker", "p1", "p1_dategate", "p2", "p3", "p3_strict", "p4", "p5", "score", "R", "R_mkt", "R_cluster",
             "R_stock", "R_gap", "R_slip", "hybrid_R", "excess_R", "beta", "tier", "slip_obs"]].round(3).to_string())
    print(json.dumps({k: v for k, v in res.items() if k != "per_call"}, indent=1))


if __name__ == "__main__":
    main()
