"""SHADOW sizing of the issued calls and of the Rs 10L paper book's fills (SYS-04 Build 1, owner 2026-12-03).
Reporting only. Nothing here feeds a fill, a stop, a live size or the Rs 10L book.

Two outputs, labelled by prefix (owner revision, 2026-12-03):

standalone_size_*  per issued call, HEAT CAP OFF: what a member with a fresh book would size.
    min(1.0% budget / hybrid R unit, 20% notional, 2% of the 20-session median traded value), on the Rs 10L base
    (call_metrics.EQ0). price = the fill for a filled call, the card entry otherwise; stop = stop0 for a filled call,
    the card stop otherwise; ATR13 = the signal week's.

book_size_*  per fill of the Rs 10L paper book, HEAT CAP ON: total open hybrid risk <= 6% of the book's equity, where
    the open risk is the book's ACTUAL positions held beside the fill (real shares x hybrid R unit), not shadow
    sizes. Source: results/brain/position_log.csv.gz, the book's daily holdings with its stop and equity.
    results/paper_trades_10l.jsonl records CLOSED trades only, so it cannot give the open positions (deviation from
    the owner's wording, stated in the report). Written on the issued call the fill belongs to (same ticker and
    entry date, or the book_10l join), one entry per fill.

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


POSITION_LOG = "brain/position_log.csv.gz"


def book_fills(log: pd.DataFrame) -> list[dict]:
    """The Rs 10L book's fills from its daily holdings log (results/brain/position_log.csv.gz): a (ticker, entry)
    pair that is held on a date and was not held on the log's previous date. Each fill carries the positions
    held beside it on that date (its open book) and the book's equity."""
    if log is None or not len(log):
        return []
    d = log.copy()
    d["date"] = d["date"].astype(str).str[:10]
    d["_k"] = list(zip(d["tkr"], d["entry"].round(4)))
    out, prev = [], set()
    for dt, g in d.sort_values(["date", "tkr"]).groupby("date", sort=True):
        cur = set(g["_k"])
        for _, x in g.iterrows():
            if x["_k"] in prev:
                continue
            others = g[g["_k"] != x["_k"]]
            out.append({"trade_id": f"{x['tkr']}:{dt}", "ticker": x["tkr"], "date": dt, "entry": float(x["entry"]),
                        "stop": float(x["stop"]), "shares": float(x["shares"]), "equity": float(x["equity"]),
                        "open": [{"ticker": o["tkr"], "entry": float(o["entry"]), "stop": float(o["stop"]),
                                  "shares": float(o["shares"])} for _, o in others.iterrows()
                                 if o["_k"] in prev]})
        prev = cur
    return out


def _entry_dates(log: pd.DataFrame) -> dict:
    d = log.copy()
    d["date"] = d["date"].astype(str).str[:10]
    return {(t, round(e, 4)): dt for (t, e), dt in d.groupby([d["tkr"], d["entry"].round(4)])["date"].min().items()}


def _book(rows, log, ohlcv, bands, old) -> list[dict]:
    """book_size_fills on the issued call each Rs 10L fill belongs to; returns one report row per book fill.
    Open risk = the book's ACTUAL positions held beside the fill: real shares x hybrid R unit, where the unit is
    max(entry - the book's stop on that date, ATR13 at the position's own entry)."""
    if log is None:
        for r in rows:
            if r["id"] in old and old[r["id"]].get("book_size_fills"):
                r["book_size_fills"] = old[r["id"]]["book_size_fills"]
        return []
    first = _entry_dates(log)
    by_tkr: dict[str, list] = {}
    for r in rows:
        by_tkr.setdefault(r.get("ticker"), []).append(r)
    fills: dict[str, list] = {}
    report = []
    for f0 in book_fills(log):
        d, t = f0["date"], f0["ticker"]
        df = ohlcv.get(t)
        heat = 0.0
        for o in f0["open"]:
            odf = ohlcv.get(o["ticker"])
            od = first.get((o["ticker"], round(o["entry"], 4)), d)
            heat += o["shares"] * SZ.r_unit(o["entry"], o["stop"], atr13(odf, od))
        tid = f0["trade_id"]
        row = next((r for r in by_tkr.get(t, []) if str(r.get("entry_date") or "")[:10] == d), None) or \
            next((r for r in by_tkr.get(t, []) for b in (r.get("book_10l") or [])
                  if isinstance(b, dict) and b.get("trade_id") == tid), None)
        if df is None:
            report.append({"trade_id": tid, "date": d, "skipped": "no price data"})
            continue
        band, bsrc = band_at(bands, t, row.get("issued_date") if row else d)
        out = SZ.size({"entry": f0["entry"], "stop": f0["stop"], "atr13": atr13(df, d)},
                      {"equity": f0["equity"], "open_risk_inr": heat},
                      {"price": f0["entry"], "median_traded_value_20": median_traded_value(df, d),
                       "circuit_band": band})
        g = out["gap_stress"]
        f = {"trade_id": tid, "date": d, "shares": out["shares"], "inr": round(out["inr"], 2),
             "risk_inr": round(out["risk_inr"], 2), "binding_cap": out["binding_cap"],
             "equity_inr": round(f0["equity"], 2), "open_heat_pct": round(100 * heat / f0["equity"], 3),
             "n_open": len(f0["open"]), "actual_shares": round(f0["shares"], 4),
             "actual_risk_inr": round(f0["shares"] * SZ.r_unit(f0["entry"], f0["stop"], atr13(df, d)), 2),
             "gap3x_x_budget": _x(g["gap3x_loss_x_budget"]), "circuit_x_budget": _x(g["circuit_loss_x_budget"]),
             "band_pct": round(g["circuit_band"] * 100, 2), "band_source": bsrc}
        report.append(dict(f, joined_call=row["id"] if row else None))
        if row is not None:
            fills.setdefault(row["id"], []).append(f)
    for r in rows:
        if r["id"] in fills:
            r["book_size_fills"] = fills[r["id"]]
    return report


def apply_shadow_sizing(rows: list[dict], ohlcv: dict | None, prior: list[dict] | None = None,
                        bands: dict | None = None, book_log: pd.DataFrame | None = None) -> dict:
    """Adds SHADOW_FIELDS to every row in place; returns {standalone: [...], book: [...]}. A row whose name the price
    data no longer carries keeps the prior record's fields. Only standalone_size_* / book_size_* keys are written."""
    old = {r["id"]: r for r in prior or []}
    ohlcv = ohlcv or {}
    rep = {"standalone": _standalone(rows, ohlcv, bands, old), "book": _book(rows, book_log, ohlcv, bands, old)}
    for r in rows:                                            # every row carries the keys
        for k in SHADOW_FIELDS:
            r.setdefault(k, None)
    return rep
