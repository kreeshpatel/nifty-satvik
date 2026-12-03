"""Blind replica of the RP-06 addendum (open calls marked at the last close; all-calls summary).

Written from the METHOD documents only:
  diagnostics/research/2026-12_rp06_addendum_METHOD.md
  diagnostics/research/2026-12_rp06_post_trade_METHOD.md
  diagnostics/research/2026-12_sizing_cluster_METHOD.md (#244: hybrid R, ATR13w)
  diagnostics/research/2026-12_stop_forensics_METHOD.md (#242: beta, cluster peers)
Does not import nq/ and has not read the engine script. Plain and slow on purpose.

Run:  python replica_addendum.py
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/ns-rp06b")
CALLS = ROOT / "results/issued_calls.json"
OHLCV = Path("C:/ns-techm/data/ohlcv.pkl")
TRI = ROOT / "diagnostics/research/benchmarks/tri/nifty_midcap_150_tri.csv"
CLUST = ROOT / "data/peer_clusters.parquet"
OUT = ROOT / "diagnostics/research/2026-12_rp06_post_trade/replica_addendum"

BOOK = 1_000_000.0
SLIP = {"large": 0.0005, "mid": 0.0022, "small": 0.0040}   # post_trade METHOD point 5
EXIT_OK = {"stop", "stop_part", "sma_break", "time", "pattern", "tranche", "pattern/tranche"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- data
calls = json.load(open(CALLS))
px = pd.read_pickle(OHLCV)
for k in px:
    px[k] = px[k].copy()
    px[k].index = pd.to_datetime(px[k].index).normalize()
tri = pd.read_csv(TRI, parse_dates=["date"]).set_index("date")["tri"].sort_index()
TRI_LAST = tri.index.max()
clus = pd.read_parquet(CLUST)
clus["month_end"] = pd.to_datetime(clus["month_end"])
LAST = pd.Timestamp("2026-11-27")


def tri_asof(d: pd.Timestamp) -> float:
    """TRI value on or before d (as-of)."""
    s = tri.loc[:d]
    return float(s.iloc[-1])


def session_before(df: pd.DataFrame, d: pd.Timestamp) -> pd.Timestamp:
    s = df.index[df.index < d]
    return s[-1]


def beta_at(t: str, entry: pd.Timestamp) -> float:
    df = px[t]
    c = df["Close"]
    hist = c[c.index < entry].iloc[-127:]          # 127 closes -> 126 returns before entry
    r_s = hist.pct_change().dropna()
    tri_al = pd.Series([tri_asof(d) for d in hist.index], index=hist.index)
    r_m = tri_al.pct_change().dropna()
    j = pd.concat([r_s, r_m], axis=1).dropna()
    if len(j) < 100:
        return float("nan")
    x = j.iloc[:, 1].values
    y = j.iloc[:, 0].values
    xm = x - x.mean()
    if (xm ** 2).sum() == 0:
        return float("nan")
    return float((xm * (y - y.mean())).sum() / (xm ** 2).sum())


def peers_of(t: str, entry: pd.Timestamp) -> list[str]:
    me = clus["month_end"][clus["month_end"] < entry].max()
    snap = clus[clus["month_end"] == me]
    row = snap[snap["symbol"] == t]
    if row.empty:
        return []
    cl = int(row["cluster"].iloc[0])
    return [s for s in snap.loc[snap["cluster"] == cl, "symbol"] if s != t]


def close_on_or_before(t: str, d: pd.Timestamp) -> float:
    s = px[t]["Close"].loc[:d]
    return float(s.iloc[-1]) if len(s) else float("nan")


def cluster_ret(t: str, d0: pd.Timestamp, d1: pd.Timestamp, entry: pd.Timestamp) -> tuple[float, int]:
    rets = []
    for p in peers_of(t, entry):
        if p not in px:
            continue
        df = px[p]
        if df.index.min() > d0 or df.index.max() < d1:
            continue
        a = close_on_or_before(p, d0)
        b = close_on_or_before(p, d1)
        if a > 0 and b > 0:
            rets.append(b / a - 1)
    return (float(np.mean(rets)) if rets else float("nan")), len(rets)


def weekly_bars(df: pd.DataFrame) -> pd.DataFrame:
    iso = df.index.isocalendar()
    key = iso["year"].astype(int) * 100 + iso["week"].astype(int)
    g = df.groupby(key.values)
    w = pd.DataFrame({"High": g["High"].max(), "Low": g["Low"].min(), "Close": g["Close"].last(),
                      "last_day": g.apply(lambda x: x.index.max())})
    return w.sort_index()


def atr13w(t: str, signal_day: pd.Timestamp) -> float:
    """Weekly true-range ATR(13), simple mean, over completed ISO weeks up to and incl. the signal week."""
    w = weekly_bars(px[t])
    iy, iw, _ = signal_day.isocalendar()
    w = w[w.index <= iy * 100 + iw]
    pc = w["Close"].shift(1)
    tr = pd.concat([w["High"] - w["Low"], (w["High"] - pc).abs(), (w["Low"] - pc).abs()], axis=1).max(axis=1)
    tr = tr.dropna().iloc[-13:]
    return float(tr.mean())


def tier(t: str, entry: pd.Timestamp) -> tuple[str, float]:
    df = px[t]
    h = df[df.index < entry].iloc[-20:]
    adv = float((h["Close"] * h["Volume"]).mean())
    if adv > 1e9:
        return "large", adv
    if adv > 1e8:
        return "mid", adv
    return "small", adv


def last_weekly_close_before(t: str, d: pd.Timestamp) -> tuple[float, str]:
    w = weekly_bars(px[t])
    iy, iw, _ = d.isocalendar()
    w = w[w.index < iy * 100 + iw]      # completed weeks strictly before the exit's week
    return float(w["Close"].iloc[-1]), str(w["last_day"].iloc[-1].date())


# ---------------------------------------------------------------- per call
rows = []
for r in calls["rows"]:
    if r["state"] not in ("FILLED", "EXITED"):
        continue
    t = r["ticker"]
    is_open = r["state"] == "FILLED"
    entry = pd.Timestamp(r["entry_date"])
    fill = float(r["fill_price"])
    stop0 = float(r["stop0"])
    card_stop = float(r["stop"])
    card_entry = float(r["card_entry"])
    risk_f = fill - stop0
    df = px[t]
    o_entry = float(df.loc[entry, "Open"])

    # --- process points
    if r.get("buy_zone_low") is not None and r.get("buy_zone_high") is not None:
        zlo, zhi, zsrc = float(r["buy_zone_low"]), float(r["buy_zone_high"]), "buy_zone"
    else:
        zlo, zhi, zsrc = float(r["band_low"]), float(r["band_high"]), "band"
    p_zone = int(zlo <= fill <= zhi)
    rule_sh = min(0.02 * BOOK / risk_f, 0.20 * BOOK / fill)
    p_size = int(abs(float(r["shares"]) / rule_sh - 1) <= 0.01)
    stop_eq = abs(stop0 / card_stop - 1) <= 0.005
    tr_, adv = tier(t, entry)
    slip = abs(fill / o_entry - 1)
    p_slip = int(slip <= SLIP[tr_] + 1e-12)

    rec = dict(ticker=t, id=r["id"], state=r["state"], issued=r["issued_date"], entry=r["entry_date"],
               fill=fill, stop0=stop0, card_stop=card_stop, card_entry=card_entry,
               zone_src=zsrc, zone_lo=zlo, zone_hi=zhi, p_zone=p_zone,
               shares=float(r["shares"]), rule_shares=rule_sh, p_size=p_size,
               tier=tr_, adv20_inr=adv, open_entry=o_entry, slip=slip, p_slip=p_slip,
               ca_pending=bool(r.get("corporate_action_pending")),
               book_10l_held=bool(r.get("book_10l_held")))

    if is_open:
        last_close = float(df.loc[LAST, "Close"])
        R = (last_close - fill) / risk_f
        p_stop = int(stop_eq)
        score = p_zone + p_size + p_stop + p_slip
        d1_stock = LAST
        rec.update(last_close=last_close, R=R, r_now=r.get("r_now"),
                   r_partials_unrecorded=r.get("r_partials_unrecorded"),
                   p_stop=p_stop, p_exit=None, score=score, score_of=4, good_process=int(score >= 3))
        # TECHM-style vendor adjustment sensitivity: R on the cache's own basis
        adj = o_entry / fill
        rec["R_cache_basis_sensitivity"] = (last_close - fill * adj) / ((fill - stop0) * adj)
    else:
        exit_d = pd.Timestamp(r["exit_date"])
        exit_px = float(r["exit_price"])
        R = float(r["r_multiple"])
        reason = r["exit_reason"]
        if reason in ("stop", "stop_part"):
            wc, wd = last_weekly_close_before(t, exit_d)
            trig = wc < stop0
            p_stop = int(stop_eq and trig)
            rec.update(last_weekly_close=wc, last_weekly_close_date=wd, weekly_trigger=bool(trig))
        else:
            p_stop = int(stop_eq)
        o_exit = float(df.loc[exit_d, "Open"]) if exit_d in df.index else float("nan")
        p_exit = int(reason in EXIT_OK and abs(exit_px / o_exit - 1) <= 0.005)
        score = p_zone + p_size + p_stop + p_slip + p_exit
        d1_stock = session_before(df, exit_d)
        rec.update(exit_date=r["exit_date"], exit_price=exit_px, exit_reason=reason, open_exit=o_exit,
                   R=R, r_net=r.get("r_net"), p_stop=p_stop, p_exit=p_exit, score=score, score_of=5,
                   good_process=int(score >= 4))

    # --- market / cluster / hybrid / excess
    d0 = session_before(df, entry)                         # close before entry
    d1 = d1_stock                                           # close before exit (closed) / last close (open)
    t0 = tri_asof(d0)
    t1 = tri_asof(min(d1, TRI_LAST))                        # TRI capped at its last date
    r_mkt = t1 / t0 - 1
    beta = beta_at(t, entry)
    rc, npeer = cluster_ret(t, d0, d1, entry)
    lev = fill / risk_f
    R_mkt = beta * r_mkt * lev
    R_clu = (rc - r_mkt) * lev if not math.isnan(rc) else 0.0
    R_slip = -(fill - card_entry) / (card_entry - stop0)
    if (not is_open) and rec["exit_reason"] in ("stop", "stop_part"):
        R_gap = -max(0.0, stop0 - rec["exit_price"]) / risk_f
    else:
        R_gap = 0.0
    R_stock = R - R_mkt - R_clu - R_gap - R_slip
    atr = atr13w(t, pd.Timestamp(r["issued_date"]))
    hybrid = R * risk_f / max(risk_f, atr)
    hybrid_card = R * (card_entry - stop0) / max(card_entry - stop0, atr)
    excess = R - r_mkt * lev
    excess_nan = excess if d0 < TRI_LAST else float("nan")  # NaN if window starts at/after TRI end
    rec.update(d0=str(d0.date()), d1=str(d1.date()), tri_d1=str(min(d1, TRI_LAST).date()),
               r_mkt=r_mkt, beta=beta, r_cluster=rc, n_peers=npeer, R_mkt=R_mkt, R_clu=R_clu,
               R_slip=R_slip, R_gap=R_gap, R_stock=R_stock, atr13w=atr, hybrid_R=hybrid,
               hybrid_R_card_entry=hybrid_card, excess_R=excess, excess_R_nan_past_tri=excess_nan,
               good_outcome=int(R > 0), manappuram_flag=(t == "MANAPPURAM"))
    rows.append(rec)

T = pd.DataFrame(rows)


def summ(d: pd.DataFrame) -> dict:
    out = {"n": int(len(d))}
    for c in ("R", "hybrid_R", "excess_R", "hybrid_R_card_entry", "excess_R_nan_past_tri"):
        s = d[c].dropna()
        out[f"mean_{c}"] = float(s.mean()) if len(s) else None
        out[f"share_{c}_gt0"] = float((s > 0).mean()) if len(s) else None
        out[f"n_{c}"] = int(len(s))
    out["mean_score"] = float(d["score"].mean())
    return out


def two_by_two(d: pd.DataFrame) -> dict:
    g = d["good_process"] == 1
    w = d["good_outcome"] == 1
    return {"goodproc_goodout": int((g & w).sum()), "goodproc_badout": int((g & ~w).sum()),
            "badproc_goodout": int((~g & w).sum()), "badproc_badout": int((~g & ~w).sum())}


def stock_share(d: pd.DataFrame) -> dict:
    los = d[d["R"] < 0]
    sR = los["R"].sum()
    return {"n_losers": int(len(los)), "sum_R": float(sR),
            **{f"share_{k}": float(los[c].sum() / sR) for k, c in
               [("market", "R_mkt"), ("cluster", "R_clu"), ("stock", "R_stock"), ("gap", "R_gap"),
                ("slippage", "R_slip")]}}


closed = T[T.state == "EXITED"]
opn = T[T.state == "FILLED"]
res = {
    "inputs": {"issued_calls_as_of": calls["as_of"], "issued_calls_sha256": sha256(CALLS),
               "ohlcv": str(OHLCV), "ohlcv_sha256": sha256(OHLCV), "ohlcv_last": str(LAST.date()),
               "tri_last": str(TRI_LAST.date()), "tri_sha256": sha256(TRI), "clusters_sha256": sha256(CLUST)},
    "n_open": int(len(opn)),
    "n_closed": int(len(closed)),
    "closed": summ(closed),
    "open": summ(opn),
    "all": summ(T),
    "all_ex_TECHM_ca_pending": summ(T[~T.ca_pending]),
    "open_ex_TECHM_ca_pending": summ(opn[~opn.ca_pending]),
    "two_by_two_closed": two_by_two(closed),
    "two_by_two_open": two_by_two(opn),
    "two_by_two_all": two_by_two(T),
    "two_by_two_all_ex_TECHM": two_by_two(T[~T.ca_pending]),
    "stock_share_closed_losers": stock_share(closed),
    "stock_share_closed_losers_ex_USHAMART": stock_share(closed[closed.ticker != "USHAMART"]),
    "open_calls": opn[["ticker", "entry", "fill", "stop0", "last_close", "R", "r_now", "hybrid_R", "excess_R",
                       "excess_R_nan_past_tri", "p_zone", "p_size", "p_stop", "p_slip", "score", "tier", "slip",
                       "atr13w", "r_mkt", "beta", "R_mkt", "R_clu", "R_slip", "R_stock", "ca_pending",
                       "R_cache_basis_sensitivity"]].to_dict("records"),
    "closed_calls": closed[["ticker", "entry", "exit_date", "exit_reason", "R", "hybrid_R", "excess_R", "p_zone",
                            "p_size", "p_stop", "p_exit", "p_slip", "score", "tier", "slip", "beta", "r_mkt",
                            "r_cluster", "n_peers", "R_mkt", "R_clu", "R_gap", "R_slip", "R_stock",
                            "manappuram_flag"]].to_dict("records"),
}
OUT.mkdir(parents=True, exist_ok=True)
T.to_csv(OUT / "replica_table.csv", index=False)
with open(OUT / "replica_results.json", "w") as f:
    json.dump(res, f, indent=1, default=lambda x: None if (isinstance(x, float) and math.isnan(x)) else str(x))
print(json.dumps({k: res[k] for k in res if k not in ("open_calls", "closed_calls")}, indent=1, default=str))
pd.set_option("display.width", 250)
print(opn[["ticker", "fill", "last_close", "R", "r_now", "hybrid_R", "excess_R", "p_zone", "p_size", "p_stop",
           "p_slip", "score", "tier", "slip"]].round(3).to_string())
print(closed[["ticker", "exit_reason", "R", "hybrid_R", "excess_R", "p_zone", "p_size", "p_stop", "p_exit", "p_slip",
              "score", "beta", "R_mkt", "R_clu", "R_gap", "R_slip", "R_stock"]].round(3).to_string())
