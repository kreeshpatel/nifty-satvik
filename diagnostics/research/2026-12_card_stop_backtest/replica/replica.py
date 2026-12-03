"""BLIND REPLICA (rule 3) of 2026-12_card_stop_backtest_METHOD.md sec.5, written from the METHOD only.

Does NOT read or import the study script. Calls the engine directly (no L.replay: no cache, no run ledger write).
Library functions used, as the METHOD names them: nq.lab.runs (engine_kwargs, normalize_config, CUT),
nq.lab.ensemble.prepare_context, R94.backtest (stop_rule lever), call_metrics.weekly_atr13_at,
explore_rp04_after_tax_2026_12 (trade_after_tax, p95_med, wk).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[4]
for p in (ROOT, ROOT / "scripts", ROOT / "pipelines" / "diagnostics"):
    sys.path.insert(0, str(p))

import nq.lab.runs as L                                   # noqa: E402
from nq.lab.ensemble import prepare_context               # noqa: E402
from call_metrics import weekly_atr13_at                  # noqa: E402
import explore_rp04_after_tax_2026_12 as RP               # noqa: E402

OUT = Path(__file__).resolve().parent
START = "2019-01-01"


def run(ctx, R94, cfg_over: dict, stop_rule: str):
    cfg = L.normalize_config({**cfg_over, "start": START})
    kw = L.engine_kwargs(cfg)
    ledger: list = []
    out = R94.backtest(ctx.P, ctx.mem, ledger=ledger, a_grade=ctx.a_grade("default") if cfg["grade_gate"] else None,
                       **kw, demerger_events=ctx.events, stop_rule=stop_rule)
    nav = pd.Series(out["curve"], dtype=float)
    nav.index = pd.DatetimeIndex(nav.index).normalize()
    nav = nav[~nav.index.duplicated(keep="last")].sort_index()
    nav = nav[nav.index >= pd.Timestamp(START)]
    assert nav.index.max() <= pd.Timestamp(L.CUT)
    return nav, pd.DataFrame(ledger), kw


def hybrid(led: pd.DataFrame, P: dict) -> tuple[pd.Series, int]:
    vals, missing = [], 0
    for _, r in led.iterrows():
        unit = float(r["entry"]) - float(r["stop0"])
        s = P.get(r["tkr"])
        atr = weekly_atr13_at(s["dates"], s["h"], s["l"], s["c"], str(pd.Timestamp(r["entry_date"]).date())) if s else None
        if atr is None or not np.isfinite(atr):
            missing += 1
            vals.append(float(r["R"]))         # no ATR: denominator = unit, i.e. hybrid R = R (resolution A4)
            continue
        vals.append(float(r["R"]) * unit / max(unit, atr))
    return pd.Series(vals, index=led.index), missing


def metrics(nav, led, P) -> dict:
    closed = led[led["reason"] != "eos"]
    hy, miss = hybrid(led, P)
    # A = METHOD literal (sec.3/sec.4.4): closed trades only; open-at-cut gain enters as unrealised, taxed short-term.
    tr = closed.rename(columns={"net_pnl": "pnl"})[["entry_date", "exit_date", "pnl"]]
    at = RP.trade_after_tax(nav, tr, 2.0, "full", 0.0)
    p95 = RP.p95_med(RP.wk(at["series"]).to_numpy())
    # B = all ledger rows (eos rows exit at the last bar, classed ST/LT by holding days). This is the convention
    # that reproduces RP-04 D4 18.28% / 184 d / 37% ST share; it contradicts the METHOD text. Reported beside A.
    trb = led.rename(columns={"net_pnl": "pnl"})[["entry_date", "exit_date", "pnl"]]
    atb = RP.trade_after_tax(nav, trb, 2.0, "full", 0.0)
    p95b = RP.p95_med(RP.wk(atb["series"]).to_numpy())
    return {"trades": int(len(led)), "closed": int(len(closed)), "open_at_cut": int((led["reason"] == "eos").sum()),
            "mean_R": float(led["R"].mean()), "mean_hybrid_R": float(hy.mean()), "atr_missing": miss,
            "A_closed_only": {"after_tax_cagr_pct": float(at["cagr"]), "weekly_p95_b8": float(p95),
                              "avg_hold_days": at["avg_hold_days"], "st_share": at["st_share"]},
            "B_all_rows": {"after_tax_cagr_pct": float(atb["cagr"]), "weekly_p95_b8": float(p95b),
                           "avg_hold_days": atb["avg_hold_days"], "st_share": atb["st_share"]},
            "pretax_cagr_pct": float(((nav.iloc[-1] / nav.iloc[0]) ** (365.25 / (nav.index[-1] - nav.index[0]).days) - 1) * 100),
            "nav_first": str(nav.index[0].date()), "nav_last": str(nav.index[-1].date())}


def main() -> int:
    t0 = time.time()
    R94 = L._engine()[0]
    ctx = prepare_context()
    assert pd.Timestamp(ctx.last_bar) <= pd.Timestamp(L.CUT)
    res = {"last_bar": str(pd.Timestamp(ctx.last_bar).date()), "window_start": START}
    nav, led, _ = run(ctx, R94, {"fill_guard": None}, "engine")
    res["anchor_engine_guard_off"] = metrics(nav, led, ctx.P)
    for rule in ("engine", "card"):
        nav, led, kw = run(ctx, R94, {}, rule)
        assert kw.get("no_fill_at_or_below_stop") is True
        res[rule] = metrics(nav, led, ctx.P)
        led.to_csv(OUT / f"ledger_{rule}.csv", index=False)
        print(rule, res[rule], flush=True)
    res["anchor_engine_guard_off"]["target"] = 18.28
    res["seconds"] = round(time.time() - t0, 1)
    (OUT / "replica_results.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
