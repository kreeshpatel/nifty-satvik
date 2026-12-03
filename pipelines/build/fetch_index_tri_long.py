"""Fetch long daily TRI histories (2005-04-01 to today) from niftyindices.com for the RP-02/RP-03 index set, and each
index's factsheet (for its base and launch dates). DATA ONLY: computes no return, no signal.

Writes diagnostics/research/benchmarks/tri/long/<slug>.csv (date,tri) and .cache/rp02_raw/factsheets/<slug>.pdf.
The endpoint is the one pipelines/lifecycle/update_records.update_tri already uses, called one calendar year at a time.

    python pipelines/build/fetch_index_tri_long.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "long"
FS = ROOT / ".cache" / "rp02_raw" / "factsheets"
INDICES = {  # slug: (API name, factsheet file)
    "midcap150_momentum50": ("NIFTY MIDCAP150 MOMENTUM 50", "Factsheet_NiftyMidcap150Momentum50.pdf"),
    "midcap150_quality50": ("NIFTY MIDCAP150 QUALITY 50", "Factsheet_NIFTYMidcap150_Quality50.pdf"),
    "low_volatility50": ("NIFTY LOW VOLATILITY 50", "Factsheet_nifty_Low_Volatility50.pdf"),
    "alpha_low_volatility30": ("NIFTY ALPHA LOW-VOLATILITY 30", "Factsheet_NIFTY_Alpha_Low-Volatility_30.pdf"),
    "quality_low_volatility30": ("NIFTY QUALITY LOW-VOLATILITY 30", "Factsheet_NIFTY_Quality_Low-Volatility_30.pdf"),
    "alpha_quality_low_volatility30": ("NIFTY ALPHA QUALITY LOW-VOLATILITY 30", "Factsheet_NIFTY_Alpha_Quality_Low-Volatility_30.pdf"),
    "midcap150": ("NIFTY MIDCAP 150", "ind_Nifty_Midcap_150.pdf"),
    "nifty500": ("NIFTY 500", "ind_nifty_500.pdf"),            # RP-02b (2026-12-02)
    "nifty50": ("NIFTY 50", "ind_nifty50.pdf"),
}
H = {"User-Agent": "Mozilla/5.0 (research script)", "Accept": "application/json, text/javascript, */*; q=0.01",
     "Content-Type": "application/json; charset=utf-8", "X-Requested-With": "XMLHttpRequest",
     "Origin": "https://www.niftyindices.com", "Referer": "https://www.niftyindices.com/reports/historical-data"}


def fetch(ses: requests.Session, name: str, start: str = "2005-04-01") -> pd.Series:
    out = {}
    today = pd.Timestamp.today().normalize()
    a = pd.Timestamp(start)
    while a <= today:
        b = min(pd.Timestamp(year=a.year, month=12, day=31), today)
        ci = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (
            name, a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y"), name)
        for _ in range(3):
            try:
                r = ses.post("https://www.niftyindices.com/BackPage/getTotalReturnIndexString", headers=H,
                             data=json.dumps({"cinfo": ci}), timeout=90)
                rows = json.loads(r.text)
                break
            except Exception:                                   # noqa: BLE001 — retry a flaky public endpoint
                time.sleep(3)
        else:
            raise SystemExit(f"{name} {a.date()}..{b.date()}: endpoint failed 3 times")
        for x in rows:
            out[pd.to_datetime(x["Date"], format="%d %b %Y")] = float(x["TotalReturnsIndex"])
        a = b + pd.Timedelta(days=1)
        time.sleep(0.5)
    return pd.Series(out).sort_index()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    FS.mkdir(parents=True, exist_ok=True)
    ses = requests.Session()
    ses.get("https://www.niftyindices.com/reports/historical-data", headers=H, timeout=30)
    only = set(__import__('sys').argv[1:])
    for slug, (name, fs) in INDICES.items():
        if only and slug not in only:
            continue
        s = fetch(ses, name)
        pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "tri": s.values}).to_csv(OUT / f"{slug}.csv", index=False)
        print(slug, len(s), s.index.min().date(), s.index.max().date(), flush=True)
        r = requests.get(f"https://www.niftyindices.com/Factsheet/{fs}", headers={"User-Agent": H["User-Agent"]}, timeout=60)
        if r.ok and r.content[:4] == b"%PDF":
            (FS / f"{slug}.pdf").write_bytes(r.content)
        else:
            print("  factsheet not found:", fs, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
