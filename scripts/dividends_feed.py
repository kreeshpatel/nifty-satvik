"""Weekly top-up of data/dividends_post_harvest.csv from the NSE corporate-actions listing (owner 2026-11-29).

Replaces the manual refresh: the cron calls `refresh()` before the issued-calls record reads the file. DISPLAY
ONLY — the engine never reads it (total return per issued call; the corporate-action engine stays in shadow).
Append-only: a (symbol, ex_date) already in the file is never rewritten; a failure (NSE refusing the request)
leaves the file as it was and returns a reason.

Source: GET https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date=..&to_date=..
(nq/data/genuine_move.fetch_listing). Scope: the given symbols, series EQ, subjects containing "Dividend";
`amount` = rupees per share, summed when one record carries several (e.g. "Final Dividend - Rs 5 / Special
Dividend - Rs 2").
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "data" / "dividends_post_harvest.csv"
_AMT = re.compile(r"(?:Rs\.?|Re\.?|INR|₹)\s*([0-9]+(?:\.[0-9]+)?)", re.I)


def parse_rows(listing: list[dict], symbols: set[str]) -> list[dict]:
    out = []
    for x in listing or []:
        subj, sym = str(x.get("subject") or ""), str(x.get("symbol") or "").strip()
        if sym not in symbols or "dividend" not in subj.lower() or str(x.get("series") or "EQ") != "EQ":
            continue
        amts = [float(a) for a in _AMT.findall(subj)]
        ex = str(x.get("exDate") or "")
        if not amts or not ex or ex == "-":
            continue
        import pandas as pd
        out.append({"symbol": sym, "ex_date": pd.to_datetime(ex, format="%d-%b-%Y").strftime("%Y-%m-%d"),
                    "amount": round(sum(amts), 4), "subject": subj, "record_date": x.get("recDate") or "",
                    "source": None})
    return out


def refresh(symbols: set[str], start: str, end: str, path: Path = FILE, listing_fn=None, retrieved: str = "") -> dict:
    """Append new dividend rows for `symbols` with ex-dates in [start, end]. Never raises."""
    try:
        import csv
        if listing_fn is None:
            from nq.data.genuine_move import fetch_listing as listing_fn
        listing = listing_fn(start, end)
        if listing is None:
            return {"appended": 0, "unavailable": "NSE corporate-actions listing unreachable"}
        have = set()
        if Path(path).exists():
            for ln in Path(path).read_text(encoding="utf-8").splitlines():
                if ln and not ln.startswith("#") and not ln.startswith("symbol,"):
                    p = ln.split(",")
                    have.add((p[0], p[1]))
        new = [r for r in parse_rows(listing, set(symbols)) if (r["symbol"], r["ex_date"]) not in have]
        seen, uniq = set(), []
        for r in new:                       # one listing can repeat a record; keep the first
            if (r["symbol"], r["ex_date"]) not in seen:
                seen.add((r["symbol"], r["ex_date"])); uniq.append(r)
        if uniq:
            with open(path, "a", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                for r in uniq:
                    w.writerow([r["symbol"], r["ex_date"], r["amount"], r["subject"], r["record_date"],
                                f"NSE corporates-corporateActions {retrieved}".strip()])
        return {"appended": len(uniq), "unavailable": None}
    except Exception as exc:  # noqa: BLE001 - a dividend gap must not stop a record
        return {"appended": 0, "unavailable": f"{type(exc).__name__}: {exc}"}
