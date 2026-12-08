"""Confirm-or-exit corporate-action rule (owner, 2026-12-04). SHADOW ONLY: the live hold release stays the www rule
(nq.data.genuine_move); switching to this rule needs the owner's go-ahead naming it. Method, fixed before any
measurement: diagnostics/research/2026-12_ca_confirm_or_exit/METHOD.md.

For each price gap on a held or called name (open or close >= HOLD_DROP below the previous close):

  (a) CONFIRMED  - any source confirms a corporate action within +-WINDOW sessions of the gap, published by the
                   decision session -> restate through the CA engine, keep the position;
  (b) PENDING    - no source, and the gap is ratio-shaped (open or close ratio within GAP_TOL of a standard split/bonus
                   factor) or volume-consistent -> exit at the next weekly close labelled "pending CA confirmation",
                   RED in the EOD scan; a later confirmation restates the record (bonus shares credited, no loss booked);
  (c) NORMAL     - no source, not ratio-shaped, not volume-consistent -> normal stop rules, no hold.

No hold survives past the next weekly close: the decision session D is that close, and (a) is the only outcome that
keeps the position past it.

Sources are plain records {source, symbol, ca_date, published, detail}: ca_date is the ex/record date (None for an
announcement, which carries an approval, not an ex-date) and published the date the record became public. Pure: no I/O.
"""
from __future__ import annotations

import re

import pandas as pd

from nq.data.ca_engine import standard_factors

HOLD_DROP = 0.15            # = genuine_move.HOLD_DROP = run_bhanushali_weekly_rank.CA_HOLD_DROP
WINDOW = 5                  # sessions either side of the gap for a dated source
AN_REACH = 90               # sessions before the gap an announcement (board approval) may be dated
GAP_TOL = 0.02              # relative distance to a standard factor that makes a gap ratio-shaped
VOL_LO, VOL_HI = 0.6, 1.6   # volume-consistent band, as multiples of k
VOL_AFTER, VOL_BEFORE, VOL_MIN = 5, 20, 3
PENDING_LABEL = "pending CA confirmation"

AN_CA = re.compile(r"bonus|sub[\s-]*divi|split|demerg|scheme of arrangement|composite scheme", re.I)
_AN_LINE = re.compile(r"^(.*?)\s+([A-Z0-9&\-]{1,20})\s+:\s+(.*)$")


def ratio_shape(ratio: float | None, tol: float = GAP_TOL) -> tuple[str, float] | None:
    """('KIND label', factor) of the standard split/bonus whose price factor is within tol of ratio, else None."""
    if ratio is None or ratio != ratio or ratio <= 0:
        return None
    best = None
    for kind, label, f in standard_factors():
        d = abs(ratio / f - 1)
        if d <= tol and (best is None or d < best[0]):
            best = (d, f"{kind} {label}", f)
    return None if best is None else (best[1], best[2])


def decision_session(day: pd.Timestamp, sessions: pd.DatetimeIndex) -> pd.Timestamp | None:
    """The next weekly close after the gap: the last session of the gap's ISO week, or of the following ISO week if
    the gap is itself its week's last session. None when the calendar ends first."""
    sess = pd.DatetimeIndex(sessions)
    day = pd.Timestamp(day)
    wk = lambda d: tuple(d.isocalendar()[:2])  # noqa: E731
    after = sess[sess > day]
    same = after[[wk(d) == wk(day) for d in after]]
    if len(same):
        return same[-1]
    if not len(after):
        return None
    nxt = wk(after[0])
    return after[[wk(d) == nxt for d in after]][-1]


def volume_ratio(qty: pd.Series, day: pd.Timestamp) -> float | None:
    """Median traded quantity over the VOL_AFTER sessions starting at the gap / median over the VOL_BEFORE before it.
    qty is one symbol's daily traded quantity indexed by session. None if either side has < VOL_MIN sessions."""
    q = qty.dropna().sort_index()
    pre = q[q.index < day].tail(VOL_BEFORE)
    post = q[q.index >= day].head(VOL_AFTER)
    if len(pre) < VOL_MIN or len(post) < VOL_MIN or pre.median() <= 0:
        return None
    return float(post.median() / pre.median())


