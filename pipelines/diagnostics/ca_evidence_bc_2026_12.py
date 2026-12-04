"""Record-date evidence for the 15 corporate actions of owner item D (2026-12-04), from the exchange's daily PR zip
(bcDDMMYYYY.csv) on the archive host. Reads each session's zip from 20 business days before the ex-date to the
ex-date, in memory, at <= 2 requests/s (nq.data.bhavcopy._Polite), and keeps only the rows for the event's symbol.
Writes diagnostics/research/2026-12_ca_factor_register/bc_evidence.csv (symbol, ex_date, purpose, file name):
derived records only; no zip or raw file is written.
"""
from __future__ import annotations
import io, sys, zipfile
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from nq.data import bhavcopy as BC  # noqa: E402

EVENTS = [("BORORENEW", "2020-03-06"), ("BRIGADE", "2020-03-23"), ("HAL", "2020-03-23"), ("ONGC", "2020-03-23"),
          ("CONCOR", "2019-02-04"), ("HERITGFOOD", "2023-01-20"), ("IIFL", "2019-05-30"), ("PNBHOUSING", "2023-04-05"),
          ("RITES", "2019-08-08"), ("SIEMENS", "2025-04-07"), ("SONATSOFTW", "2022-09-08"),
          ("PEL", "2022-08-30"), ("NIITLTD", "2023-06-08"), ("GFLLIMITED", "2019-08-06"), ("SUVEN", "2020-01-21")]
OUT = ROOT / "diagnostics" / "research" / "2026-12_ca_factor_register" / "bc_evidence.csv"


def main():
    pol = BC._Polite(None)
    want: dict[pd.Timestamp, set] = {}
    for s, d in EVENTS:
        for ts in pd.bdate_range(pd.Timestamp(d) - pd.tseries.offsets.BDay(20), pd.Timestamp(d)):
            want.setdefault(ts, set()).add(s)
    rows, got, tried = [], 0, 0
    for ts in sorted(want):
        tried += 1
        try:
            code, body = pol.get(f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip")
        except BC.SourceBlocked as exc:
            print("blocked", exc); break
        if code != 200 or body[:2] != b"PK":
            continue
        got += 1
        z = zipfile.ZipFile(io.BytesIO(body))
        for n in z.namelist():
            base = n.split("/")[-1]
            if base.lower().startswith("bc"):
                df = pd.read_csv(io.BytesIO(z.read(n)), dtype=str)
                df.columns = [c.strip() for c in df.columns]
                for r in df.itertuples(index=False):
                    sym = str(getattr(r, "SYMBOL", "")).strip()
                    if sym in want[ts]:
                        rows.append({"symbol": sym, "series": str(getattr(r, "SERIES", "")).strip(),
                                     "ex_date": str(getattr(r, "EX_DT", "")).strip(),
                                     "record_date": str(getattr(r, "RECORD_DT", getattr(r, "BC_STRT_DT", ""))).strip(),
                                     "purpose": str(getattr(r, "PURPOSE", "")).strip(), "file": base})
    out = pd.DataFrame(rows).drop_duplicates(["symbol", "ex_date", "purpose"]) if rows else pd.DataFrame()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"{got}/{tried} zips read; {len(out)} evidence rows")
    print(out.to_string() if len(out) else "")


if __name__ == "__main__":
    main()
