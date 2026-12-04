"""MEASUREMENT (lead-quant item 3, 2026-12-04): study 0001 as coded (targets re-armed every session, so the book
re-trades toward equal weight daily) beside the intended MONTHLY rebalance (each name traded once, at the first
session after the month-end rank on which it has a quote; an unquoted name keeps retrying). No change to 0001's code:
the monthly arm runs a patched COPY of nq/engine/rebalance_book.py, built in memory by two source insertions.

Metrics (same definitions for both arms):
- pre-tax CAGR / Sharpe / MaxDD: nq.engine.rebalance_book.compute_metrics (via the bt result).
- trades/yr: sell rows / years (years = calendar days / 365.25). Turnover: sum of sell notional (qty x exit) /
  mean equity / years (one-way, x per year).
- costs: CAGR(cost_mult 0) - CAGR(cost_mult 1), pp/yr.
- STCG share and after-tax CAGR: explore_rp04_after_tax_2026_12.trade_after_tax(nav, trades, 2.0, "full", 0.0),
  the RP-04 engine exactly as it computed D3 (window 2017-01-01..2026-06-30).
- gap vs the Momentum 50 fund at equal exposure: after-tax CAGR minus D0 2017_2026 after-tax (rp04_addendum.json).

    python pipelines/diagnostics/explore_0001_monthly_rebalance_2026_12.py OUT.json
"""
from __future__ import annotations

import json
import os
import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("NQ_ROOT") or Path(__file__).resolve().parents[2])   # NQ_ROOT: a checkout holding the git-ignored data
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics"), str(ROOT / "pipelines" / "research")]
import explore_rp04_after_tax_2026_12 as RP  # noqa: E402
import run_0001_xsec_momentum as M  # noqa: E402
from nq.data.membership import load_membership  # noqa: E402
from nq.engine import rebalance_book as RB  # noqa: E402
from nq.universe import build_universe  # noqa: E402
from run_bhanushali_path1 import corrected_universe  # noqa: E402

ADD = ROOT / "diagnostics" / "research" / "2026-12_rp04_after_tax" / "rp04_addendum.json"


def monthly_engine():
    src = Path(RB.__file__).read_text(encoding="utf-8")
    a = "    armed = False                                 # True between a rebalance and the next\n"
    b = "                if pos is not None:\n                    pos.absent = 0\n"
    c = "            armed = True\n"
    for x in (a, b, c):
        assert src.count(x) == 1, x
    src = src.replace(a, a + "    pending: set = set()                          # MONTHLY ARM: names still to trade this period\n")
    src = src.replace(b, b + "                if tkr not in pending:\n                    continue\n                pending.discard(tkr)\n")
    src = src.replace(c, c + "            pending = set(targets)\n")
    mod = types.ModuleType("nq.engine.rebalance_book_monthly")
    mod.__package__ = "nq.engine"
    mod.__file__ = RB.__file__
    sys.modules[mod.__name__] = mod                 # dataclasses resolve annotations through sys.modules
    exec(compile(src, "rebalance_book_monthly", "exec"), mod.__dict__)
    return mod


def band():
    ohlcv, mem = corrected_universe(), load_membership()
    p = M.add_signals(build_universe(ohlcv, mem, start=M.START, end=M.END))
    keep = p["ticker"].isin(p.loc[p["size_band"] == M.BAND, "ticker"].unique())
    b = p[keep].copy()
    b["rank"] = np.where(b["eligible"] & (b["size_band"] == M.BAND) & b["nms"].notna(), b["nms"], np.nan)
    return b


def main(out: str) -> dict:
    b = band()
    eng = {"as_coded": RB, "monthly": monthly_engine()}
    d0 = json.loads(ADD.read_text())["D0"]["D0"]["2017_2026"]
    res = {"D0_2017_2026_after_tax": d0["after_tax"]}
    for arm, E in eng.items():
        r = {}
        for cm in (1.0, 0.0):
            bt = E.simulate_rebalance_book(b, cfg=E.RebalanceConfig(**{**M.BOOK, "cost_mult": cm}), start=M.START,
                                           end=M.END, initial_capital=1_000_000.0)
            m = bt["metrics"]
            if cm == 0.0:
                r["cagr_gross_pct"] = m["cagr_pct"]
                continue
            nav, tr = RP.bt_series(bt)
            nav, tr = RP.window(nav, tr, "2017-01-01", "2026-06-30")
            yrs = (nav.index[-1] - nav.index[0]).days / 365.25
            at = RP.trade_after_tax(nav, tr, 2.0, "full", 0.0)
            r.update(cagr_pct=m["cagr_pct"], sharpe=m["sharpe"], max_drawdown_pct=m["max_drawdown_pct"],
                     n_sell_rows=len(bt["trades"]), trades_per_year=round(len(bt["trades"]) / yrs, 1),
                     sell_notional_turnover_x_per_year=round(float((tr["qty"] * tr["exit"]).sum() / nav.mean() / yrs), 2),
                     stcg_share_of_gains=at["st_share"],
                     avg_hold_days=at["avg_hold_days"], after_tax_cagr_pct=at["cagr"],
                     gap_vs_D0_after_tax_pp=at["cagr"] - d0["after_tax"])
            print(arm, {k: v for k, v in r.items()}, flush=True)
        r["costs_pp_per_year"] = r["cagr_gross_pct"] - r["cagr_pct"]
        res[arm] = r
    Path(out).write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, default=float))
    return res


if __name__ == "__main__":
    main(sys.argv[1])