def multiplier(close_ratio: float | None, shape: tuple[str, float] | None) -> float | None:
    """k, the share multiplier the gap implies: 1/f for a ratio-shaped gap, else 1/close ratio."""
    if shape is not None:
        return 1.0 / shape[1]
    if close_ratio is None or close_ratio != close_ratio or close_ratio <= 0:
        return None
    return 1.0 / close_ratio


def volume_consistent(v: float | None, k: float | None) -> bool:
    return v is not None and k is not None and VOL_LO * k <= v <= VOL_HI * k


def _in_window(src: dict, day: pd.Timestamp, sess: pd.DatetimeIndex, d: pd.Timestamp) -> bool:
    i = sess.searchsorted(day)
    if src.get("ca_date") is not None and pd.notna(src.get("ca_date")):
        lo, hi = sess[max(0, i - WINDOW)], sess[min(len(sess) - 1, i + WINDOW)]
        return lo <= pd.Timestamp(src["ca_date"]) <= hi
    lo = sess[max(0, i - AN_REACH)]                         # an announcement: approval dated before the gap ... D
    return lo <= pd.Timestamp(src["published"]) <= d


def evaluate(symbol: str, day, prev_close: float | None, close: float | None, open_: float | None,
             sessions: pd.DatetimeIndex, sources: list[dict], vol: float | None) -> dict:
    """One gap -> the rule's decision. sources: every source record for the symbol (or its aliases); vol: volume_ratio."""
    day = pd.Timestamp(day)
    sess = pd.DatetimeIndex(sessions)
    rc = close / prev_close if (close and prev_close) else None
    ro = open_ / prev_close if (open_ and prev_close) else None
    triggered = any(r is not None and r <= 1 - HOLD_DROP for r in (rc, ro))
    shape = ratio_shape(rc) or ratio_shape(ro)
    k = multiplier(rc, shape)
    vc = volume_consistent(vol, k)
    d = decision_session(day, sess)
    rec = {"symbol": symbol, "date": str(day.date()), "close_ratio": None if rc is None else round(rc, 6),
           "open_ratio": None if ro is None else round(ro, 6), "triggered": triggered,
           "ratio_shape": None if shape is None else shape[0], "k": None if k is None else round(k, 4),
           "vol_ratio": None if vol is None else round(vol, 4), "volume_consistent": vc,
           "decision_session": None if d is None else str(d.date()), "confirmed_by": [], "later_confirmed_by": [],
           "action": "normal", "red": False, "exit_session": None, "label": ""}
    if not triggered:
        rec["reason"] = f"no gap of {HOLD_DROP:.0%} or more: normal stop rules"
        return rec
    if d is None:                                           # calendar ends before the weekly close: fail-safe exit
        rec.update(action="exit_pending_ca", red=True, label=PENDING_LABEL,
                   reason="no weekly close inside the calendar: exit (fail-safe)")
        return rec
    for s in sources:
        if not _in_window(s, day, sess, d):
            continue
        tag = f"{s['source']}: {str(s.get('detail', ''))[:60]}"
        (rec["confirmed_by"] if pd.Timestamp(s["published"]) <= d else rec["later_confirmed_by"]).append(tag)
    if rec["confirmed_by"]:
        rec.update(action="restate", reason="CA confirmed by " + "; ".join(rec["confirmed_by"])
                   + ": restate through the CA engine, keep the position")
    elif shape is not None or vc:
        why = []
        if shape is not None:
            why.append(f"ratio-shaped ({shape[0]})")
        if vc:
            why.append(f"volume x{vol:.2f} consistent with k={k:.2f}")
        rec.update(action="exit_pending_ca", red=True, exit_session=str(d.date()), label=PENDING_LABEL,
                   reason="no source confirms a CA; " + " and ".join(why) + f": exit at the weekly close {d.date()} "
                   f"({PENDING_LABEL}), RED"
                   + ("; a later source confirms: restate (bonus shares credited, no loss booked)"
                      if rec["later_confirmed_by"] else ""))
    else:
        rec["reason"] = "no source, not ratio-shaped, volume not consistent: normal stop rules, no hold"
    return rec


