"""SHADOW sizing of the issued calls and of the Rs 10L paper book's fills (SYS-04 Build 1, owner 2026-12-03).
Reporting only. Nothing here feeds a fill, a stop, a live size or the Rs 10L book.

Two outputs, labelled by prefix (owner revision, 2026-12-03):

standalone_size_*  per issued call, HEAT CAP OFF: what a member with a fresh book would size.
    min(1.0% budget / hybrid R unit, 20% notional, 2% of the 20-session median traded value), on the Rs 10L base
    (call_metrics.EQ0). price = the fill for a filled call, the card entry otherwise; stop = stop0 for a filled call,
    the card stop otherwise; ATR13 = the signal week's.

book_size_*  per fill of the Rs 10L paper book (results/paper_trades_10l.jsonl), HEAT CAP ON: total open hybrid
    risk <= 6% of the book, where the open risk is the book's ACTUAL open positions on the fill date (their real
    shares x hybrid R unit), not shadow sizes. Equity is the Rs 10L base [assumed: the book's daily NAV is not
    committed]. Written on the issued call the fill belongs to (book_10l join), one entry per fill.

Gap stress uses the stock's own NSE price band from results/surveillance_record.json, the latest band list on or
before the signal (issue) date. A name with no band on record (the record starts 2026-11-23; F&O names carry no
fixed band) falls back to 20% and is flagged band_source = "fallback_20".

The fields are owner-only: the API strips both prefixes for members, and the member cards never carry them.
"""
from __future__ import annotations

import dataclasses
import math

import numpy as np
import pandas as pd

import call_metrics as CM
from nq.risk import sizing as SZ

STANDALONE_FIELDS = ("standalone_size_shares", "standalone_size_inr", "standalone_size_risk_inr",
                     "standalone_size_binding_cap", "standalone_size_gap3x_x_budget",
                     "standalone_size_circuit_x_budget", "standalone_size_band_pct", "standalone_size_band_source")
BOOK_FIELDS = ("book_size_fills",)
SHADOW_FIELDS = STANDALONE_FIELDS + BOOK_FIELDS
OWNER_ONLY_PREFIXES = ("standalone_size_", "book_size_")
FILLED = ("FILLED", "EXITED")
NO_HEAT = dataclasses.replace(SZ.DEFAULT, heat_cap_pct=math.inf)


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


def band_at(bands_record: dict | None, ticker: str, d: str | None) -> tuple[float | None, str]:
    """(band as a fraction, source): the name's price band from the latest band list on or before d.
    source = "record" when found, "fallback_20" when the record has no band for the name on that date."""
    bands = (bands_record or {}).get("bands") or {}
    if d:
        on = sorted(k for k in bands if k <= str(d)[:10])
        if on:
            b = ((bands[on[-1]] or {}).get("b") or {}).get(ticker)
            if b is not None:
                return float(b) / 100.0, "record"
    return None, "fallback_20"


def _x(v):
    return None if v is None or not math.isfinite(v) else round(v, 3)


def _carry(r: dict, old: dict, keys) -> None:
    for k in keys:
        r[k] = old.get(r["id"], {}).get(k)


def _standalone(rows, ohlcv, bands, old) -> list[dict]:
    report = []
    for r in sorted((r for r in rows if call_date(r)), key=lambda r: (call_date(r), r["id"])):
        d = call_date(r)
        filled = r.get("state") in FILLED and r.get("fill_price") is not None
        entry = r.get("fill_price") if filled else r.get("card_entry")
        stop = r.get("stop0") if filled else r.get("stop")
        df = ohlcv.get(r.get("ticker"))
        if entry is None or stop is None or (df is None and r["id"] in old):
            _carry(r, old, STANDALONE_FIELDS)
            continue
        band, src = band_at(bands, r["ticker"], r.get("issued_date"))
        out = SZ.size({"entry": float(entry), "stop": float(stop), "atr13": atr13(df, d)},
                      {"equity": CM.EQ0, "open_risk_inr": 0.0},
                      {"price": float(entry), "median_traded_value_20": median_traded_value(df, d),
                       "circuit_band": band}, NO_HEAT)
        g = out["gap_stress"]
        r.update({"standalone_size_shares": out["shares"], "standalone_size_inr": round(out["inr"], 2),
                  "standalone_size_risk_inr": round(out["risk_inr"], 2),
                  "standalone_size_binding_cap": out["binding_cap"],
                  "standalone_size_gap3x_x_budget": _x(g["gap3x_loss_x_budget"]),
                  "standalone_size_circuit_x_budget": _x(g["circuit_loss_x_budget"]),
                  "standalone_size_band_pct": round(g["circuit_band"] * 100, 2), "standalone_size_band_source": src})
        report.append({"id": r["id"], "date": d, "notes": out["notes"]})
    return report


