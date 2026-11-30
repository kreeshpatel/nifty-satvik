"""Reachability probe for the corporate-action engine's sources, run from GitHub Actions (owner request 2026-11-29).

Prints one line per source: name, HTTP status (or exception class), bytes, and a non-sensitive content check.
No secrets are read or printed. Polite: one request per source, 1.5 s apart.

    python scripts/ca_reachability_probe.py
"""
from __future__ import annotations

import json
import time

import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept": "application/json, text/plain, */*"}


def probe(name, url, headers=None, check=lambda r: ""):
    try:
        r = requests.get(url, headers={**UA, **(headers or {})}, timeout=40)
        print(f"{name}: HTTP {r.status_code} bytes={len(r.content)} {check(r) if r.status_code == 200 else ''}", flush=True)
        return r.status_code
    except Exception as exc:  # noqa: BLE001
        print(f"{name}: {type(exc).__name__}: {exc}", flush=True)
        return None
    finally:
        time.sleep(1.5)


out = {}
out["nse_listing_api"] = probe(
    "(a) NSE corporate-actions listing API",
    "https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date=01-11-2026&to_date=31-12-2026",
    {"Referer": "https://www.nseindia.com/companies-listing/corporate-filings-actions"},
    lambda r: f"rows={len(r.json())} techm_bonus={any(x.get('symbol') == 'TECHM' and 'onus' in x.get('subject', '') for x in r.json())}")
out["nse_archive_bhavcopy"] = probe(
    "(b) NSE archive-host bhavcopy (sec_bhavdata_full 27-11-2026)",
    "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_27112026.csv",
    {"Referer": "https://www.nseindia.com/", "Accept": "*/*"}, lambda r: f"header_ok={r.content[:6] == b'SYMBOL'}")
out["nse_archive_pr_zip"] = probe(
    "(b2) NSE archive-host PR zip with the bc corporate-action file (27-11-2026)",
    "https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR271126.zip",
    {"Referer": "https://www.nseindia.com/", "Accept": "*/*"}, lambda r: f"zip={r.content[:2] == b'PK'}")
out["vendor_ca_feed_chart"] = probe(
    "(c) vendor corporate-action feed (Yahoo chart events=split, TECHM.NS)",
    "https://query2.finance.yahoo.com/v8/finance/chart/TECHM.NS?range=2y&interval=1d&events=split%7Cdiv",
    None, lambda r: f"split_events={len(((r.json().get('chart', {}).get('result') or [{}])[0].get('events') or {}).get('splits') or {})}")
try:
    import yfinance as yf
    s = yf.Ticker("VGL.NS").splits
    print(f"(c2) vendor CA feed via yfinance Ticker.splits (VGL.NS): ok rows={len(s)} last={s.tail(1).to_dict()}", flush=True)
    out["vendor_ca_feed_yfinance"] = "ok"
except Exception as exc:  # noqa: BLE001
    print(f"(c2) vendor CA feed via yfinance: {type(exc).__name__}: {exc}", flush=True)
    out["vendor_ca_feed_yfinance"] = type(exc).__name__
print("SUMMARY " + json.dumps(out), flush=True)