def parse_an(raw: bytes) -> pd.DataFrame:
    """Lines of one An*.txt ('COMPANY NAME  SYMBOL : text') whose text names a split, bonus, sub-division, demerger
    or scheme of arrangement -> (symbol, text)."""
    rows = []
    for ln in raw.decode("latin-1").splitlines()[1:]:
        if not AN_CA.search(ln):
            continue
        m = _AN_LINE.match(ln.strip())
        if m:
            rows.append((m.group(2), m.group(3)))
    return pd.DataFrame(rows, columns=["symbol", "text"])


# ------------------------------------------------------------------------------------------------------------------
# SHADOW wiring (weekly scan): what the rule (v2, owner 2026-12-06) WOULD do beside each live hold. Writes results/ca_confirm_shadow.json for
# the owner's scan-health page; nothing in the book reads it.

def register_sources(data_dir) -> dict:
    """Our CA register as source records by symbol: the demerger register, the post-harvest addendum and the factor
    corrections whose true kind is a corporate action."""
    from pathlib import Path
    d = Path(data_dir)
    out: dict[str, list] = {}
    specs = [("corporate_actions_demerger_register.csv", "ticker", "subject", None, "implied_factor", True),
             ("corporate_actions_post_harvest.csv", "symbol", "subject", None, "implied_factor", False),
             ("corporate_actions_factor_corrections.csv", "symbol", "true_kind", "true_kind", "factor", False)]
    for fn, sc, dc, kc, fc, invert in specs:
        p = d / fn
        if not p.exists():
            continue
        df = pd.read_csv(p, comment="#")
        if kc:
            df = df[df[kc].astype(str).str.upper() != "NONE"]
        for r in df.itertuples(index=False):
            ex = getattr(r, "ex_date")
            if pd.notna(ex):
                fv = getattr(r, fc, None)
                fv = float(fv) if fv is not None and pd.notna(fv) and float(fv) > 0 and abs(float(fv) - 1) > 1e-9 else None
                if fv is not None and invert:          # the demerger register stores the vendor's back-adjustment ratio
                    fv = 1.0 / fv
                out.setdefault(str(getattr(r, sc)).strip(), []).append(
                    {"source": "register", "ca_date": pd.Timestamp(ex), "published": pd.Timestamp(ex),
                     "detail": f"{fn.split('_', 2)[-1][:-4]}: {getattr(r, dc)}", "factor": fv})
    return out


def exchange_sources(days, session=None) -> tuple[dict, list]:
    """bc share-count rows and An CA lines from each day's PR zip, as source records by symbol, plus the list of days
    whose zip could not be read. Point in time: published = the zip's date."""
    import io
    import zipfile

    from nq.data import bhavcopy as BC
    from nq.data import ca_release as R
    pol, out, missing = BC._Polite(session), {}, []
    for ts in sorted(set(pd.DatetimeIndex(days))):
        try:
            code, body = BC._cached(pol, f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip",
                                    f"pr_{ts:%Y%m%d}.zip")
        except Exception:  # noqa: BLE001 - blocked or offline: the day is listed as missing
            missing.append(str(ts.date()))
            continue
        if code != 200 or body[:2] != b"PK":
            missing.append(str(ts.date()))
            continue
        z = zipfile.ZipFile(io.BytesIO(body))
        for n in z.namelist():
            low = n.lower()
            if low.startswith("bc") and low.endswith(".csv"):
                bc = R.prepare_bc(R.parse_bc(z.read(n)).assign(file_date=ts))
                for r in bc[bc["purpose"].str.contains(R.SHARE)].itertuples(index=False):
                    for dd in {r.ex, r.rec}:
                        if pd.notna(dd):
                            out.setdefault(r.symbol, []).append(
                                {"source": "bc", "ca_date": dd, "published": ts, "detail": r.purpose})
            elif low.startswith("an") and low.endswith(".txt"):
                for r in parse_an(z.read(n)).itertuples(index=False):
                    out.setdefault(r.symbol, []).append(
                        {"source": "an", "ca_date": None, "published": ts, "detail": r.text})
    return out, missing


