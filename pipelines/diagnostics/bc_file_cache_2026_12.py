"""Fill the local (git-ignored) cache of the exchange's daily PR zips and extract every bcDDMMYYYY.csv row, for the
two-source corporate-action release measurement (owner item F, 2026-12-04).

Polite: nq.data.bhavcopy._Polite (MIN_INTERVAL_S between requests, back-off, SourceBlocked on a persistent 403).
Zips go to .cache/bhavcopy/raw (ignored by git); the extracted table is written OUTSIDE the repo (argv[1]), because
it is raw exchange data and is never committed.
Usage: python pipelines/diagnostics/bc_file_cache_2026_12.py OUT.csv [START] [END]
"""
import io
import sys
import zipfile

import pandas as pd

from nq.data import bhavcopy as BC
from nq.data import ca_release as R


parse_bc = R.parse_bc          # the library parser (nq/data/ca_release.py); kept as a name for callers


def main(out, start="2018-12-01", end=None):
    end = end or pd.Timestamp.today().normalize()
    pol, rows, got, miss = BC._Polite(), [], 0, 0
    days = pd.bdate_range(start, end)
    for i, ts in enumerate(days):
        try:
            code, body = BC._cached(pol, f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip", f"pr_{ts:%Y%m%d}.zip")
        except BC.SourceBlocked as e:
            print(f"BLOCKED at {ts.date()}: {e}", flush=True)
            break
        except Exception as e:  # noqa: BLE001 - one bad day must not lose the run; the day counts as missing
            print(f"ERROR at {ts.date()}: {type(e).__name__}: {e}", flush=True)
            miss += 1
            continue
        if code != 200 or body[:2] != b"PK":
            miss += 1
            continue
        got += 1
        try:
            z = zipfile.ZipFile(io.BytesIO(body))
        except zipfile.BadZipFile:
            print(f"BAD ZIP at {ts.date()}", flush=True)
            miss += 1
            continue
        name = next((n for n in z.namelist() if n.lower().startswith("bc")), None)
        if name:
            part = parse_bc(z.read(name))
            part["file_date"] = ts.date().isoformat()
            rows.append(part)
        if i % 100 == 0:
            print(f"{ts.date()} {got} read / {miss} missing", flush=True)
    t = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    t.to_csv(out, index=False)
    print(f"DONE {got} zips read, {miss} missing, {len(t)} bc rows -> {out}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
