"""Two-source release of the corporate-action hold (owner item F, 2026-12-04). RESEARCH / SHADOW ONLY: nothing in
the live path imports this module; switching the live release to it needs the owner's go-ahead naming that change.

It replaces the blind NSE www listing in the GENUINE_MOVE release (nq.data.genuine_move) with two independent
sources, by the owner's pre-stated rule:

    release a hold only if BOTH
      (1) the exchange's archived bc file (bcDDMMYYYY.csv in the daily PR zip on nsearchives) shows no record date
          and no ex-date for the name, or any ticker linked to it through NSE's symbol-change file, within
          +-RECORD_SESSIONS sessions of the gap, and no PENDING entry; AND
      (2) the price-gap test classifies the move as not CA-shaped: neither the open nor the close ratio to the
          previous close is within GAP_TOL (2%) of a standard split/bonus ratio (nq.data.ca_engine.standard_factors).
    Anything else stays held.

Fail-safe: a missing bc file for any session in the +-window (or no bc table at all) holds; a missing previous close
holds. Definitions chosen before the measurement and stated in its README:
  * "record/ex-date" in (1) is ANY purpose (a dividend's ex-date also blocks), as the rule is written.
  * "pending entry" = a share-count-changing row (bonus, split, rights, demerger, scheme, amalgamation,
    consolidation, capital reduction) already published on or before the decision session whose ex-date or record
    date lies AFTER the window, i.e. announced and not yet effective.
  * "standard demerger ratio" does not exist; a demerger is caught by (1) only [assumed].
"""
from __future__ import annotations

import re

import pandas as pd

from nq.data.ca_engine import standard_factors

RECORD_SESSIONS = 5
GAP_TOL = 0.02
SHARE = re.compile(r"bonus|split|splt|sub[\s-]*division|rights|demerger|scheme|arangement|arrangement|amalgamation|"
                   r"consolidation|capital reduction", re.I)


def ca_shaped(ratio: float | None, tol: float = GAP_TOL) -> str | None:
    """The standard split/bonus whose price factor is within tol (relative) of ratio, as 'KIND label'; None if none.
    A missing or non-positive ratio returns 'UNKNOWN' (fail-safe: treated as CA-shaped)."""
    if ratio is None or not (ratio == ratio) or ratio <= 0:
        return "UNKNOWN"
    for kind, label, f in standard_factors():
        if abs(ratio / f - 1) <= tol:
            return f"{kind} {label}"
    return None


def _date(x) -> pd.Timestamp:
    """bc dates are DD/MM/YYYY until late 2025 and ISO YYYY-MM-DD after. ISO is parsed FIRST: read day-first,
    2025-12-05 becomes 12 May (the same trap genuine_move._exdate documents; found again 2026-12-04)."""
    t = pd.to_datetime(str(x).strip(), format="%Y-%m-%d", errors="coerce")
    return t if pd.notna(t) else pd.to_datetime(str(x).strip(), format="%d/%m/%Y", errors="coerce")         if "/" in str(x) else pd.to_datetime(str(x).strip(), format="mixed", dayfirst=True, errors="coerce")


def prepare_bc(bc: pd.DataFrame) -> pd.DataFrame:
    """Normalise a bc table (SYMBOL, EX_DT, RECORD_DT, PURPOSE, file_date) to symbol, ex, rec, purpose, file_date."""
    out = pd.DataFrame({"symbol": bc["SYMBOL"].astype(str).str.strip(),
                        "ex": bc["EX_DT"].map(_date), "rec": bc["RECORD_DT"].map(_date),
                        "purpose": bc["PURPOSE"].astype(str).str.strip(),
                        "file_date": pd.to_datetime(bc["file_date"])})
    return out.drop_duplicates(["symbol", "ex", "rec", "purpose"], keep="first")


def parse_bc(raw: bytes) -> pd.DataFrame:
    """Parse one bcDDMMYYYY.csv. PURPOSE is the last column and is NOT quoted, so it can hold a comma
    ('INT DIV-RS 5, SPL DIV-RS 40', TCS 2019-10-11), which breaks pd.read_csv (fault register row 30). Every field
    before it is fixed, so split on the first len(header)-1 commas and keep the rest as PURPOSE."""
    lines = [x for x in raw.decode("latin-1").splitlines() if x.strip()]
    cols = ["SYMBOL", "SERIES", "EX_DT", "RECORD_DT", "PURPOSE"]
    if not lines:
        return pd.DataFrame(columns=cols)
    head = [c.strip() for c in lines[0].split(",")]
    recs = [dict(zip(head, [v.strip() for v in ln.split(",", len(head) - 1)])) for ln in lines[1:]]
    df = pd.DataFrame(recs, columns=head)
    for c in cols:
        if c not in df:
            df[c] = None
    return df[cols].copy()


def _alias(sym: str, changes: pd.DataFrame | None) -> set:
    from nq.data.genuine_move import aliases
    return aliases(sym, changes)


