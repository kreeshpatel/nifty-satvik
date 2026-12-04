"""Circuit-lock flags from exchange prices (IDEA-33 measurement, 2026-12). Library for diag_circuit_lock_2026_12.py.

Method: diagnostics/research/2026-12_circuit_lock/METHOD.md §1 (committed before any outcome).

  FULL lock  : high == low == close (to the tick) and close/prev_close - 1 within 0.1pp of -b (lower) or +b (upper),
               b in {2, 5, 10, 20}%.
  OPEN lock  : open == low (lower) / open == high (upper) and open/prev_close - 1 within 0.1pp of the band (the live
               upper-lock refusal rule, nq/data/surveillance.py:207-211, with the band inferred from the price ratio).

Sources: data/bhavcopy.parquet 2019-01-01.. (EQ/BE/BZ); the NSE PR zips' PdDDMMYY.csv for 2017-2018 (0001 only).
Raw prices only; nothing here touches an engine. Keys are engine tickers: bhavcopy symbols as-is plus the
data/delisted_alias_map.json renames (old -> new while the old symbol was in force).
"""
from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(os.environ.get("NQ_ROOT") or Path(__file__).resolve().parents[2])
BHAV = ROOT / "data" / "bhavcopy.parquet"
BANDS = ROOT / "data" / "nse_bands"
PR_DIR = Path(os.environ.get("NQ_PR_DIR") or (ROOT / ".cache" / "bhavcopy" / "raw"))
BANDS_PCT = (0.02, 0.05, 0.10, 0.20)
TOL = 0.001            # 0.1 percentage point
TICK = 0.005           # prices equal to the tick (NSE tick 0.05; floats carry 2 dp)
SER_RANK = {"EQ": 0, "BE": 1, "BZ": 2}


def _near_band(x: np.ndarray, sign: int) -> tuple[np.ndarray, np.ndarray]:
    """(hit, band) - hit where x is within TOL of sign*b for some b; band = that b (nan elsewhere)."""
    d = np.stack([np.abs(x - sign * b) for b in BANDS_PCT])
    k = np.nanargmin(np.where(np.isnan(d), np.inf, d), axis=0)
    best = d[k, np.arange(len(x))]
    hit = best <= TOL
    return hit, np.where(hit, np.asarray(BANDS_PCT)[k], np.nan)


def _pr_prices(lo: str, hi: str) -> pd.DataFrame:
    rows = []
    for d in pd.bdate_range(lo, hi):
        f = PR_DIR / f"pr_{d:%Y%m%d}.zip"
        if not f.exists():
            continue
        with zipfile.ZipFile(f) as z:
            nm = [n for n in z.namelist() if n.lower().startswith("pd") and n.lower().endswith(".csv")]
            if not nm:
                continue
            x = pd.read_csv(io.BytesIO(z.read(nm[0])), dtype=str, encoding="latin-1")
        x.columns = [c.strip() for c in x.columns]
        x = x.apply(lambda s: s.str.strip())
        x = x[x["SERIES"].isin(SER_RANK)]
        rows.append(pd.DataFrame({"date": d, "symbol": x["SYMBOL"], "series": x["SERIES"],
                                  "prev_close": pd.to_numeric(x["PREV_CL_PR"], errors="coerce"),
                                  "open": pd.to_numeric(x["OPEN_PRICE"], errors="coerce"),
                                  "high": pd.to_numeric(x["HIGH_PRICE"], errors="coerce"),
                                  "low": pd.to_numeric(x["LOW_PRICE"], errors="coerce"),
                                  "close": pd.to_numeric(x["CLOSE_PRICE"], errors="coerce"),
                                  "volume": pd.to_numeric(x["NET_TRDQTY"], errors="coerce")}))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def raw_prices(lo: str = "2019-01-01", hi: str = "2026-12-31", pr_from: str | None = None,
               pr_to: str = "2018-12-31") -> pd.DataFrame:
    """One row per (date, symbol): EQ first, then BE, then BZ. PR-zip prices for [pr_from, pr_to] when given."""
    b = pd.read_parquet(BHAV, columns=["date", "symbol", "series", "prev_close", "open", "high", "low", "close",
                                       "volume"])
    b = b[b["series"].isin(SER_RANK) & (b["date"] >= pd.Timestamp(lo)) & (b["date"] <= pd.Timestamp(hi))]
    b["source"] = "bhavcopy"
    if pr_from:
        p = _pr_prices(pr_from, pr_to)
        p["source"] = "pr_zip"
        b = pd.concat([p, b], ignore_index=True)
    b["date"] = pd.to_datetime(b["date"]).dt.normalize()
    b["_r"] = b["series"].map(SER_RANK)
    b = b.sort_values(["date", "symbol", "_r"]).drop_duplicates(["date", "symbol"], keep="first")
    return b.drop(columns="_r").reset_index(drop=True)


