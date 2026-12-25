"""RP-37 backtest part: the card-stop substrate split at 1 x weekly ATR13 (METHOD §2).

The same engine call as pipelines/diagnostics/diag_card_stop_backtest_2026_12.py (card rule), re-run to keep the
columns the committed ledgers dropped (net_pnl, sessions, ATR13). One capped path; no p-value; no trial.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "pipelines" / "diagnostics")]

OUT = ROOT / "diagnostics" / "research" / "2026-12_rp37_stop_floor"
CARD_CSV = ROOT / "diagnostics" / "research" / "2026-12_card_stop_backtest"
WINDOWS = {"2019_2024": "2019-01-01", "2017_2024": "2017-01-01"}
CAP_PCT = 0.0995           # a stop at the 10% stop cap (A4)
# The live record counts the entry session (scripts/issued_calls.py:751); sessions_between() does not, so the
# live "<= 11 sessions" is "<= 10" here. Aligned 2026-12-25 on lead-quant review.
FAST_BT = 10


def sessions_between(dates, a, b) -> int | None:
    if b is None or pd.isna(b):
        return None
    d = pd.DatetimeIndex(dates).normalize()
    return int(((d > pd.Timestamp(a)) & (d <= pd.Timestamp(b))).sum())


def enrich(P, led: pd.DataFrame) -> pd.DataFrame:
    import call_metrics as CM
    rows = []
    for r in led.itertuples():
        s = P[r.tkr]
        atr = CM.weekly_atr13_at(s["dates"], s["h"], s["l"], s["c"], str(pd.Timestamp(r.entry_date).date()))
        en, st = float(r.entry), float(r.stop0)
        rps = en - st
        unit = max(rps, atr) if atr else rps
        rows.append({"tkr": r.tkr, "entry_date": str(pd.Timestamp(r.entry_date).date()),
                     "exit_date": None if pd.isna(r.exit_date) else str(pd.Timestamp(r.exit_date).date()),
                     "entry": en, "stop0": st, "atr13": atr, "stop_pct": rps / en, "atr_pct": (atr / en) if atr else None,
                     "tight": (rps / en < atr / en) if atr else None, "at_cap": rps / en >= CAP_PCT,
                     "R": float(r.R), "hybrid_R": float(r.R) * rps / unit if rps > 0 else np.nan,
                     "net_pnl": float(getattr(r, "net_pnl", np.nan)), "reason": r.reason,
                     "sessions": sessions_between(s["dates"], r.entry_date, r.exit_date)})
    return pd.DataFrame(rows)


def summarise(df: pd.DataFrame) -> dict:
    def side(x: pd.DataFrame) -> dict:
        closed = x[x.reason != "eos"]
        return {"n": int(len(x)), "share": round(len(x) / len(df), 4) if len(df) else None,
                "mean_R": round(float(x.R.mean()), 4), "mean_hybrid_R": round(float(x.hybrid_R.mean()), 4),
                "median_sessions_closed": float(closed.sessions.median()) if len(closed) else None,
                "rupees_sum": round(float(x.net_pnl.sum()), 0), "rupees_mean": round(float(x.net_pnl.mean()), 0),
                "n_open_at_cut": int((x.reason == "eos").sum()), "share_at_10pct_cap": round(float(x.at_cap.mean()), 4),
                "median_stop_pct": round(float(x.stop_pct.median() * 100), 3),
                "fast_stopouts_live_le_11": int(((x.reason == "stop") & (x.sessions <= FAST_BT)).sum())}
    lab = df[df.tight.notna()]
    return {"n": int(len(df)), "atr_unavailable": int(df.tight.isna().sum()),
            "median_stop_pct": round(float(df.stop_pct.median() * 100), 3),
            "median_atr_pct": round(float(df.atr_pct.median() * 100), 3),
            "tight_lt_1atr": side(lab[lab.tight == True]),        # noqa: E712
            "wide_ge_1atr": side(lab[lab.tight == False]),        # noqa: E712
            "closed_only": {"tight": side(lab[(lab.tight == True) & (lab.reason != "eos")]),    # noqa: E712
                            "wide": side(lab[(lab.tight == False) & (lab.reason != "eos")])}}   # noqa: E712


def run_all() -> dict:
    import diag_card_stop_backtest_2026_12 as CS
    from nq.lab import ensemble as E
    from nq.lab import runs as L
    ctx = E.prepare_context()
    assert ctx.last_bar <= pd.Timestamp("2024-06-30"), ctx.last_bar       # the sealed slice is never read
    R94 = L._engine()[0]
    res = {"last_bar": str(ctx.last_bar.date())}
    nav, led = CS.run(R94, ctx, "2019-01-01", "engine", guard=False)       # anchor first (METHOD §2)
    a = CS.metrics(ctx.P, nav, led)["after_tax_cagr_pct"]
    res["anchor"] = {"rp04_d4_after_tax_cagr_pct": CS.ANCHOR_D4, "reproduced": a, "ok": abs(a - CS.ANCHOR_D4) <= 0.05}
    print("anchor", res["anchor"], flush=True)
    if not res["anchor"]["ok"]:
        return res
    for w, start in WINDOWS.items():
        nav, led = CS.run(R94, ctx, start, "card")
        df = enrich(ctx.P, led)
        ref = pd.read_csv(CARD_CSV / f"ledger_{w}_card.csv")
        same = (len(ref) == len(df) and list(ref.tkr) == list(df.tkr)
                and np.allclose(ref.R.to_numpy(), df.R.round(3).to_numpy(), atol=1e-3))
        df.to_csv(OUT / f"ledger_{w}_card_enriched.csv", index=False)
        res[w] = {"matches_committed_ledger": bool(same), **summarise(df)}
        print(w, "matches", same, flush=True)
    return res