def bc_clear(sym: str, day: pd.Timestamp, bc: pd.DataFrame | None, sessions: pd.DatetimeIndex,
             file_days: set | None, changes: pd.DataFrame | None = None, n: int = RECORD_SESSIONS,
             asof_after: int | None = None, pending: bool = True) -> tuple[bool, str]:
    """Condition (1). (clear, reason). bc is prepare_bc's output; file_days the sessions whose bc file was read.
    asof_after: decide on the k-th session after the gap, using only bc files published up to then (point in time)
    and requiring the files from gap-n to gap+k; None = the full +-n window (decision at gap+n)."""
    if bc is None or file_days is None:
        return False, "no exchange bc table: held (fail-safe)"
    sess = pd.DatetimeIndex(sessions)
    if day not in sess:
        return False, "gap session not in the trading calendar: held (fail-safe)"
    i = sess.get_loc(day)
    win = sess[max(0, i - n): i + n + 1]
    lo, hi = win[0], win[-1]
    k = n if asof_after is None else asof_after
    need = sess[max(0, i - n): i + k + 1]
    asof = need[-1]
    missing = [d for d in need if d not in file_days]
    if missing:
        return False, f"bc file missing for {len(missing)} session(s) in the required range (first {missing[0].date()}): held"
    names = _alias(sym, changes)
    rows = bc[bc["symbol"].isin(names) & (bc["file_date"] <= asof)]
    near = rows[rows["ex"].between(lo, hi) | rows["rec"].between(lo, hi)]
    if len(near):
        r = near.iloc[0]
        return False, f"bc entry within +-{n} sessions: {r['symbol']} {r['purpose']} (ex {r['ex'].date() if pd.notna(r['ex']) else '-'}): held"
    if not pending:
        return True, f"no bc record/ex-date within +-{n} sessions (bc files to {asof.date()})"
    pend = rows[rows["purpose"].str.contains(SHARE)
                & ((rows["ex"] > hi) | (rows["rec"] > hi))]
    if len(pend):
        r = pend.iloc[0]
        return False, f"pending share-count entry: {r['symbol']} {r['purpose']} (ex {r['ex'].date() if pd.notna(r['ex']) else '-'}): held"
    return True, "no bc record/ex-date within the window and no pending entry"


def two_source_release(cands, bc: pd.DataFrame | None, file_days: set | None, sessions_by_sym: dict,
                       changes: pd.DataFrame | None = None, opens: dict | None = None) -> list[dict]:
    """One record per candidate (symbol, session, close, previous close): released True/False with the reason.
    opens: optional {(symbol, session): open} so the open ratio is tested too. Pure: no I/O."""
    out = []
    for sym, day, vc, vprev in cands:
        rc = (vc / vprev) if vprev else None
        ro = (opens.get((sym, day)) / vprev) if (opens and vprev and opens.get((sym, day))) else None
        shape = ca_shaped(rc) or (ca_shaped(ro) if ro is not None else None)
        ok1, why1 = bc_clear(sym, day, bc, sessions_by_sym.get(sym, pd.DatetimeIndex([])), file_days, changes)
        rec = {"symbol": sym, "date": str(pd.Timestamp(day).date()), "close_ratio": None if rc is None else round(rc, 6),
               "open_ratio": None if ro is None else round(ro, 6), "bc_clear": ok1, "bc_reason": why1,
               "ca_shaped": shape, "released": bool(ok1 and shape is None)}
        rec["reason"] = ("TWO-SOURCE release: " + why1 + "; gap not CA-shaped") if rec["released"] else \
            (why1 if not ok1 else f"gap is CA-shaped ({shape}): held")
        out.append(rec)
    return out


# ------------------------------------------------------------------------------------------------------------------
# REVISED rule (lead quant, 2026-12-04; stated from first principles, not fitted): a hold must never block a stop
# indefinitely. Release when the bc file shows NO record/ex-date for the name within +-RECORD_SESSIONS sessions,
# confirmed on CONFIRM_SESSIONS consecutive sessions after the gap (point in time: only files published by then),
# EVEN IF the gap is ratio-shaped; a ratio-shaped release carries red=True (the EOD scan raises RED "ratio-shaped
# move, no record date: released") and the weekly scan applies the normal stop. A bc record/ex-date keeps the hold
# and routes the event to the CA engine for restatement. Any hold still standing at the next weekly close needs a RED
# issue naming it (enforced by the caller; reported here as weekly_cap_red).
CONFIRM_SESSIONS = 2


def revised_release(cands, bc: pd.DataFrame | None, file_days: set | None, sessions_by_sym: dict,
                    changes: pd.DataFrame | None = None, opens: dict | None = None) -> list[dict]:
    out = []
    for sym, day, vc, vprev in cands:
        rc = (vc / vprev) if vprev else None
        ro = (opens.get((sym, day)) / vprev) if (opens and vprev and opens.get((sym, day))) else None
        shape = ca_shaped(rc) or (ca_shaped(ro) if ro is not None else None)
        ok, why = bc_clear(sym, day, bc, sessions_by_sym.get(sym, pd.DatetimeIndex([])), file_days, changes,
                           asof_after=CONFIRM_SESSIONS, pending=False)
        rec = {"symbol": sym, "date": str(pd.Timestamp(day).date()), "close_ratio": None if rc is None else round(rc, 6),
               "ca_shaped": shape, "bc_clear": ok, "released": ok, "red": bool(ok and shape is not None),
               "hold_sessions": CONFIRM_SESSIONS if ok else None, "weekly_cap_red": not ok,
               "route": "release" if ok else ("ca_engine_restate" if "bc entry" in why else "held_fail_safe")}
        rec["reason"] = (f"released after {CONFIRM_SESSIONS} sessions: {why}"
                         + ("; RATIO-SHAPED move, no record date: released (RED)" if rec["red"] else "")) if ok else why
        out.append(rec)
    return out
