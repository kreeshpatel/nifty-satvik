"""Daily NSE bhavcopy from the archive host: the exchange's own prices, for checking the vendor feed.

Sources (nsearchives.nseindia.com), per trading day D:
- ``full``:   /products/content/sec_bhavdata_full_DDMMYYYY.csv  (served from 2019-H2 on): symbol, series,
              prev_close, open, high, low, close, volume, delivery qty and %.
- ``legacy``: /content/historical/EQUITIES/YYYY/MON/cmDDMONYYYYbhav.csv.zip (prev_close, OHLC, close, volume)
              joined to /archives/equities/mto/MTO_DDMMYYYY.DAT (delivery qty and %). Used only on days the
              full file is not served.

Storage:
- raw files are cached under ``.cache/bhavcopy/raw/`` (gitignored; raw exchange files are never committed);
- parsed rows go to ``data/bhavcopy.parquet`` (gitignored), APPEND-ONLY: a date already stored is never
  rewritten (``append`` refuses it), and ``data/bhavcopy_days.json`` records every weekday tried and its result.

Politeness: at most 2 requests/second to the archive host, exponential backoff on 403/429/5xx, and a source
stops for the run if 403s persist for 10 minutes (``SourceBlocked``), which the caller reports.

    python -m nq.data.bhavcopy --from 2019-01-01 --to 2026-11-27
"""
from __future__ import annotations

import argparse
import io
import json
import time
import zipfile
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / ".cache" / "bhavcopy" / "raw"
STORE = ROOT / "data" / "bhavcopy.parquet"
DAYS = ROOT / "data" / "bhavcopy_days.json"
HOST = "https://nsearchives.nseindia.com"
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
       "Referer": "https://www.nseindia.com/", "Accept": "*/*"}
MIN_INTERVAL_S = 0.5          # <= 2 requests / second
BLOCK_AFTER_S = 600           # 403s persisting this long stop the source
COLS = ["date", "symbol", "series", "prev_close", "open", "high", "low", "close", "volume", "deliv_qty",
        "deliv_pct", "source"]


class SourceBlocked(RuntimeError):
    """403s persisted for BLOCK_AFTER_S seconds: stop this source for the run and say so."""


class _Polite:
    def __init__(self, session=None):
        import requests
        self.s = session or requests.Session()
        self.last = 0.0
        self.first_403: float | None = None

    def get(self, url: str) -> tuple[int, bytes]:
        for attempt in range(5):
            wait = MIN_INTERVAL_S - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            try:
                r = self.s.get(url, headers=HDR, timeout=40)
                code, body = r.status_code, r.content
            except Exception:  # noqa: BLE001 - network error: back off and retry
                code, body = 599, b""
            if code == 403:
                self.first_403 = self.first_403 or time.time()
                if time.time() - self.first_403 > BLOCK_AFTER_S:
                    raise SourceBlocked(f"403 for more than {BLOCK_AFTER_S}s at {url}")
            elif code < 500 and code != 429:
                self.first_403 = None
                return code, body
            time.sleep(2 ** (attempt + 1))
        return code, body


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype(str).str.strip().replace({"-": None, "": None}), errors="coerce")


def parse_full(raw: bytes, d: date) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), skipinitialspace=True, dtype=str)
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame({"date": pd.to_datetime(df["DATE1"].str.strip(), format="%d-%b-%Y"),
                        "symbol": df["SYMBOL"].str.strip(), "series": df["SERIES"].str.strip(),
                        "prev_close": _num(df["PREV_CLOSE"]), "open": _num(df["OPEN_PRICE"]), "high": _num(df["HIGH_PRICE"]),
                        "low": _num(df["LOW_PRICE"]), "close": _num(df["CLOSE_PRICE"]), "volume": _num(df["TTL_TRD_QNTY"]),
                        "deliv_qty": _num(df["DELIV_QTY"]), "deliv_pct": _num(df["DELIV_PER"]), "source": "full"})
    return out[COLS]


def parse_legacy(cm_zip: bytes, mto: bytes | None, d: date) -> pd.DataFrame:
    z = zipfile.ZipFile(io.BytesIO(cm_zip))
    df = pd.read_csv(io.BytesIO(z.read(z.namelist()[0])), dtype=str)
    df.columns = [c.strip() for c in df.columns]
    out = pd.DataFrame({"date": pd.to_datetime(df["TIMESTAMP"].str.strip(), format="%d-%b-%Y"),
                        "symbol": df["SYMBOL"].str.strip(), "series": df["SERIES"].str.strip(),
                        "prev_close": _num(df["PREVCLOSE"]), "open": _num(df["OPEN"]), "high": _num(df["HIGH"]),
                        "low": _num(df["LOW"]), "close": _num(df["CLOSE"]), "volume": _num(df["TOTTRDQTY"]),
                        "deliv_qty": float("nan"), "deliv_pct": float("nan"), "source": "legacy"})
    if mto:
        rows = []
        for line in mto.decode("latin-1").splitlines():
            p = [x.strip() for x in line.split(",")]
            if len(p) >= 7 and p[0] == "20":
                rows.append((p[2], p[3], pd.to_numeric(p[5], errors="coerce"), pd.to_numeric(p[6], errors="coerce")))
        if rows:
            m = pd.DataFrame(rows, columns=["symbol", "series", "dq", "dp"])
            out = out.merge(m, on=["symbol", "series"], how="left")
            out["deliv_qty"], out["deliv_pct"] = out.pop("dq"), out.pop("dp")
    return out[COLS]


