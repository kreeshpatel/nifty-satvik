"""MEASUREMENT (record): RP-06 post-trade grade of every closed issued call — process score 0-5, outcome split in R.

Method, committed before any compute: diagnostics/research/2026-12_rp06_post_trade_METHOD.md. No rule is proposed.

    python pipelines/diagnostics/diag_rp06_post_trade_2026_12.py --live-ohlcv <live cron ohlcv.pkl>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]
import diag_stop_forensics_2026_12 as F  # noqa: E402  (#242: beta_at, cluster_peers, peer_ret, tri_ret)
import diag_sizing_cluster_2026_12 as Z  # noqa: E402  (#244: weekly_atr13)

OUT = ROOT / "diagnostics" / "research" / "2026-12_rp06_post_trade"
TIER = {"large": 0.0005, "mid": 0.0022, "small": 0.0040}       # config.SLIPPAGE per leg
BOOK, RISK, CAP = 1_000_000.0, 0.02, 0.20
STOP_EXITS = ("stop", "stop_part")
RULE_EXITS = {"stop", "stop_part", "sma_break", "time", "pattern", "tranche", "blowoff", "wk20"}


def norm(df):
    df = df.copy()
    df.index = pd.DatetimeIndex(df.index).normalize()
    return df[~df.index.duplicated(keep="last")].sort_index()


def grade(r: dict, px: dict, tri: pd.Series, cl, pxo: "F.Px") -> dict:
    t = r["ticker"]
    df = px.get(t)
    fill, stop0, card = float(r["fill_price"]), float(r["stop0"]), float(r["card_entry"])
    xd, ed = pd.Timestamp(r["exit_date"]), pd.Timestamp(r["entry_date"])
    xp = float(r["exit_price"])
    lo = r.get("buy_zone_low") if r.get("buy_zone_low") is not None else r["band_low"]
    hi = r.get("buy_zone_high") if r.get("buy_zone_high") is not None else r["band_high"]
    p = {}
    p["in_zone"] = int(lo - 1e-9 <= fill <= hi + 1e-9)
    rps = fill - stop0
    rule_inr = min(RISK * BOOK / rps * fill, CAP * BOOK) if rps > 0 else CAP * BOOK
    p["size_rule"] = int(abs(float(r["size_inr"]) / rule_inr - 1) <= 0.01)
    stop_ok = abs(stop0 / float(r["stop"]) - 1) <= 0.005
    opn_x = opn_e = None
    adv = None
    if df is not None:
        o = df["Open"]
        opn_x = float(o[o.index >= xd].iloc[0]) if (o.index >= xd).any() else None
        opn_e = float(o[o.index >= ed].iloc[0]) if (o.index >= ed).any() else None
        pre = df[df.index < ed].tail(20)
        adv = float((pre["Close"] * pre["Volume"]).mean()) if "Volume" in pre and len(pre) else None
        if r["exit_reason"] in STOP_EXITS:
            wk = df["Close"][df.index < xd].resample("W-FRI").last().dropna()
            stop_ok = stop_ok and len(wk) > 0 and float(wk.iloc[-1]) < stop0
    p["stop_honoured"] = int(stop_ok)
    p["exit_rule"] = int(r["exit_reason"] in RULE_EXITS and opn_x is not None and abs(xp / opn_x - 1) <= 0.005)
    tier = "large" if adv and adv > 1e9 else ("mid" if adv and adv > 1e8 else "small")
    p["slippage_band"] = int(opn_e is not None and abs(fill / opn_e - 1) <= TIER[tier])
    score = sum(p.values())
    # ---- outcome split
    R = float(r["r_multiple"])
    risk_card = card - stop0
    r_slip = -(fill - card) / risk_card if risk_card > 0 else 0.0
    r_gap = -max(0.0, stop0 - xp) / rps if (r["exit_reason"] in STOP_EXITS and rps > 0) else 0.0
    beta = F.beta_at(df["Close"], tri, ed) if df is not None else float("nan")
    d_pre = df.index[df.index < ed][-1] if df is not None and (df.index < ed).any() else ed
    d_last = df.index[df.index < xd][-1] if df is not None and (df.index < xd).any() else xd
    mret = F.tri_ret(tri, d_pre, d_last)
    peers = F.cluster_peers(cl, t, ed)
    cret = F.peer_ret(pxo, peers, d_pre, d_last)
    lev = fill / rps if rps > 0 else float("nan")
    r_mkt = beta * mret * lev if beta == beta and mret == mret else float("nan")
    r_clu = (cret - mret) * lev if cret == cret and mret == mret else float("nan")
    r_stock = R - np.nan_to_num(r_mkt) - np.nan_to_num(r_clu) - r_gap - r_slip
    atr = None
    if df is not None:
        s = {"dates": df.index, "h": df["High"].to_numpy(float), "l": df["Low"].to_numpy(float), "c": df["Close"].to_numpy(float)}
        a = Z.weekly_atr13(s)
        i = int(df.index.searchsorted(ed))
        atr = float(a[i]) if i < len(a) and a[i] == a[i] else None
    u = max(rps, atr or 0.0)
    return {"id": r["id"], "ticker": t, "entry_date": str(ed.date()), "exit_date": str(xd.date()),
            "exit_reason": r["exit_reason"], "book_10l_held": bool(r.get("book_10l_held")),
            **{f"p_{k}": v for k, v in p.items()}, "process_score": score, "good_process": score >= 4,
            "R": R, "r_net": r.get("r_net"), "good_outcome": R > 0,
            "R_market": r_mkt, "R_cluster": r_clu, "R_stock": r_stock, "R_gap": r_gap, "R_slippage": r_slip,
            "beta": beta, "mkt_ret": mret, "cluster_ret": cret, "n_peers": len(peers),
            "hybrid_R": R * rps / u if u > 0 else None,
            "excess_R": R - mret * lev if mret == mret else None, "tier": tier}


def grade_open(r: dict, px: dict, tri: pd.Series, cl, pxo) -> dict:
    """ADDENDUM: an open call marked at the last close; process so far out of 4 (exit not yet applicable)."""
    t = r["ticker"]
    df = px.get(t)
    fill, stop0 = float(r["fill_price"]), float(r["stop0"])
    ed = pd.Timestamp(r["entry_date"])
    last_d = df.index[-1] if df is not None else None
    last = float(df["Close"].iloc[-1]) if df is not None else float("nan")
    lo = r.get("buy_zone_low") if r.get("buy_zone_low") is not None else r["band_low"]
    hi = r.get("buy_zone_high") if r.get("buy_zone_high") is not None else r["band_high"]
    rps = fill - stop0
    rule_inr = min(RISK * BOOK / rps * fill, CAP * BOOK) if rps > 0 else CAP * BOOK
    p = {"in_zone": int(lo - 1e-9 <= fill <= hi + 1e-9), "size_rule": int(abs(float(r["size_inr"]) / rule_inr - 1) <= 0.01),
         "stop_level": int(abs(stop0 / float(r["stop"]) - 1) <= 0.005)}
    opn_e, adv = None, None
    if df is not None:
        o = df["Open"]
        opn_e = float(o[o.index >= ed].iloc[0]) if (o.index >= ed).any() else None
        pre = df[df.index < ed].tail(20)
        adv = float((pre["Close"] * pre["Volume"]).mean()) if "Volume" in pre and len(pre) else None
    tier = "large" if adv and adv > 1e9 else ("mid" if adv and adv > 1e8 else "small")
    p["slippage_band"] = int(opn_e is not None and abs(fill / opn_e - 1) <= TIER[tier])
    R = (last - fill) / rps if rps > 0 else float("nan")
    beta = F.beta_at(df["Close"], tri, ed) if df is not None else float("nan")
    d_pre = df.index[df.index < ed][-1] if df is not None and (df.index < ed).any() else ed
    mret = F.tri_ret(tri, d_pre, last_d) if last_d is not None else float("nan")
    cret = F.peer_ret(pxo, F.cluster_peers(cl, t, ed), d_pre, last_d) if last_d is not None else float("nan")
    lev = fill / rps if rps > 0 else float("nan")
    r_mkt = beta * mret * lev if beta == beta and mret == mret else float("nan")
    r_clu = (cret - mret) * lev if cret == cret and mret == mret else float("nan")
    card = float(r["card_entry"])
    r_slip = -(fill - card) / (card - stop0) if card > stop0 else 0.0
    atr = None
    if df is not None:
        s_ = {"dates": df.index, "h": df["High"].to_numpy(float), "l": df["Low"].to_numpy(float), "c": df["Close"].to_numpy(float)}
        a_ = Z.weekly_atr13(s_)
        i = int(df.index.searchsorted(ed))
        atr = float(a_[i]) if i < len(a_) and a_[i] == a_[i] else None
    u = max(rps, atr or 0.0)
    score = sum(p.values())
    return {"id": r["id"], "ticker": t, "entry_date": str(ed.date()), "mark_date": str(last_d.date()) if last_d is not None else None,
            "state": "open", **{f"p_{k}": v for k, v in p.items()}, "process_score_so_far_of4": score, "good_process": score >= 3,
            "R": R, "r_now": r.get("r_now"), "good_outcome": R > 0, "R_market": r_mkt, "R_cluster": r_clu,
            "R_stock": R - np.nan_to_num(r_mkt) - np.nan_to_num(r_clu) - r_slip, "R_gap": 0.0, "R_slippage": r_slip,
            "hybrid_R": R * rps / u if u > 0 else None, "excess_R": R - mret * lev if mret == mret else None,
            "book_10l_held": bool(r.get("book_10l_held")),
            "flag": ("corporate action pending: vendor bonus adjustment in the price cache (R is an artifact)"
                     if r.get("corporate_action_pending") else None)}


def addendum(ic, px, tri, cl, pxo, g_closed: pd.DataFrame) -> dict:
    op = pd.DataFrame([grade_open(r, px, tri, cl, pxo) for r in ic["rows"] if r["state"] == "FILLED"])
    gc = g_closed.copy()
    gc["state"] = "closed"
    gc["flag"] = np.where(gc.ticker == "MANAPPURAM", "vendor-adjustment artifact (fill and exit 1.00339 x cached open)", None)
    allc = pd.concat([gc, op], ignore_index=True, sort=False)

    def summ(d):
        return {"n": int(len(d)), "mean_R": float(d.R.mean()), "mean_hybrid_R": float(pd.to_numeric(d.hybrid_R).mean()),
                "mean_excess_R": float(pd.to_numeric(d.excess_R).mean()), "share_R_positive": float((d.R > 0).mean())}
    two = {f"{'good' if gp else 'bad'}_process|{'good' if go else 'bad'}_outcome": int(((allc.good_process == gp) & (allc.good_outcome == go)).sum())
           for gp in (True, False) for go in (True, False)}
    los = gc[gc.R < 0]
    st_with = float(np.nansum(los.R_stock) / los.R.sum())
    l2 = los[los.ticker != "USHAMART"]
    st_without = float(np.nansum(l2.R_stock) / l2.R.sum())
    clean = allc[allc.flag.isna()]
    out = {"closed_only": summ(gc), "open_only": summ(op), "all_calls": summ(allc), "all_calls_excluding_flagged": summ(clean),
           "flagged": allc.loc[allc.flag.notna(), ["ticker", "state", "flag"]].to_dict("records"), "two_by_two_all_calls": two,
           "stock_share_losing_closed_with_USHAMART": st_with, "stock_share_losing_closed_without_USHAMART": st_without,
           "open_process_score_mean_of4": float(op.process_score_so_far_of4.mean()) if len(op) else None}
    op.to_csv(OUT / "per_call_open.csv", index=False)
    allc.to_csv(OUT / "per_call_all.csv", index=False)
    (OUT / "rp06_addendum.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps(out, indent=1, default=str))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    ic = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    rows = [r for r in ic["rows"] if r["state"] == "EXITED"]
    raw = pd.read_pickle(a.live_ohlcv)
    px = {t: norm(v) for t, v in raw.items() if v is not None and len(v)}
    tri = F.load_tri()
    cl = F.load_clusters()
    pxo = F.Px(raw)
    g = pd.DataFrame([grade(r, px, tri, cl, pxo) for r in rows])
    two = {f"{'good' if gp else 'bad'}_process|{'good' if go else 'bad'}_outcome": int(((g.good_process == gp) & (g.good_outcome == go)).sum())
           for gp in (True, False) for go in (True, False)}
    los = g[g.R < 0]
    tot = float(los.R.sum())
    share = {c: float(np.nansum(los[c]) / tot) for c in ("R_market", "R_cluster", "R_stock", "R_gap", "R_slippage")}
    out = {"as_of": ic["as_of"], "n_closed": int(len(g)), "two_by_two": two,
           "avg_process_score": float(g.process_score.mean()),
           "points_pass_rate": {c: float(g[c].mean()) for c in g.columns if c.startswith("p_")},
           "loss_share_over_losing_calls": share, "n_losing": int(len(los)), "sum_R_losing": tot,
           "mean_R": float(g.R.mean()), "mean_hybrid_R": float(g.hybrid_R.mean()), "mean_excess_R": float(g.excess_R.mean()),
           "inputs": {"live_ohlcv": a.live_ohlcv, "sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest(),
                      "tri_last": str(tri.index.max().date()), "issued_calls_as_of": ic["as_of"]}}
    OUT.mkdir(parents=True, exist_ok=True)
    g.to_csv(OUT / "per_call.csv", index=False)
    (OUT / "rp06.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n_closed", "two_by_two", "avg_process_score", "points_pass_rate", "loss_share_over_losing_calls", "mean_R", "mean_hybrid_R", "mean_excess_R")}, indent=1))
    addendum(ic, px, tri, cl, pxo, g)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