def _trade_unit(t: dict, row: dict | None, df) -> tuple[float | None, float | None, str]:
    """(stop, hybrid R unit per share, stop source) of a book trade at its fill: the record stop rule
    max(card stop, 0.9 x fill) when the trade joins an issued call, else the book's last-seen stop."""
    fill = t.get("entry")
    if fill is None:
        return None, None, "none"
    if row is not None and row.get("stop") is not None:
        stop, src = max(float(row["stop"]), 0.9 * float(fill)), "record_rule"
    elif t.get("stop_last_seen") is not None:
        stop, src = float(t["stop_last_seen"]), "stop_last_seen"
    else:
        return None, None, "none"
    return stop, SZ.r_unit(float(fill), stop, atr13(df, str(t["entry_date"])[:10])), src


def _book(rows, trades, ohlcv, bands, old) -> list[dict]:
    """book_size_fills on each issued call that holds a Rs 10L fill; returns one report row per book fill."""
    row_of = {}
    for r in rows:
        for b in r.get("book_10l") or []:
            if isinstance(b, dict) and b.get("trade_id"):
                row_of[b["trade_id"]] = r
    tr = sorted((t for t in (trades or {}).values() if t.get("kind", "trade") == "trade" and t.get("entry_date")),
                key=lambda t: (str(t["entry_date"])[:10], t["trade_id"]))
    units = {}
    for t in tr:
        units[t["trade_id"]] = _trade_unit(t, row_of.get(t["trade_id"]), ohlcv.get(t["ticker"]))
    fills: dict[str, list] = {}
    report = []
    for i, t in enumerate(tr):
        d = str(t["entry_date"])[:10]
        row = row_of.get(t["trade_id"])
        stop, unit, src = units[t["trade_id"]]
        df = ohlcv.get(t["ticker"])
        open_now = [u for u in tr[:i] if (u.get("exit_date") is None or str(u["exit_date"])[:10] > d)]
        heat = sum(float(u.get("shares") or 0) * (units[u["trade_id"]][1] or 0.0) for u in open_now)
        if stop is None or df is None:
            report.append({"trade_id": t["trade_id"], "date": d, "skipped": "no stop or no price data"})
            continue
        band, bsrc = band_at(bands, t["ticker"], row.get("issued_date") if row else d)
        out = SZ.size({"entry": float(t["entry"]), "stop": stop, "atr13": atr13(df, d)},
                      {"equity": CM.EQ0, "open_risk_inr": heat},
                      {"price": float(t["entry"]), "median_traded_value_20": median_traded_value(df, d),
                       "circuit_band": band})
        g = out["gap_stress"]
        f = {"trade_id": t["trade_id"], "date": d, "shares": out["shares"], "inr": round(out["inr"], 2),
             "risk_inr": round(out["risk_inr"], 2), "binding_cap": out["binding_cap"],
             "open_heat_pct": round(100 * heat / CM.EQ0, 3), "n_open": len(open_now),
             "actual_shares": t.get("shares"), "stop_source": src,
             "gap3x_x_budget": _x(g["gap3x_loss_x_budget"]), "circuit_x_budget": _x(g["circuit_loss_x_budget"]),
             "band_pct": round(g["circuit_band"] * 100, 2), "band_source": bsrc}
        report.append(dict(f, joined_call=row["id"] if row else None))
        if row is not None:
            fills.setdefault(row["id"], []).append(f)
    for r in rows:
        if r["id"] in fills:
            r["book_size_fills"] = fills[r["id"]]
        elif r.get("book_10l") and r["id"] in old and old[r["id"]].get("book_size_fills"):
            r["book_size_fills"] = old[r["id"]]["book_size_fills"]          # price data missing: carry the prior
    return report


def apply_shadow_sizing(rows: list[dict], ohlcv: dict | None, prior: list[dict] | None = None,
                        bands: dict | None = None, book_trades: dict | None = None) -> dict:
    """Adds SHADOW_FIELDS to every row in place; returns {standalone: [...], book: [...]}. A row whose name the price
    data no longer carries keeps the prior record's fields. Only standalone_size_* / book_size_* keys are written."""
    old = {r["id"]: r for r in prior or []}
    ohlcv = ohlcv or {}
    rep = {"standalone": _standalone(rows, ohlcv, bands, old), "book": _book(rows, book_trades, ohlcv, bands, old)}
    for r in rows:                                            # every row carries the keys
        for k in SHADOW_FIELDS:
            r.setdefault(k, None)
    return rep
