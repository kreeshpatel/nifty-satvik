"""SHADOW sizing of every issued call (SYS-04 Build 1, owner 2026-12-03). Reporting only.

For each issued call, the sizing engine (`nq.risk.sizing.size`) is run as if it sized the call record. The result
is written beside the live fields as shadow_*:
- book: the call record's fixed Rs 10L base (call_metrics.EQ0);
- heat: the shadow risk of the calls still open on the call's date;
- price: the fill for a filled call, the card entry otherwise;
- stop: stop0 for a filled call, the card stop otherwise;
- ATR13: the signal week's;
- liquidity: the median traded value of the 20 sessions before the call's date.

Nothing here feeds a fill, a stop, a live size or the Rs 10L book. The fields are owner-only: the API strips them
for members, and the member cards never carry them.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import call_metrics as CM
from nq.risk import sizing as SZ

SHADOW_FIELDS = ("shadow_size_shares", "shadow_size_inr", "shadow_risk_inr", "shadow_binding_cap",
                 "shadow_gap3x_loss_x_budget")
FILLED = ("FILLED", "EXITED")


def call_date(r: dict) -> str | None:
    """The date the call is sized on: the fill date if filled, else the first session after the issue Friday."""
    if r.get("state") in FILLED and r.get("entry_date"):
        return str(r["entry_date"])[:10]
    if r.get("issued_date"):
        return str((pd.Timestamp(r["issued_date"]) + pd.offsets.BDay(1)).date())
    return None


def median_traded_value(df: pd.DataFrame, d: str, n: int = 20) -> float | None:
    """Median Close x Volume over the n sessions strictly before d (known before the fill)."""
    if df is None or "Volume" not in df.columns or "Close" not in df.columns:
        return None
    idx = pd.DatetimeIndex(df.index).normalize()
    m = idx < pd.Timestamp(d).normalize()
    tv = (df["Close"].to_numpy(float) * df["Volume"].to_numpy(float))[m][-n:]
    tv = tv[np.isfinite(tv)]
    return float(np.median(tv)) if len(tv) >= n else None


def atr13(df: pd.DataFrame | None, d: str) -> float | None:
    if df is None:
        return None
    return CM.weekly_atr13_at(df.index, df["High"], df["Low"], df["Close"], d)


def apply_shadow_sizing(rows: list[dict], ohlcv: dict | None, prior: list[dict] | None = None) -> dict:
    """Adds SHADOW_FIELDS to every row in place; returns a report. A row whose name the price data no longer carries
    keeps the prior record's shadow fields. Only shadow_* keys are written."""
    old = {r["id"]: r for r in prior or []}
    ohlcv = ohlcv or {}
    order = sorted((r for r in rows if call_date(r)), key=lambda r: (call_date(r), r["id"]))
    open_book: list[tuple[str | None, float]] = []           # (exit date or None, shadow risk) of filled calls
    report = []
    for r in order:
        d = call_date(r)
        filled = r.get("state") in FILLED and r.get("fill_price") is not None
        entry = r.get("fill_price") if filled else r.get("card_entry")
        stop = r.get("stop0") if filled else r.get("stop")
        df = ohlcv.get(r.get("ticker"))
        if entry is None or stop is None or (df is None and r["id"] in old):
            for k in SHADOW_FIELDS:
                r[k] = old.get(r["id"], {}).get(k)
            if filled and r.get("shadow_risk_inr"):
                open_book.append((r.get("exit_date"), float(r["shadow_risk_inr"])))
            continue
        a = r.get("atr13_signal") if filled and r.get("atr13_signal") is not None else atr13(df, d)
        heat = sum(risk for ex, risk in open_book if ex is None or str(ex)[:10] > d)
        out = SZ.size({"entry": float(entry), "stop": float(stop), "atr13": a},
                      {"equity": CM.EQ0, "open_risk_inr": heat},
                      {"price": float(entry), "median_traded_value_20": median_traded_value(df, d)})
        r["shadow_size_shares"] = out["shares"]
        r["shadow_size_inr"] = round(out["inr"], 2)
        r["shadow_risk_inr"] = round(out["risk_inr"], 2)
        r["shadow_binding_cap"] = out["binding_cap"]
        g3 = out["gap_stress"]["gap3x_loss_x_budget"]
        r["shadow_gap3x_loss_x_budget"] = None if g3 is None or not math.isfinite(g3) else round(g3, 3)
        if filled and out["risk_inr"] > 0:
            open_book.append((r.get("exit_date"), out["risk_inr"]))
        report.append({"id": r["id"], "state": r.get("state"), "date": d, "heat_before_inr": round(heat, 2),
                       "worst_loss_x_budget": out["gap_stress"]["worst_loss_x_budget"], "notes": out["notes"]})
    for r in rows:                                            # rows with no date still carry the keys
        for k in SHADOW_FIELDS:
            r.setdefault(k, None)
    return {"rows": report}