def vendor_sources(symbols) -> dict:
    """yfinance Ticker.splits for the given symbols; a failed fetch gives no records (it never confirms)."""
    out: dict[str, list] = {}
    try:
        import yfinance as yf
    except Exception:  # noqa: BLE001
        return out
    for s in symbols:
        try:
            for d, x in yf.Ticker(s + ".NS").splits.items():
                d = pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo else pd.Timestamp(d)
                out.setdefault(s, []).append({"source": "vendor", "ca_date": d.normalize(),
                                              "published": d.normalize(), "detail": f"split ratio {x}",
                                              "factor": (1.0 / float(x)) if x and float(x) > 0 else None})
        except Exception:  # noqa: BLE001
            continue
    return out


def shadow_positions(ohlcv: dict, positions: dict, sources: dict, as_of, lookback: int = 10) -> list[dict]:
    """For each held name: every session in the last `lookback` sessions (and since entry) that opened or closed
    >= HOLD_DROP below the previous close, with the v2 decision and, beside it, the v2-final decision (v2final_*
    fields). Prices are the vendor series the hold fires on.
    A held name with no such gap gets one record with action 'no_gap'."""
    rows = []
    as_of = pd.Timestamp(as_of)
    for t, p in sorted(positions.items()):
        df = ohlcv.get(t)
        if df is None or not len(df):
            rows.append({"symbol": t, "action": "no_data", "reason": "no price series for the held name"})
            continue
        df = df[df.index <= as_of]
        sess = pd.DatetimeIndex(df.index)
        entry = pd.Timestamp(p.get("entry_date")) if p.get("entry_date") else sess[0]
        recent = [d for d in sess[-lookback:] if d > entry]
        # the scan runs on the week's last close, so the decision session can lie ahead: weekdays stand in for it
        cal = sess.union(pd.bdate_range(as_of + pd.Timedelta(days=1), periods=10))
        found = False
        for d in recent:
            i = sess.get_loc(d)
            prev = float(df["Close"].iloc[i - 1]) if i else None
            hl = df.rename(columns={"High": "high", "Low": "low", "Close": "close"})
            atr = atr_pct(hl[["high", "low", "close"]], d) if {"high", "low"} <= set(hl.columns) else None
            r = evaluate_v2(t, d, prev, float(df["Close"].iloc[i]), float(df["Open"].iloc[i]), cal,
                            sources.get(t, []), volume_ratio(df["Volume"], d) if "Volume" in df else None, atr)
            if r["triggered"]:
                found = True
                f = evaluate_v2_final(t, d, prev, float(df["Close"].iloc[i]), float(df["Open"].iloc[i]), cal,
                                      sources.get(t, []), volume_ratio(df["Volume"], d) if "Volume" in df else None)
                r.update(v2final_action=f["action"], v2final_red=f["red"], v2final_exit_session=f["exit_session"],
                         v2final_label=f["label"], v2final_reason=f["reason"])   # SHADOW beside v2 (owner decision 4)
                r["confirmed_by"] = "|".join(r["confirmed_by"])
                r["later_confirmed_by"] = "|".join(r["later_confirmed_by"])
                r["dated_no_match"] = "|".join(r["dated_no_match"])
                rows.append(r)
        if not found:
            rows.append({"symbol": t, "action": "no_gap", "reason": f"no {HOLD_DROP:.0%} gap in the last {lookback} sessions"})
    return rows


# ------------------------------------------------------------------------------------------------------------------
# v2 (owner 2026-12-06, post-first-look revision; METHOD_v2.md): An carries announcement dates, not ex-dates, so it
# never confirms. CONFIRMED only if an EX-DATE source (bc, vendor, register) dates a CA within +-V2_WINDOW sessions AND
# its price factor matches the observed gap within max(GAP_TOL, ATR20%). A recent An approval raises AMBER only.
V2_WINDOW = 1
ATR_N, ATR_MIN = 20, 10
EXDATE_SOURCES = ("bc", "vendor", "register")


