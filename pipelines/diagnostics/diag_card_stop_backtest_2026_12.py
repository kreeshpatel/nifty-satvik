"""MEASUREMENT: the live swing backtest with the card/record stop vs the engine stop.

Method: diagnostics/research/2026-12_card_stop_backtest_METHOD.md (committed before compute).

    python pipelines/diagnostics/diag_card_stop_backtest_2026_12.py [n_paths]

No trial counter moves; the lab run ledger is not written; the cut universe only (<= 2024-06-30, asserted).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

import call_metrics as CM  # noqa: E402
import explore_rp04_after_tax_2026_12 as T  # noqa: E402
from nq.lab import ensemble as E  # noqa: E402
from nq.lab import runs as L  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 20
OUT = ROOT / "diagnostics" / "research" / "2026-12_card_stop_backtest"
RULES = ("engine", "card")
WINDOWS = {"2017_2024": "2017-01-01", "2019_2024": "2019-01-01"}
ANCHOR_D4 = 18.28          # RP-04 D4 after-tax CAGR, corrected engine, pre-guard (2026-12_rp04_after_tax.md)


def run(R94, ctx, start: str, rule: str, guard: bool = True, cost_delta: float = 0.0):
    kw = L.engine_kwargs({**L.normalize_config({}), **({} if guard else {"fill_guard": None})})
    kw["start"] = start
    kw["stop_rule"] = rule
    led: list = []
    with E.cost_jitter(cost_delta):
        out = R94.backtest(ctx.P, ctx.mem, ledger=led, a_grade=ctx.a_grade("default"), **kw,
                           demerger_events=ctx.events)
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    return nav, pd.DataFrame(led)


def hybrid_r(P, led: pd.DataFrame) -> pd.Series:
    out = []
    for r in led.itertuples():
        s = P[r.tkr]
        atr = CM.weekly_atr13_at(s["dates"], s["h"], s["l"], s["c"], str(pd.Timestamp(r.entry_date).date()))
        rps = float(r.entry) - float(r.stop0)
        unit = max(rps, atr) if atr else rps
        out.append(float(r.R) * rps / unit if rps > 0 else np.nan)
    return pd.Series(out, index=led.index)


def metrics(P, nav: pd.Series, led: pd.DataFrame) -> dict:
    tr = pd.DataFrame({"ticker": led.tkr, "entry_date": pd.to_datetime(led.entry_date),
                       "exit_date": pd.to_datetime(led.exit_date), "pnl": led.net_pnl})
    tr = tr[tr.exit_date.notna()]
    at = T.trade_after_tax(nav, tr, 2.0, "full", 0.0)
    hy = hybrid_r(P, led)
    return {"trades": int(len(led)), "trades_closed": int(len(tr)),
            "mean_R": float(led["R"].astype(float).mean()), "mean_hybrid_R": float(hy.mean()),
            "after_tax_cagr_pct": float(at["cagr"]),
            "p95_weekly_block8_pct": float(T.p95_med(T.wk(at["series"]).to_numpy())),   # p95_med is in %
            "pre_tax_cagr_pct": float(((nav.iloc[-1] / nav.iloc[0]) ** (365.25 / (nav.index[-1] - nav.index[0]).days) - 1) * 100),
            "stop_pct_median": float(((led.entry - led.stop0) / led.entry * 100).median()),
            # added after first look (mean R 4.2 under the card rule): stops inside 1% of the fill (degenerate R)
            "n_stop_lt_1pct": int(((led.entry - led.stop0) / led.entry < 0.01).sum()),
            "n_stop_below_1atr": int(sum(1 for x, r in zip(hy, led.R) if abs(x) < abs(float(r)) - 1e-9))}


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = E.prepare_context()
    R94 = L._engine()[0]
    res = {"method": "diagnostics/research/2026-12_card_stop_backtest_METHOD.md", "cut": L.CUT,
           "last_bar": str(ctx.last_bar.date())}

    # anchor (rule 4): engine rule, guard off, 2019-24 == RP-04 D4 18.28%
    nav, led = run(R94, ctx, WINDOWS["2019_2024"], "engine", guard=False)
    a = metrics(ctx.P, nav, led)
    res["anchor"] = {"rp04_d4_after_tax_cagr_pct": ANCHOR_D4, "reproduced": a["after_tax_cagr_pct"],
                     "ok": abs(a["after_tax_cagr_pct"] - ANCHOR_D4) <= 0.05}
    print("anchor", res["anchor"], flush=True)
    if not res["anchor"]["ok"]:
        (OUT / "card_stop_backtest.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print("ANCHOR FAILED: stop", flush=True)
        return 1

    for w, start in WINDOWS.items():
        res[w] = {}
        for rule in RULES:
            nav, led = run(R94, ctx, start, rule)
            res[w][rule] = metrics(ctx.P, nav, led)
            led.assign(hybrid_R=hybrid_r(ctx.P, led))[["tkr", "entry_date", "exit_date", "entry", "stop0", "R",
                                                        "hybrid_R", "reason"]].to_csv(
                OUT / f"ledger_{w}_{rule}.csv", index=False)
            print(w, rule, {k: round(v, 3) for k, v in res[w][rule].items()}, round(time.time() - t0), flush=True)

    draws = E.draw_perturbations(N, E.DEFAULT_SEED)
    paths = {r: [] for r in RULES}
    for _, d in draws.iterrows():
        for rule in RULES:
            nav, led = run(R94, ctx, str(d["start"]), rule, cost_delta=float(d["cost_delta"]))
            paths[rule].append(E.slice_metrics(nav, led, E.REPORT_FROM))
        print("path", int(d["path"]) + 1, {r: round(v[-1]["sharpe"], 3) for r, v in paths.items()}, flush=True)
    df = {r: pd.DataFrame(v) for r, v in paths.items()}
    ens = {"n_paths": N, "seed": E.DEFAULT_SEED, "report_from": E.REPORT_FROM}
    for k in ("sharpe", "cagr", "maxdd", "mean_R"):
        delta = (df["card"][k] - df["engine"][k]).to_numpy()
        ens[k] = {"engine_median": float(df["engine"][k].median()), "card_median": float(df["card"][k].median()),
                  "delta_p5": float(np.percentile(delta, 5)), "delta_p50": float(np.percentile(delta, 50)),
                  "delta_p95": float(np.percentile(delta, 95)),
                  "reading": ("robustly better" if np.percentile(delta, 5) > 0 else
                              "robustly worse" if np.percentile(delta, 95) < 0 else "inside path noise")}
    res["ensemble"] = ens
    res["seconds"] = round(time.time() - t0)
    (OUT / "card_stop_backtest.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
