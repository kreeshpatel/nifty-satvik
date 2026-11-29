"""GENUINE_MOVE automatic release of the live corporate-action hold (owner decision 2026-11-29, LIVE).

The live engine freezes a HELD position on a session that opens or closes >= 15% below the prior close with no
registered corporate action (run_bhanushali_weekly_rank.CA_HOLD_DROP). Until now the only release was an owner
row in data/corporate_action_reviews.csv. This module releases such a hold automatically when the move is a
genuine price move, by the owner's rule:

    vendor close-to-close move beyond -15%           (the vendor series the engine trades on)
    AND vendor close agrees with the NSE bhavcopy close within 1% on that session
    AND no share-count-changing event (bonus, split, rights, demerger, scheme / amalgamation, consolidation,
        capital reduction) is announced within 10 sessions, per the NSE corporate-actions listing.

Fail-safe: if the bhavcopy for the session or the NSE listing cannot be fetched, nothing is released (the hold
stays and the owner reviews it as before). Every release is appended to results/ca_events.jsonl.

Validation (diagnostics/research/explore/2026-11-29_ca_engine_replay.json, PR #225): over 2019-01..2026-06-24
the rule would have released 3,573 of 5,537 historical hold days, and 0 of them were the corporate action
itself (15 had an event 11-30 sessions away; diagnostics/research/explore/2026-11-29_genuine_move_near_events.json).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "ca_engine.json"
EVENTS = ROOT / "results" / "ca_events.jsonl"
HOLD_DROP = 0.15          # = run_bhanushali_weekly_rank.CA_HOLD_DROP
MOVE = 0.15
AGREE = 0.01
SESSIONS = 10
LISTING = "https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date={a}&to_date={b}"
_SHARE = re.compile(r"bonus|split|splt|sub[\s-]*division|rights|demerger|scheme|arangement|arrangement|amalgamation|"
                    r"consolidation|capital reduction", re.I)


def release_mode(path: Path = CONFIG) -> str:
    """'live' | 'shadow' | 'off' from config/ca_engine.json key genuine_move_release (default shadow)."""
    if not Path(path).exists():
        return "shadow"
    v = json.loads(Path(path).read_text(encoding="utf-8")).get("genuine_move_release", "shadow")
    if v not in ("live", "shadow", "off"):
        raise ValueError(f"genuine_move_release must be live|shadow|off, got {v!r}")
    return v


def hold_candidates(ohlcv: dict, since) -> list[tuple[str, pd.Timestamp, float, float]]:
    """(symbol, session, vendor close, vendor previous close) for every session >= since whose open or close is
    >= HOLD_DROP below the previous close - the sessions the live hold can fire on."""
    out = []
    for sym, df in (ohlcv or {}).items():
        if df is None or len(df) < 2 or "Close" not in df:
            continue
        d = df[["Open", "Close"]].copy() if "Open" in df else df[["Close"]].assign(Open=df["Close"])
        d.index = pd.DatetimeIndex(d.index).tz_localize(None).normalize() if getattr(d.index, "tz", None) \
            else pd.DatetimeIndex(d.index).normalize()
        prev = d["Close"].shift(1)
        hit = d[(d.index >= pd.Timestamp(since)) & ((d[["Open", "Close"]].min(axis=1) / prev) <= 1 - HOLD_DROP)]
        for day, r in hit.iterrows():
            out.append((sym, day, float(r["Close"]), float(prev[day])))
    return out


def share_events_near(listing_rows: list[dict], sym: str, day: pd.Timestamp, sessions: pd.DatetimeIndex) -> list[str]:
    """Share-count-changing announcements for sym within SESSIONS sessions of day (calendar fallback +-15 days)."""
    sess = pd.DatetimeIndex(sessions)
    if day in sess:
        i = sess.get_loc(day)
        lo, hi = sess[max(0, i - SESSIONS)], sess[min(len(sess) - 1, i + SESSIONS)]
    else:
        lo, hi = day - pd.Timedelta(days=15), day + pd.Timedelta(days=15)
    out = []
    for r in listing_rows:
        if str(r.get("symbol", "")).strip() != sym or not _SHARE.search(str(r.get("subject", ""))):
            continue
        ex = pd.to_datetime(r.get("exDate"), format="mixed", dayfirst=True, errors="coerce")
        if pd.notna(ex) and lo <= ex.normalize() <= hi:
            out.append(f"{ex.date()} {str(r['subject']).strip()}")
    return out


def decide_releases(cands, bhav: pd.DataFrame, listing_rows: list[dict] | None, sessions_by_sym: dict) -> list[dict]:
    """One record per candidate: released True/False with the reason. Pure: no I/O."""
    b = bhav[bhav["series"].isin(["EQ", "BE", "BZ"])].drop_duplicates(["symbol", "date"]).set_index(["symbol", "date"])["close"] \
        if bhav is not None and len(bhav) else pd.Series(dtype=float)
    out = []
    for sym, day, vc, vprev in cands:
        rec = {"symbol": sym, "date": str(day.date()), "vendor_close": vc, "vendor_prev_close": vprev,
               "vendor_move": round(vc / vprev - 1, 6) if vprev else None, "released": False}
        xc = b.get((sym, day))
        rec["exchange_close"] = None if xc is None else float(xc)
        if listing_rows is None:
            rec["reason"] = "NSE listing unreachable: not released (fail-safe)"
        elif xc is None:
            rec["reason"] = "no bhavcopy row for the session: not released (fail-safe)"
        elif rec["vendor_move"] is None or rec["vendor_move"] > -MOVE:
            rec["reason"] = "vendor close-to-close move not beyond -15% (an open-only drop): not released"
        elif abs(vc / float(xc) - 1) > AGREE:
            rec["reason"] = f"vendor and exchange closes disagree by {100 * (vc / float(xc) - 1):+.2f}%: not released"
        else:
            near = share_events_near(listing_rows, sym, day, sessions_by_sym.get(sym, pd.DatetimeIndex([])))
            if near:
                rec["reason"] = f"share-count-changing event within {SESSIONS} sessions ({'; '.join(near)}): not released"
            else:
                rec["released"] = True
                rec["reason"] = ("GENUINE_MOVE: vendor fell with the exchange (closes within 1%) and no share-count-"
                                 f"changing event within {SESSIONS} sessions - hold released automatically")
        out.append(rec)
    return out


def append_events(records: list[dict], scan_as_of: str, path: Path = EVENTS) -> int:
    """Append-only, hash-chained; a (symbol, date, scan_as_of) already logged is skipped."""
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []
    have = {(r.get("symbol"), r.get("date"), r.get("scan_as_of"), r.get("rule")) for r in rows}
    prev = rows[-1].get("hash", "") if rows else ""
    new = []
    for r in records:
        payload = {**r, "rule": "GENUINE_MOVE_RELEASE" if r["released"] else "GENUINE_MOVE_NOT_RELEASED",
                   "mode": "live", "scan_as_of": scan_as_of}
        if (payload["symbol"], payload["date"], scan_as_of, payload["rule"]) in have:
            continue
        payload["hash"] = hashlib.sha256((prev + json.dumps(payload, sort_keys=True, default=str)).encode()).hexdigest()
        prev = payload["hash"]
        new.append(payload)
    if new:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            for p in new:
                fh.write(json.dumps(p, sort_keys=True, default=str) + "\n")
    return len(new)


def fetch_listing(start, end, session=None) -> list[dict] | None:
    """NSE corporate-actions listing rows for ex-dates in [start, end]; None if unreachable."""
    import requests
    s = session or requests.Session()
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
           "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-actions",
           "Accept": "application/json, text/plain, */*"}
    try:
        r = s.get(LISTING.format(a=pd.Timestamp(start).strftime("%d-%m-%Y"), b=pd.Timestamp(end).strftime("%d-%m-%Y")),
                  headers=hdr, timeout=40)
        j = r.json() if r.status_code == 200 else None
        return j if isinstance(j, list) else None
    except Exception:  # noqa: BLE001 - unreachable means no release
        return None


def live_releases(ohlcv: dict, since, scan_as_of: str, results_dir: Path, *, fetch_bhav=None, listing_fn=fetch_listing) -> set:
    """{(symbol, 'YYYY-MM-DD')} to add to the engine's reviewed set. Never raises; any failure releases nothing."""
    try:
        cands = hold_candidates(ohlcv, since)
        if not cands:
            return set()
        from nq.data import bhavcopy as BC
        days = sorted({d for _, d, _, _ in cands})
        bhav_parts = []
        pol = BC._Polite()
        for d in days:
            if fetch_bhav is not None:
                part = fetch_bhav(d)
            else:
                kind, part = BC.fetch_day(pol, d.date())
            if part is not None and len(part):
                bhav_parts.append(part)
        bhav = pd.concat(bhav_parts, ignore_index=True) if bhav_parts else pd.DataFrame(columns=["symbol", "series", "date", "close"])
        listing = listing_fn(min(days) - pd.Timedelta(days=20), max(days) + pd.Timedelta(days=20))
        sess = {s: pd.DatetimeIndex(pd.DatetimeIndex(df.index).tz_localize(None) if getattr(df.index, "tz", None)
                                    else df.index).normalize() for s, df in ohlcv.items() if df is not None}
        recs = decide_releases(cands, bhav, listing, sess)
        append_events(recs, scan_as_of, path=Path(results_dir) / EVENTS.name)
        for r in recs:
            print(f"  genuine-move {'RELEASED' if r['released'] else 'kept'}: {r['symbol']} {r['date']} - {r['reason']}",
                  flush=True)
        return {(r["symbol"], r["date"]) for r in recs if r["released"]}
    except Exception as exc:  # noqa: BLE001 - fail safe: holds stay
        print(f"::warning::genuine-move release FAILED ({type(exc).__name__}: {exc}) - no hold released", flush=True)
        return set()