def atr_pct(px: pd.DataFrame, day) -> float | None:
    """Mean true range over the ATR_N sessions before day / the previous session's close. px: high, low, close indexed
    by session (one symbol). None with fewer than ATR_MIN sessions."""
    p = px[px.index < pd.Timestamp(day)].tail(ATR_N + 1)
    if len(p) < ATR_MIN + 1:
        return None
    pc = p["close"].shift(1)
    tr = pd.concat([p["high"] - p["low"], (p["high"] - pc).abs(), (p["low"] - pc).abs()], axis=1).max(axis=1).iloc[1:]
    last = float(p["close"].iloc[-1])
    return float(tr.mean() / last) if last > 0 else None


def source_factor(src: dict) -> float | None:
    """The price factor a source implies (METHOD_v2.md): bc via parse_announcement; vendor 1/x; register as stored."""
    if src.get("factor") is not None:
        return src["factor"]
    if src["source"] == "bc":
        from nq.data.ca_engine import parse_announcement
        return parse_announcement(str(src.get("detail", ""))).get("factor")
    return None


# Shadow-only parser fix (owner 2026-12-08, B1; FAULT_REGISTER row 36). The CA engine's bc parser
# (nq.data.ca_engine.parse_announcement, live) needs "RS"/"RE" before both face values, so "FV SPLT FRM RS 10 TO 2"
# gives no factor. v2-final reads the bc text through this lenient pattern as a FALLBACK only; the live parser and
# v2 are untouched. A text truncated before the new face value ("FV SPLT FRM RS 177.27 TO") still gives no factor.
_SPLIT_LENIENT = re.compile(r"(?:split|splt|sub[\s-]*division).*?(?:from|frm)\s*(?:r[se]\.?\s*)?([\d.]+)"
                            r".*?\bto\s*(?:r[se]\.?\s*)?([\d.]+)", re.I)


def source_factor_v2final(src: dict) -> float | None:
    """source_factor, plus the lenient split fallback for bc text (v2-final SHADOW only)."""
    f = source_factor(src)
    if f is not None or src.get("source") != "bc":
        return f
    m = _SPLIT_LENIENT.search(" ".join(str(src.get("detail", "")).split()))
    if not m:
        return None
    try:
        x, y = float(m.group(1)), float(m.group(2))
    except ValueError:
        return None
    if not (0 < y < x):
        return None
    from nq.data.ca_engine import split_factor
    return split_factor(x, y)