def urls(d: date) -> dict[str, str]:
    mon = d.strftime("%b").upper()
    return {"full": f"{HOST}/products/content/sec_bhavdata_full_{d:%d%m%Y}.csv",
            "cm": f"{HOST}/content/historical/EQUITIES/{d:%Y}/{mon}/cm{d:%d}{mon}{d:%Y}bhav.csv.zip",
            "mto": f"{HOST}/archives/equities/mto/MTO_{d:%d%m%Y}.DAT"}


def _cached(p: _Polite, url: str, name: str) -> tuple[int, bytes]:
    f = RAW / name
    if f.exists():
        return 200, f.read_bytes()
    code, body = p.get(url)
    if code == 200 and body:
        RAW.mkdir(parents=True, exist_ok=True)
        f.write_bytes(body)
    return code, body


def _dated(kind: str, df: pd.DataFrame, d: date) -> tuple[str, pd.DataFrame | None]:
    """The archive serves a COPY of the previous session's file on some holidays (2026-11-24 carried 23-Nov's
    DATE1). Rows are dated from the file itself; a file whose own date is not the requested day is a stale copy."""
    ds = set(df["date"].dt.date)
    if ds != {d}:
        return f"stale_copy_of_{min(ds)}" if ds else "empty", None
    return kind, df


def fetch_day(p: _Polite, d: date) -> tuple[str, pd.DataFrame | None]:
    """('full'|'legacy'|'no_file'|'stale_copy_of_...', rows). No file on either path = holiday or not served."""
    u = urls(d)
    code, body = _cached(p, u["full"], f"full_{d:%Y%m%d}.csv")
    if code == 200 and body[:6] == b"SYMBOL":
        return _dated("full", parse_full(body, d), d)
    code, cm = _cached(p, u["cm"], f"cm_{d:%Y%m%d}.zip")
    if code == 200 and cm[:2] == b"PK":
        mc, mto = _cached(p, u["mto"], f"mto_{d:%Y%m%d}.DAT")
        return _dated("legacy", parse_legacy(cm, mto if mc == 200 else None, d), d)
    return "no_file", None


def load(path: Path = STORE) -> pd.DataFrame:
    return pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=COLS)


def append(new: pd.DataFrame, path: Path = STORE) -> int:
    """Append rows for dates not yet stored. A stored date is never rewritten (append-only)."""
    if new is None or new.empty:
        return 0
    old = load(path)
    have = set(pd.to_datetime(old["date"]).dt.normalize()) if len(old) else set()
    clash = set(pd.to_datetime(new["date"]).dt.normalize()) & have
    if clash:
        raise ValueError(f"append-only: {len(clash)} date(s) already stored, e.g. {min(clash).date()}")
    out = pd.concat([old, new[COLS]], ignore_index=True) if len(old) else new[COLS].reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(path, index=False)
    return len(new)


def backfill(start: str, end: str, session=None) -> dict:
    days = json.loads(DAYS.read_text()) if DAYS.exists() else {}
    have = set(pd.to_datetime(load()["date"]).dt.strftime("%Y-%m-%d")) if STORE.exists() else set()
    p, batch, n = _Polite(session), [], {"full": 0, "legacy": 0, "no_file": 0, "skipped": 0}
    blocked = None
    for ts in pd.bdate_range(start, end):
        k = ts.strftime("%Y-%m-%d")
        if k in have or days.get(k, "").startswith(("no_file", "stale_copy")):
            n["skipped"] += 1
            continue
        try:
            kind, df = fetch_day(p, ts.date())
        except SourceBlocked as e:
            blocked = str(e)
            break
        # A missing file for a recent day may just not be published yet: remember "no_file" only for days at
        # least 3 calendar days old, so a re-run fetches it later (the 2026-11-30 TECHM ex-date was nearly
        # skipped for good by a run made the day before).
        if kind == "no_file" and ts >= pd.Timestamp.today().normalize() - pd.Timedelta(days=3):
            continue
        days[k] = kind
        n[kind if kind in n else "stale_or_empty"] = n.get(kind if kind in n else "stale_or_empty", 0) + 1
        if df is not None:
            batch.append(df)
        if len(batch) >= 50:
            append(pd.concat(batch, ignore_index=True))
            batch = []
            DAYS.write_text(json.dumps(days, indent=0, sort_keys=True))
    if batch:
        append(pd.concat(batch, ignore_index=True))
    DAYS.parent.mkdir(parents=True, exist_ok=True)
    DAYS.write_text(json.dumps(days, indent=0, sort_keys=True))
    return {**n, "blocked": blocked, "finished_at": datetime.now().isoformat(timespec="seconds")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2019-01-01")
    ap.add_argument("--to", dest="end", default=str(date.today()))
    print(json.dumps(backfill(ap.parse_args().start, ap.parse_args().end), indent=1))