def flag(b: pd.DataFrame) -> pd.DataFrame:
    """Add l_full, u_full, l_open, u_open and the inferred band to raw price rows."""
    pc, o, h, l, c = (b[k].to_numpy(float) for k in ("prev_close", "open", "high", "low", "close"))
    ok = pc > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(ok, c / pc - 1, np.nan)
        ro = np.where(ok, o / pc - 1, np.nan)
    flat = (np.abs(h - l) < TICK) & (np.abs(c - h) < TICK)
    lh, lb = _near_band(r, -1)
    uh, ub = _near_band(r, +1)
    loh, lob = _near_band(ro, -1)
    uoh, uob = _near_band(ro, +1)
    out = b.copy()
    out["l_full"] = flat & lh & ok
    out["u_full"] = flat & uh & ok
    out["l_open"] = (np.abs(o - l) < TICK) & loh & ok
    out["u_open"] = (np.abs(o - h) < TICK) & uoh & ok
    out["band"] = np.where(out["l_full"] | out["u_full"], np.where(out["l_full"], lb, ub),
                           np.where(out["l_open"], lob, np.where(out["u_open"], uob, np.nan)))
    return out


def alias_to_ticker(sym: pd.Series, date: pd.Series) -> pd.Series:
    al = json.loads((ROOT / "data" / "delisted_alias_map.json").read_text(encoding="utf-8"))["aliases"]
    out = sym.copy()
    for old, v in al.items():
        m = (sym == old)
        if v.get("valid_until"):
            m &= date <= pd.Timestamp(v["valid_until"])
        out[m] = v["to"]
    return out


def lock_table(lo="2019-01-01", hi="2026-12-31", pr_from=None) -> pd.DataFrame:
    """Sparse table of every (ticker, date) with any lock flag, plus the source and the raw bar."""
    f = flag(raw_prices(lo, hi, pr_from))
    f = f[f[["l_full", "u_full", "l_open", "u_open"]].any(axis=1)].copy()
    f["tkr"] = alias_to_ticker(f["symbol"], f["date"])
    return f.reset_index(drop=True)


class Locks:
    """Fast lookups: Locks.has(kind, ticker, date) for kind in l_full / u_full / l_open / u_open / bh_low."""

    def __init__(self, table: pd.DataFrame, band_hitters_low: bool = True):
        self.s = {k: set(zip(table.loc[table[k], "tkr"], table.loc[table[k], "date"]))
                  for k in ("l_full", "u_full", "l_open", "u_open")}
        self.s["bh_low"] = set()
        if band_hitters_low and (BANDS / "band_hitters.parquet").exists():
            h = pd.read_parquet(BANDS / "band_hitters.parquet")
            h = h[h["side"] == "L"]
            d = pd.to_datetime(h["date"]).dt.normalize()
            self.s["bh_low"] = set(zip(alias_to_ticker(h["symbol"], d), d))

    def has(self, kind: str, t: str, d) -> bool:
        return (t, pd.Timestamp(d).normalize()) in self.s[kind]


def validate(table: pd.DataFrame, lo="2019-01-01", hi="2026-12-01") -> dict:
    """Share of price-based flags that NSE's own band-hitter list carries on the same side; band agreement."""
    h = pd.read_parquet(BANDS / "band_hitters.parquet")
    h["date"] = pd.to_datetime(h["date"]).dt.normalize()
    H = {s: set(zip(g["symbol"], g["date"])) for s, g in h.groupby("side")}
    t = table[(table["date"] >= pd.Timestamp(lo)) & (table["date"] <= pd.Timestamp(hi))]
    sl = pd.read_parquet(BANDS / "sec_list_bands.parquet")
    sl["date"] = pd.to_datetime(sl["date"]).dt.normalize()
    sl = sl.drop_duplicates(["date", "symbol"]).set_index(["date", "symbol"])["band_pct"]
    out = {"window": [lo, hi]}
    for k, side in (("l_full", "L"), ("u_full", "H"), ("l_open", "L"), ("u_open", "H")):
        x = t[t[k]]
        on_all = np.array([(s, d) in H.get(side, set()) for s, d in zip(x["symbol"], x["date"])], dtype=bool)
        out[k + "_by_series"] = {s: {"flags": int((x["series"] == s).sum()),
                                     "share_on_list": round(float(on_all[(x["series"] == s).to_numpy()].mean()), 4)
                                     if (x["series"] == s).any() else None} for s in SER_RANK}
        out[k + "_by_year_EQ"] = {int(y): round(float(on_all[((x["series"] == "EQ") & (x["date"].dt.year == y))
                                                              .to_numpy()].mean()), 4)
                                  for y in sorted(x["date"].dt.year.unique())
                                  if ((x["series"] == "EQ") & (x["date"].dt.year == y)).any()}
        on = [(s, d) in H.get(side, set()) for s, d in zip(x["symbol"], x["date"])]
        keys = list(zip(x["date"], x["symbol"]))
        nb = sl.reindex(keys).to_numpy(float)
        has = ~np.isnan(nb)
        same = np.isclose(nb[has], x["band"].to_numpy(float)[has] * 100)
        out[k] = {"flags": int(len(x)), "on_nse_list_same_side": int(sum(on)),
                  "share_on_list": round(float(np.mean(on)), 4) if len(x) else None,
                  "with_nse_band": int(has.sum()), "band_agrees": int(same.sum()),
                  "share_band_agrees": round(float(same.mean()), 4) if has.any() else None}
    return out