def evaluate_v2(symbol: str, day, prev_close: float | None, close: float | None, open_: float | None,
                sessions: pd.DatetimeIndex, sources: list[dict], vol: float | None, atr: float | None) -> dict:
    day = pd.Timestamp(day)
    sess = pd.DatetimeIndex(sessions)
    rc = close / prev_close if (close and prev_close) else None
    ro = open_ / prev_close if (open_ and prev_close) else None
    triggered = any(r is not None and r <= 1 - HOLD_DROP for r in (rc, ro))
    shape = ratio_shape(rc) or ratio_shape(ro)
    k = multiplier(rc, shape)
    vc = volume_consistent(vol, k)
    d = decision_session(day, sess)
    tol = max(GAP_TOL, atr or 0.0)
    rec = {"symbol": symbol, "date": str(day.date()), "close_ratio": None if rc is None else round(rc, 6),
           "open_ratio": None if ro is None else round(ro, 6), "triggered": triggered,
           "ratio_shape": None if shape is None else shape[0], "k": None if k is None else round(k, 4),
           "vol_ratio": None if vol is None else round(vol, 4), "volume_consistent": vc,
           "atr_pct": None if atr is None else round(atr, 5), "tolerance": round(tol, 5),
           "decision_session": None if d is None else str(d.date()), "confirmed_by": [], "later_confirmed_by": [],
           "dated_no_match": [], "amber_ca_expected": False, "action": "normal", "red": False,
           "exit_session": None, "label": ""}
    if not triggered:
        rec["reason"] = f"no gap of {HOLD_DROP:.0%} or more: normal stop rules"
        return rec
    if d is None:
        rec.update(action="exit_pending_ca", red=True, label=PENDING_LABEL,
                   reason="no weekly close inside the calendar: exit (fail-safe)")
        return rec
    i = sess.searchsorted(day)
    lo, hi = sess[max(0, i - V2_WINDOW)], sess[min(len(sess) - 1, i + V2_WINDOW)]
    an_lo = sess[max(0, i - AN_REACH)]
    for s in sources:
        if s["source"] == "an":
            if an_lo <= pd.Timestamp(s["published"]) <= d:
                rec["amber_ca_expected"] = True
            continue
        if s["source"] not in EXDATE_SOURCES or s.get("ca_date") is None or pd.isna(s.get("ca_date")):
            continue
        if not (lo <= pd.Timestamp(s["ca_date"]) <= hi):
            continue
        f = source_factor(s)
        tag = f"{s['source']}: {str(s.get('detail', ''))[:60]}"
        ok = f is not None and f > 0 and any(g is not None and abs(g / f - 1) <= tol for g in (rc, ro))
        if not ok:
            rec["dated_no_match"].append(tag + ("" if f is not None else " (no ratio)"))
            continue
        (rec["confirmed_by"] if pd.Timestamp(s["published"]) <= d else rec["later_confirmed_by"]).append(tag)
    if rec["confirmed_by"]:
        rec.update(action="restate", reason="CA confirmed (ex-date within 1 session, ratio matches the gap) by "
                   + "; ".join(rec["confirmed_by"]) + ": restate through the CA engine, keep the position")
    elif shape is not None or vc:
        why = ([f"ratio-shaped ({shape[0]})"] if shape is not None else []) + \
              ([f"volume x{vol:.2f} consistent with k={k:.2f}"] if vc else [])
        rec.update(action="exit_pending_ca", red=True, exit_session=str(d.date()), label=PENDING_LABEL,
                   reason="no ex-date source confirms; " + " and ".join(why) + f": exit at the weekly close "
                   f"{d.date()} ({PENDING_LABEL}), RED"
                   + ("; a later source confirms: restate (bonus shares credited, no loss booked)"
                      if rec["later_confirmed_by"] else ""))
    else:
        rec["reason"] = "no confirmed CA, not ratio-shaped, volume not consistent: normal stop rules, no hold"
    if rec["amber_ca_expected"]:
        rec["reason"] += "; AMBER: CA expected (recent announcement)"
    return rec


# ------------------------------------------------------------------------------------------------------------------
# v2-final (owner 2026-12-06, decision 4; post-first-look revision; METHOD_v2final.md, committed before any result).
# = evaluate_v2 with: tolerance fixed at GAP_TOL (no ATR term); an ex-date source dated within +-V2_WINDOW sessions
# whose ratio does not match the gap, or that carries no ratio, -> exit at the next weekly close, RED, pending CA
# confirmation (a later matching source restates: bonus shares credited, no loss booked). SHADOW ONLY: the live hold
# release stays the www rule until the owner's go-ahead naming the switch.
V2FINAL_TOL = GAP_TOL


def evaluate_v2_final(symbol: str, day, prev_close: float | None, close: float | None, open_: float | None,
                      sessions: pd.DatetimeIndex, sources: list[dict], vol: float | None) -> dict:
    """One gap -> the v2-final decision. Record fields as evaluate_v2 (atr_pct None, tolerance 0.02) plus 'rule' and
    'dated_mismatch_exit'. Point in time: only sources published by the decision session D decide; a matching source
    published after D is a later confirmation (restatement), a non-matching one published after D is ignored."""
    day = pd.Timestamp(day)
    sess = pd.DatetimeIndex(sessions)
    rc = close / prev_close if (close and prev_close) else None
    ro = open_ / prev_close if (open_ and prev_close) else None
    triggered = any(r is not None and r <= 1 - HOLD_DROP for r in (rc, ro))
    shape = ratio_shape(rc) or ratio_shape(ro)
    k = multiplier(rc, shape)
    vc = volume_consistent(vol, k)
    d = decision_session(day, sess)
    tol = V2FINAL_TOL
    rec = {"symbol": symbol, "date": str(day.date()), "rule": "v2-final",
           "close_ratio": None if rc is None else round(rc, 6),
           "open_ratio": None if ro is None else round(ro, 6), "triggered": triggered,
           "ratio_shape": None if shape is None else shape[0], "k": None if k is None else round(k, 4),
           "vol_ratio": None if vol is None else round(vol, 4), "volume_consistent": vc,
           "atr_pct": None, "tolerance": round(tol, 5),
           "decision_session": None if d is None else str(d.date()), "confirmed_by": [], "later_confirmed_by": [],
           "dated_no_match": [], "dated_mismatch_exit": False, "amber_ca_expected": False, "action": "normal",
           "red": False, "exit_session": None, "label": ""}
    if not triggered:
        rec["reason"] = f"no gap of {HOLD_DROP:.0%} or more: normal stop rules"
        return rec
    if d is None:
        rec.update(action="exit_pending_ca", red=True, label=PENDING_LABEL,
                   reason="no weekly close inside the calendar: exit (fail-safe)")
        return rec
    i = sess.searchsorted(day)
    lo, hi = sess[max(0, i - V2_WINDOW)], sess[min(len(sess) - 1, i + V2_WINDOW)]
    an_lo = sess[max(0, i - AN_REACH)]
    for s in sources:
        if s["source"] == "an":
            if an_lo <= pd.Timestamp(s["published"]) <= d:
                rec["amber_ca_expected"] = True
            continue
        if s["source"] not in EXDATE_SOURCES or s.get("ca_date") is None or pd.isna(s.get("ca_date")):
            continue
        if not (lo <= pd.Timestamp(s["ca_date"]) <= hi):
            continue
        f = source_factor_v2final(s)
        tag = f"{s['source']}: {str(s.get('detail', ''))[:60]}"
        known = pd.Timestamp(s["published"]) <= d
        ok = f is not None and f > 0 and any(g is not None and abs(g / f - 1) <= tol for g in (rc, ro))
        if ok:
            (rec["confirmed_by"] if known else rec["later_confirmed_by"]).append(tag)
        elif known:
            rec["dated_no_match"].append(tag + ("" if f is not None else " (no ratio)"))
    later = ("; a later source confirms: restate (bonus shares credited, no loss booked)"
             if rec["later_confirmed_by"] else "")
    if rec["confirmed_by"]:
        rec.update(action="restate", reason="CA confirmed (ex-date within 1 session, ratio within 2% of the gap) by "
                   + "; ".join(rec["confirmed_by"]) + ": restate through the CA engine, keep the position")
    elif rec["dated_no_match"]:
        rec.update(action="exit_pending_ca", red=True, exit_session=str(d.date()), label=PENDING_LABEL,
                   dated_mismatch_exit=True,
                   reason="an ex-date source dates a CA within 1 session but its ratio does not match the gap or is "
                   "missing (" + "; ".join(rec["dated_no_match"]) + f"): exit at the weekly close {d.date()} "
                   f"({PENDING_LABEL}), RED" + (later or "; restate if later confirmed (bonus shares credited, "
                                                       "no loss booked)"))
    elif shape is not None or vc:
        why = ([f"ratio-shaped ({shape[0]})"] if shape is not None else []) + \
              ([f"volume x{vol:.2f} consistent with k={k:.2f}"] if vc else [])
        rec.update(action="exit_pending_ca", red=True, exit_session=str(d.date()), label=PENDING_LABEL,
                   reason="no ex-date source confirms; " + " and ".join(why) + f": exit at the weekly close "
                   f"{d.date()} ({PENDING_LABEL}), RED" + later)
    else:
        rec["reason"] = "no confirmed CA, no dated CA, not ratio-shaped, volume not consistent: normal stop rules, no hold"
    if rec["amber_ca_expected"]:
        rec["reason"] += "; AMBER: CA expected (recent announcement)"
    return rec
