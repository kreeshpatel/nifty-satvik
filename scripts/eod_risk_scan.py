"""Daily end-of-day risk scan, REPORT-ONLY (Build track item 2, IDEA-28; owner 2026-12-03).

It never exits, moves a stop, changes a size or takes any live action. It reads the open positions, prices and
information feeds after the close and writes one dated entry to results/daily_risk_scan.json. On RED only, the
workflow opens or updates one GitHub issue, "RED risk flags <date>", and closes it when a later scan has no RED.
Nothing else is written. No email, no member-facing display: the owner page reads the file through an admin route.

Positions
  book   the Rs 10L paper book's holdings on the latest date of results/brain/position_log.csv.gz (the book's daily
         holdings, with shares, stop and equity; it is rebuilt by the Saturday scan, so a fill made this week shows
         up after the next Saturday).
  call   every issued call in results/issued_calls.json with state FILLED (open), with its record stop (stop0)
         and its Rs 2L-rule shares.

Per position (formulas)
  last_close        the latest daily close on or before the scan date (vendor daily bars, nq.data.ohlcv).
  pnl_inr, pnl_pct  shares x (last_close - entry); 100 x (last_close / entry - 1).
  unit              hybrid R unit per share = max(entry - stop, weekly ATR13 at the entry week)
                    (call_metrics.weekly_atr13_at, completed weeks strictly before the entry week).
  open_r            (last_close - entry) / unit.
  excess_pct        price return since entry minus the Nifty Midcap 150 TRI return over the same dates.
  stop_dist_pct     100 x (last_close - stop) / last_close.
  stop_dist_atr     (last_close - stop) / weekly ATR13 now.

Book level
  heat_pct          100 x sum over book positions of shares x unit / book equity (latest log row).
  largest_name_pct  the largest single ticker's shares x unit / equity.
  largest_cluster   the largest sector's (config.SECTOR_MAP, else the issued-call sector) summed risk / equity.

Flags and levels (pre-stated by the owner, 2026-12-03)
  RED     lower-circuit locked today; surveillance stage increased since entry; corporate-action ex-date within 2
          sessions on a held name; open loss beyond 1.5 x hybrid R (open_r <= -1.5, a gap through the stop);
          book heat > 8%.
  AMBER   results date within 5 sessions; price band cut; data missing or stale.
  GREEN   otherwise.
  Information only: pending corporate action further out; band widened; pledge = "no feed" (no source exists yet).
FAIL-OPEN: a source that is missing, unreachable or stale makes every position it covers AMBER "data missing:
<source>", never a silent GREEN.
"""
from __future__ import annotations

import argparse
import json
import re
import math
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

OUT = ROOT / "results" / "daily_risk_scan.json"
POSITION_LOG = ROOT / "results" / "brain" / "position_log.csv.gz"
ISSUED = ROOT / "results" / "issued_calls.json"
CARDS = ROOT / "results" / "signals_today_weekly.json"
TRANCHES = ROOT / "results" / "call_tranches.json"
ISSUE_PREFIX = "RED risk flags"
SCHEMA = 1

RESULTS_WINDOW = 5          # sessions
CA_RED_WINDOW = 2           # sessions
LOSS_RED_R = -1.5
HEAT_RED_PCT = 8.0
SURV_STALE_SESSIONS = 2     # as scan health: older than 2 sessions is stale
LOG_STALE_DAYS = 8          # the holdings log is weekly; older than a week and a day is stale
BAND_DEFAULT = 0.20


# ----------------------------------------------------------------------------------------------- helpers
def _f(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def _r(x, n=2):
    return None if x is None else round(float(x), n)


def sessions_after(d0: str, d1: str, calendar) -> int:
    """NSE sessions in (d0, d1]; negative when d1 is before d0."""
    if d1 >= d0:
        return len(calendar(d0, d1))
    return -len(calendar(d1, d0))


def atr13(df, d):
    import call_metrics as CM
    try:
        return CM.weekly_atr13_at(df.index, df["High"], df["Low"], df["Close"], d)
    except Exception:  # noqa: BLE001 - no ATR is a missing input, handled by the caller
        return None


def bar_on_or_before(df, d):
    if df is None or not len(df):
        return None, None
    idx = pd.DatetimeIndex(df.index).normalize()
    m = idx <= pd.Timestamp(d)
    if not m.any():
        return None, None
    k = int(m.nonzero()[0][-1])
    return str(idx[k].date()), k


def tri_return(tri: list, a: str, b: str):
    import call_metrics as CM
    x, y = CM.tri_on(tri, a), CM.tri_on(tri, b)
    return None if not x or not y else 100.0 * (y / x - 1.0)


def surv_stage(lists_on: dict, ticker: str) -> int:
    """0 none; GSM counts as stage 10 + its number (any GSM is above any ASM stage); long-term ASM its stage."""
    import re
    g = (lists_on.get("gsm") or {}).get(ticker)
    if g:
        m = re.search(r"GSM\s*(\d+)", str(g))
        return 10 + (int(m.group(1)) if m else 0)
    return int((lists_on.get("asm_lt") or {}).get(ticker) or 0)


def band_on(rec: dict, ticker: str, d: str, before: bool = False):
    """(band fraction or None, list date) from the latest band list on (or strictly before) d."""
    keys = sorted(k for k in (rec.get("bands") or {}) if (k < d if before else k <= d))
    if not keys:
        return None, None
    b = ((rec["bands"][keys[-1]] or {}).get("b") or {}).get(ticker)
    return (None if b is None else float(b) / 100.0), keys[-1]


# ----------------------------------------------------------------------------------------------- positions
def book_positions(log: pd.DataFrame | None, sector_of) -> tuple[list[dict], dict]:
    if log is None or not len(log):
        return [], {"as_of": None, "equity": None}
    d = log.copy()
    d["date"] = d["date"].astype(str).str[:10]
    last = d["date"].max()
    cur = d[d["date"] == last]
    first = d.groupby([d["tkr"], d["entry"].round(4)])["date"].min().to_dict()
    pos = [{"book": "10L", "id": f"{x['tkr']}:{first[(x['tkr'], round(x['entry'], 4))]}", "ticker": x["tkr"],
            "entry_date": first[(x["tkr"], round(x["entry"], 4))], "entry": float(x["entry"]), "stop": float(x["stop"]),
            "shares": float(x["shares"]), "sector": sector_of(x["tkr"])} for _, x in cur.iterrows()]
    return pos, {"as_of": last, "equity": float(cur["equity"].iloc[0])}


def call_positions(rows: list[dict] | None, sector_of) -> list[dict]:
    out = []
    for r in rows or []:
        if r.get("state") != "FILLED" or r.get("fill_price") is None:
            continue
        out.append({"book": "call", "id": r["id"], "ticker": r["ticker"], "entry_date": str(r.get("entry_date"))[:10],
                    "entry": float(r["fill_price"]), "stop": _f(r.get("stop0")) or _f(r.get("stop")),
                    "shares": _f(r.get("shares")), "sector": r.get("sector") or sector_of(r["ticker"]),
                    "ca_record": bool(r.get("corporate_action_pending") or r.get("ca_hold"))})
    return out


CA_EXIT_REASON = "ca_pending_confirmation"
CA_EXIT_WINDOW_DAYS = 7


def ca_pending_exits(rows: list[dict] | None, today: str) -> list[dict]:
    """Issued calls the interim hold cap (owner 2026-12-08, Part A1) closed at a weekly close as 'pending CA
    confirmation' within the last CA_EXIT_WINDOW_DAYS calendar days. Each one is a RED until a source confirms the
    corporate action (the replay then restates the record and the exit disappears) or the owner reviews it."""
    lo = str((pd.Timestamp(today) - pd.Timedelta(days=CA_EXIT_WINDOW_DAYS)).date())
    return [{"id": r.get("id"), "ticker": r.get("ticker"), "exit_date": str(r.get("exit_date"))[:10],
             "exit_price": r.get("exit_price")}
            for r in rows or [] if r.get("state") == "EXITED" and r.get("exit_reason") == CA_EXIT_REASON
            and r.get("exit_date") and lo <= str(r["exit_date"])[:10] <= today]


# ----------------------------------------------------------------------------------------------- event flags (A2)
# Owner 2026-12-08, Part A2: held-name event flags, REPORT-ONLY (no trading action). Source: the exchange's daily PR
# zip on the archive host, file anDDMMYYYY.txt (the day's corporate announcements: company, symbol, category, text)
# and bmDDMMYYYY.txt (board-meeting intimations: symbol, meeting date, purpose). AMBER on any HELD or CALLED name
# with a pending or just-announced material event; the flag shows the announcement text and date.
EVENT_LOOKBACK_DAYS = 10          # an announcement filed within this many calendar days is "just announced"
EVENT_KINDS = (
    # (kind, regex on category + text, case-insensitive). Order matters only for the label; every match is kept.
    ("open_offer", r"open offer|substantial acquisition of shares|takeover"),
    ("acquisition_merger", r"\bacquisition\b|\bacquire\b|\bmerger\b|amalgamation|scheme of arrangement|demerger"),
    ("fund_raising", r"fund ?rais|\bqip\b|qualified institution|rights issue|preferential (issue|allotment)"),
    ("change_of_control", r"change (in|of) control|change in (the )?management control"),
)
# Category noise that names a material word without being an event of its own (e.g. a trading-window notice that
# mentions a scheme). Kept short and explicit [assumed: refined on the first months of flags].
EVENT_EXCLUDE = r"trading window|loss of share certificate|duplicate share certificate|monitoring agency"


def parse_an(text: str, file_date: str) -> list[dict]:
    """Rows of one anDDMMYYYY.txt: 'Company SYMBOL : Category SYMBOL : text'. XBRL rows have the form
    'Company SYMBOL : Category-XBRL Company has informed ...' (two parts). Header line skipped."""
    out = []
    for line in text.splitlines()[1:]:
        parts = [x.strip() for x in line.split(" : ", 2)]
        if len(parts) < 2 or not parts[0]:
            continue
        sym = parts[0].split()[-1]
        cat = parts[1]
        if cat.endswith(" " + sym):
            cat = cat[: -len(sym) - 1].strip()
        body = " ".join((parts[2] if len(parts) == 3 else "").replace(" ", " ").replace("Â", " ").split())
        out.append({"symbol": sym, "category": cat, "text": body, "file_date": file_date, "source": "nse_archive_pr_an"})
    return out


def classify_event(category: str, text: str = "") -> list[str]:
    s = f"{category} {text}".lower()
    if re.search(EVENT_EXCLUDE, s):
        return []
    return [k for k, rx in EVENT_KINDS if re.search(rx, s)]


def held_name_events(an_rows, bm_rows, names, today: str, lookback_days: int = EVENT_LOOKBACK_DAYS) -> dict:
    """{symbol: [{date, kind, text, source}]} for symbols in ``names``: announcements filed in the last
    ``lookback_days`` (just announced) and board meetings dated today or later whose purpose is material (pending).
    Results meetings are not repeated here: the results-within-5-sessions rule already reads bm."""
    lo = str((pd.Timestamp(today) - pd.Timedelta(days=lookback_days)).date())
    want = set(names)
    out: dict[str, list] = {}
    for x in an_rows or []:
        if x["symbol"] not in want or not (lo <= x["file_date"] <= today):
            continue
        for k in classify_event(x["category"], x["text"]):
            e = {"date": x["file_date"], "kind": k, "status": "announced",
                 "text": (x["category"] + (": " + x["text"] if x["text"] else ""))[:240], "source": x["source"]}
            if e not in out.setdefault(x["symbol"], []):
                out[x["symbol"]].append(e)
    for x in bm_rows or []:
        if x["symbol"] not in want:
            continue
        d = pd.to_datetime(x["bm_date"], format="%d-%b-%Y", errors="coerce")
        if pd.isna(d) or str(d.date()) < today:
            continue
        for k in classify_event(x["purpose"]):
            e = {"date": str(d.date()), "kind": k, "status": "pending board meeting",
                 "text": f"board meeting {d.date()}: {x['purpose']}"[:240], "source": "nse_archive_pr_bm"}
            if e not in out.setdefault(x["symbol"], []):
                out[x["symbol"]].append(e)
    for v in out.values():
        v.sort(key=lambda e: (e["date"], e["kind"]))
    return out


def event_flag_lines(events: list[dict]) -> list[str]:
    return [f"{e['kind'].replace('_', ' ')} ({e['status']} {e['date']}): {e['text']}" for e in events]


def called_names(rows) -> list[dict]:
    """Issued calls whose entry window is still open (CALLED, not yet held)."""
    return [{"id": r["id"], "ticker": r["ticker"]} for r in rows or [] if r.get("state") == "WINDOW_OPEN"]


# ----------------------------------------------------------------------------------------------- the scan
def scan(today: str, positions: list[dict], book_meta: dict, *, prices: dict | None, tri: list | None,
         surveillance: dict | None, results_cal: dict | None, ca_events: dict | None, calendar,
         marks: dict | None = None, sources: dict | None = None, ca_exits: list[dict] | None = None,
         events: dict | None = None, called: list[dict] | None = None, events_missing: bool = False) -> dict:
    """Pure: every input is passed in. marks {ticker: {date, close, prev_close, high, low}} from the exchange
    bhavcopy for the scan date, None when unreachable (PRIMARY for the mark); prices {ticker: daily OHLCV} from the
    vendor (history for ATR13 and the corporate-action basis check, and the flagged fallback mark);
    results_cal {ticker: [event dates]} or None
    when unreachable; ca_events {ticker: [{ex_date, kind}]} or None when unreachable; calendar(a, b) -> the
    NSE sessions in (a, b]. Returns the dated scan entry."""
    sources = dict(sources or {})
    missing_global = []
    if prices is None:
        missing_global.append("vendor prices")
    if marks is None:
        missing_global.append("bhavcopy")
    if results_cal is None:
        missing_global.append("results calendar")
    if ca_events is None:
        missing_global.append("corporate actions")
    surv_ok = bool(surveillance and (surveillance.get("lists") or surveillance.get("bands")))
    surv_last = max(list((surveillance or {}).get("lists") or {}) + list((surveillance or {}).get("bands") or {}),
                    default=None)
    if not surv_ok:
        missing_global.append("surveillance record")
    elif sessions_after(surv_last, today, calendar) > SURV_STALE_SESSIONS:
        missing_global.append(f"surveillance record stale (last {surv_last})")
    sources.update({"surveillance_last": surv_last, "book_log_as_of": book_meta.get("as_of")})
    book_stale = (book_meta.get("as_of") is None or
                  (pd.Timestamp(today) - pd.Timestamp(book_meta["as_of"])).days > LOG_STALE_DAYS)
    lists = (surveillance or {}).get("lists") or {}
    lkeys = sorted(lists)
    rows = []
    for p in positions:
        t = p["ticker"]
        red, amber, info = [], [], []
        dm = list(missing_global)             # data missing: reported ONCE per source at book level, with a count
        if p["book"] == "10L" and book_stale:
            dm.append(f"book holdings log stale (as of {book_meta.get('as_of')})")
        df = (prices or {}).get(t) if prices is not None else None
        row = {k2: p.get(k2) for k2 in ("book", "id", "ticker", "entry_date", "entry", "stop", "shares", "sector")}
        last = prev = hi = lo = last_d = None
        mk = (marks or {}).get(t)
        if mk and str(mk.get("date"))[:10] == today and _f(mk.get("close")):
            last_d, last, prev = today, float(mk["close"]), _f(mk.get("prev_close"))
            hi, lo, src = _f(mk.get("high")), _f(mk.get("low")), "bhavcopy"
        else:
            if marks is not None:
                dm.append("bhavcopy row for the name")
            vd, k = bar_on_or_before(df, today)
            src = None
            if k is not None:
                last_d, last = vd, float(df["Close"].iloc[k])
                prev = float(df["Close"].iloc[k - 1]) if k >= 1 else None
                hi, lo, src = float(df["High"].iloc[k]), float(df["Low"].iloc[k]), "vendor"
                info.append("mark: vendor fallback (no exchange bhavcopy row for the scan date)")
                if sessions_after(vd, today, calendar) > 0:
                    dm.append("marks stale")
            elif prices is not None:
                dm.append("vendor price history")
        row["mark_source"] = src
        # corporate action since entry: the vendor's history is split/bonus-adjusted, the record's entry is not.
        # When the vendor close on the entry date sits a standard bonus/split factor away from the entry, the
        # entry, stop and shares are restated on the vendor's basis for this report (never in the record).
        p = dict(p)
        _, ke = bar_on_or_before(df, p["entry_date"])
        if ke is not None:
            ratio = float(df["Close"].iloc[ke]) / p["entry"]
            if abs(ratio - 1) > 0.20:
                from nq.data.ca_engine import match_standard
                m = match_standard(ratio)
                if m:
                    f = m[2]
                    p["entry"], p["stop"] = p["entry"] * f, (p["stop"] * f if p.get("stop") is not None else None)
                    p["shares"] = p["shares"] / f if p.get("shares") is not None else None
                    amber.append(f"corporate action since entry ({m[0]} {m[1]}): entry, stop and shares restated "
                                 f"x{f:.4g} on the vendor's adjusted basis for this report; the record is unadjusted")
                    row.update({"entry": _r(p["entry"], 4), "stop": _r(p["stop"], 4), "shares": _r(p["shares"], 4),
                                "basis_factor": _r(f, 6)})
                else:
                    amber.append(f"price basis mismatch: vendor close at entry / entry = {ratio:.3f}, no standard "
                                 "bonus or split matches; P&L not comparable")
        a_entry = atr13(df, p["entry_date"]) if df is not None else None
        a_now = atr13(df, today) if df is not None else None
        stop = p.get("stop")
        unit = None
        if stop is not None:
            unit = max(p["entry"] - stop, a_entry or 0.0)
            if a_entry is None and df is not None:
                info.append("ATR13 unavailable at entry: unit = stop distance")
        else:
            dm.append("stop")
        row.update({"last_date": last_d, "last_close": _r(last), "unit": _r(unit, 4)})
        if last is not None:
            sh = p.get("shares")
            row["pnl_inr"] = _r(sh * (last - p["entry"])) if sh is not None else None
            row["pnl_pct"] = _r(100 * (last / p["entry"] - 1), 3)
            row["open_r"] = _r((last - p["entry"]) / unit, 3) if unit and unit > 0 else None
            b = tri_return(tri or [], p["entry_date"], last_d) if tri else None
            row["excess_pct"] = _r(row["pnl_pct"] - b, 3) if b is not None else None
            if b is None:
                info.append("benchmark unavailable: excess return not computed")
            if stop is not None:
                row["stop_dist_pct"] = _r(100 * (last - stop) / last, 3)
                row["stop_dist_atr"] = _r((last - stop) / a_now, 3) if a_now else None
            if row.get("open_r") is not None and row["open_r"] <= LOSS_RED_R:
                red.append(f"open loss {row['open_r']:.2f}R, beyond {abs(LOSS_RED_R)}R (gap through the stop)")
            # lower-circuit lock today: a one-price bar at or below the band floor
            band, _ = band_on(surveillance or {}, t, today)
            bnd = band if band is not None else BAND_DEFAULT
            if last_d == today and prev and hi is not None and hi == lo and last <= prev * (1 - bnd) * 1.0005:
                red.append(f"lower circuit locked today ({bnd:.0%} band{'' if band is not None else ', assumed'})")
        # surveillance stage since entry
        if surv_ok and lkeys:
            at_entry = [x for x in lkeys if x <= p["entry_date"]]
            base_key = at_entry[-1] if at_entry else lkeys[0]
            s0, s1 = surv_stage(lists[base_key], t), surv_stage(lists[lkeys[-1]], t)
            row["surveillance_stage"] = {"base": s0, "base_list": base_key, "now": s1, "now_list": lkeys[-1]}
            if not at_entry:
                info.append(f"surveillance baseline is the first list ({base_key}), after entry")
            if s1 > s0:
                red.append(f"surveillance stage up since entry ({s0} -> {s1})")
        # price band change
        b_now, k_now = band_on(surveillance or {}, t, today)
        b_prev, k_prev = band_on(surveillance or {}, t, k_now or today, before=True) if k_now else (None, None)
        row["band_pct"] = _r(100 * b_now, 2) if b_now is not None else None
        if b_now is not None and b_prev is not None and b_now != b_prev:
            (amber if b_now < b_prev else info).append(
                f"price band {'cut' if b_now < b_prev else 'widened'} {b_prev:.0%} -> {b_now:.0%} ({k_prev} -> {k_now})")
        # results within 5 sessions
        if results_cal is not None:
            evs = [e if isinstance(e, dict) else {"date": e, "source": None} for e in results_cal.get(t, [])]
            nxt = sorted(e["date"] for e in evs if e["date"] >= today)
            row["next_results"] = nxt[0] if nxt else None
            row["next_results_source"] = next((e["source"] for e in evs if nxt and e["date"] == nxt[0]), None)
            if nxt and sessions_after(today, nxt[0], calendar) <= RESULTS_WINDOW:
                amber.append(f"results on {nxt[0]} (within {RESULTS_WINDOW} sessions)")
        # corporate actions
        if ca_events is not None:
            ev = sorted((e for e in ca_events.get(t, []) if e["ex_date"] >= today), key=lambda e: e["ex_date"])
            row["next_ca"] = ev[0] if ev else None
            for e in ev:
                n = sessions_after(today, e["ex_date"], calendar)
                (red if n <= CA_RED_WINDOW else info).append(f"{e['kind']} ex-date {e['ex_date']} ({n} sessions)")
        # material corporate events (A2, report-only). events_missing = the announcements feed was unreachable.
        if events_missing:
            dm.append("announcements feed")
        elif events is not None:
            row["events"] = events.get(t, [])
            amber.extend(f"event: {x}" for x in event_flag_lines(row["events"]))
        if p.get("ca_record"):
            # Part A1 (owner 2026-12-08): a held name frozen by the corporate-action hold is RED; unless a source
            # confirms the event first, it exits at the next weekly close as 'pending CA confirmation'.
            red.append("corporate-action hold on the issued-call record: exits at the next weekly close "
                       "unless the event is confirmed")
        info.append("pledge: no feed")
        row["flags"] = {"red": red, "amber": amber, "info": info}
        row["data_missing"] = sorted(set(dm))
        row["level"] = "RED" if red else "AMBER" if (amber or dm) else "GREEN"
        rows.append(row)
    # book level
    eq = book_meta.get("equity")
    book_rows = [r for r in rows if r["book"] == "10L"]
    risk = {}
    sect = {}
    for r in book_rows:
        if r.get("unit") is None or r.get("shares") is None:
            continue
        v = r["shares"] * r["unit"]
        risk[r["ticker"]] = risk.get(r["ticker"], 0.0) + v
        sect[r.get("sector") or "unknown"] = sect.get(r.get("sector") or "unknown", 0.0) + v
    book = {"equity_inr": _r(eq), "as_of": book_meta.get("as_of"), "n_positions": len(book_rows)}
    book_red = []
    if eq:
        book["heat_pct"] = _r(100 * sum(risk.values()) / eq, 3)
        if risk:
            n, v = max(risk.items(), key=lambda kv: kv[1])
            book["largest_name"] = {"ticker": n, "risk_pct": _r(100 * v / eq, 3)}
            c, v = max(sect.items(), key=lambda kv: kv[1])
            book["largest_cluster"] = {"cluster": c, "risk_pct": _r(100 * v / eq, 3), "basis": "sector"}
        if book["heat_pct"] > HEAT_RED_PCT:
            book_red.append(f"book heat {book['heat_pct']:.2f}% > {HEAT_RED_PCT:.0f}%")
    for x in ca_exits or []:
        book_red.append(f"{x['ticker']} exited {x['exit_date']} at {x['exit_price']} as pending corporate-action "
                        "confirmation (interim hold cap): confirm the event or review the exit")
    miss: dict[str, int] = {}
    for r in rows:
        for m in r["data_missing"]:
            miss[m] = miss.get(m, 0) + 1
    book["data_missing"] = dict(sorted(miss.items()))
    book["flags"] = {"red": book_red,
                     "amber": [f"data missing: {m} ({n} of {len(rows)} rows)" for m, n in sorted(miss.items())]}
    book["level"] = "RED" if book_red else ("AMBER" if (not eq or book_stale or miss) else "GREEN")
    counts = {lv: sum(1 for r in rows if r["level"] == lv) for lv in ("RED", "AMBER", "GREEN")}
    red_names = sorted({r["ticker"] for r in rows if r["level"] == "RED"})
    level = "RED" if (red_names or book_red) else ("AMBER" if counts["AMBER"] or book["level"] == "AMBER" else "GREEN")
    called_rows = []
    for c in called or []:
        ev = None if events_missing else (events or {}).get(c["ticker"], [])
        called_rows.append({"id": c["id"], "ticker": c["ticker"], "events": ev,
                            "level": "AMBER" if (ev or ev is None) else "GREEN",
                            "flags": {"amber": ([f"event: {x}" for x in event_flag_lines(ev)] if ev
                                                else (["data missing: announcements feed"] if ev is None else []))}})
    if level == "GREEN" and any(c["level"] == "AMBER" for c in called_rows):
        level = "AMBER"
    return {"date": today, "level": level, "counts": counts, "red_names": red_names, "book": book,
            "positions": rows, "called": called_rows, "sources": sources}


# ----------------------------------------------------------------------------------------------- exit stage
# Swing desk step 2 (owner 2026-12-17, design module 6): which exit stage each issued call is in. DISPLAY ONLY: it
# never changes a level, a flag colour, an exit or a size. The stage is READ from the Saturday held card, which the
# live code writes (run_bhanushali_cron._exit_plan / _exit_stage); nothing here re-implements the exit rule. Today's
# mark only places the price against the card's next level, in DESIGNED R (card entry minus card stop, the unit the
# card's levels are built from), which is kept apart from the hybrid `open_r` above.
STAGE_FRACTION_TOL = 0.01


def exit_stage_for(row: dict, card: dict | None, trade: dict | None) -> dict:
    """{stage, next, next_level, r_to_level, fraction_remaining, checks}. r_to_level = (level - mark) / designed R:
    how far price must still rise to reach a target or arm level; for the runner floor (44-week SMA at the Saturday
    scan) it is negative, the cushion above the floor."""
    out = {"stage": None, "next": None, "next_level": None, "r_to_level": None, "fraction_remaining": None,
           "bought_date": None, "card_generated_at": None, "checks": []}
    frac_tr = None
    if trade and _f(trade.get("sh0")):
        frac_tr = _r(float(trade.get("remaining_shares") or 0) / float(trade["sh0"]), 4)
        booked = sum(float(t.get("fraction_of_original") or 0) for t in trade.get("tranches") or [])
        if booked > 1 + STAGE_FRACTION_TOL:
            out["checks"].append(f"tranche record books {booked:.2f} of the original (above 1)")
    if not card or not card.get("exit_stage") or not card.get("exit_plan"):
        out["stage"] = "n/a (no Saturday card for this call)"
        out["fraction_remaining"] = frac_tr
        return out
    es, plan = card["exit_stage"], card["exit_plan"]
    out["bought_date"] = card.get("bought_date")
    out["card_generated_at"] = card.get("_generated_at")
    out["fraction_remaining"] = es.get("fraction_remaining")
    if frac_tr is not None and es.get("fraction_remaining") is not None \
            and abs(frac_tr - float(es["fraction_remaining"])) > STAGE_FRACTION_TOL:
        out["checks"].append(f"card holds {es['fraction_remaining']:.2f}, tranche record holds {frac_tr:.2f}")
    tr = {t.get("type"): t for t in plan.get("tranches") or []}
    entry, stop = _f(card.get("entry")), _f(card.get("stop"))
    unit = (entry - stop) if entry is not None and stop is not None and entry > stop else None
    if unit and row.get("entry") and abs(float(row["entry"]) / entry - 1) > 0.01:
        out["checks"].append("card entry and report entry differ by more than 1% (price basis): distance not shown")
        unit = None
    pend = es.get("pending_exit")
    level = None
    if pend:
        out["stage"] = "exit pending"
        out["next"] = f"{pend.get('kind')} exit ({pend.get('reason')}), {pend.get('fills')}"
    elif not es.get("target_booked") and "target" in tr:
        out["stage"] = "1 of 3: full position"
        level = _f(tr["target"].get("level"))
        out["next"] = "sell the target tranche at the +2R resting limit"
    elif not es.get("pattern_booked") and "pattern" in tr:
        out["stage"] = "2 of 3: target booked"
        level = _f(tr["pattern"].get("arm"))
        last = _f(row.get("last_close"))
        armed = last is not None and level is not None and last >= level
        out["next"] = ("pattern tranche ARMED: sells on a blow-off week (Saturday scan)" if armed
                       else "pattern tranche arms at +2.5R")
    elif "runner" in tr:
        out["stage"] = "3 of 3: runner"
        level = _f(tr["runner"].get("level"))
        out["next"] = "runner exits on a weekly close below the 44-week SMA (level as of the Saturday scan)"
    else:
        out["stage"] = "unrecognised card exit plan"
    out["next_level"] = _r(level)
    last = _f(row.get("last_close"))
    if out["stage"].startswith("1 of 3") and level is not None and last is not None and last >= level:
        out["next"] = "target level reached since the card: the +2R limit has likely filled; the record updates Saturday"
    if pend:
        out["next"] += " (as of the Saturday card; the record updates Saturday)"
    if level is not None and last is not None and unit:
        out["r_to_level"] = _r((level - last) / unit, 3)
    return out


def attach_exit_stages(entry: dict, cards_doc: dict | None, tranches_doc: dict | None) -> dict:
    """Adds row['exit_stage'] to every issued-call row of a finished scan entry. Display only: no level or flag
    changes. Cards are matched on (ticker, bought_date == entry_date), tranches on trade_id 'TICKER:entry_date'."""
    gen = (cards_doc or {}).get("generated_at")
    cards = {(c.get("ticker"), str(c.get("bought_date"))[:10]): {**c, "_generated_at": gen}
             for c in (cards_doc or {}).get("signals") or [] if c.get("exit_stage")}
    trades = {t.get("trade_id"): t for t in (tranches_doc or {}).get("trades") or []}
    n = mism = 0
    for row in entry.get("positions") or []:
        if row.get("book") != "call":
            continue
        k = (row.get("ticker"), str(row.get("entry_date"))[:10])
        row["exit_stage"] = exit_stage_for(row, cards.get(k), trades.get(f"{k[0]}:{k[1]}"))
        n += 1
        mism += bool(row["exit_stage"]["checks"])
    entry["exit_stage_meta"] = {"cards_generated_at": (cards_doc or {}).get("generated_at"),
                                "tranches_as_of": (tranches_doc or {}).get("as_of"), "calls": n,
                                "calls_with_check_notes": mism, "display_only": True}
    return entry


# ----------------------------------------------------------------------------------------------- output
def write(entry: dict, path: Path = OUT) -> dict:
    """Append-safe and idempotent: entries are keyed by date; a re-run on the same day replaces that day's entry
    and leaves every other day untouched."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - first run
        doc = {}
    doc["_doc"] = ("Daily end-of-day risk scan, report-only (scripts/eod_risk_scan.py; owner 2026-12-03). One entry "
                   "per scan date. Never drives an exit, a stop, a size or any live action.")
    doc["schema_version"] = SCHEMA
    scans = doc.get("scans") or {}
    scans[entry["date"]] = entry
    doc["scans"] = dict(sorted(scans.items()))
    Path(path).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return doc


def issue_body(entry: dict) -> str:
    lines = [f"End-of-day risk scan for {entry['date']}: **RED**. Report-only; no action is taken by the system.", ""]
    for r in entry["positions"]:
        if r["level"] == "RED":
            lines.append(f"- **{r['ticker']}** ({r['book']}, {r['id']}): " + "; ".join(r["flags"]["red"]))
    for f in entry["book"]["flags"]["red"]:
        lines.append(f"- **book**: {f}")
    lines += ["", "Source: `results/daily_risk_scan.json`. This issue closes itself when a later scan has no RED."]
    return "\n".join(lines)


def sync_issue(entry: dict, gh=None) -> str:
    """Opens or updates one 'RED risk flags <date>' issue on RED; closes any open one when there is no RED.
    gh(args) -> stdout runs the GitHub CLI (injectable for tests). Returns what it did."""
    gh = gh or (lambda args: subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout)
    found = json.loads(gh(["issue", "list", "--state", "open", "--search", f'"{ISSUE_PREFIX}" in:title',
                           "--json", "number,title", "--limit", "20"]) or "[]")
    found = [i for i in found if str(i.get("title", "")).startswith(ISSUE_PREFIX)]
    title = f"{ISSUE_PREFIX} {entry['date']}"
    if entry["level"] == "RED":
        if found:
            gh(["issue", "edit", str(found[0]["number"]), "--title", title, "--body", issue_body(entry)])
            return f"updated #{found[0]['number']}"
        gh(["issue", "create", "--title", title, "--body", issue_body(entry)])
        return "opened"
    for i in found:
        gh(["issue", "close", str(i["number"]), "--comment", f"Closed by the {entry['date']} scan: no RED flags."])
    return f"closed {len(found)}" if found else "none"


# ----------------------------------------------------------------------------------------------- live inputs
def _sector_of():
    try:
        from config import SECTOR_MAP
    except Exception:  # noqa: BLE001
        SECTOR_MAP = {}
    return lambda t: SECTOR_MAP.get(t) or SECTOR_MAP.get(f"{t}.NS") or "unknown"


PR_LOOKBACK_DAYS = 30     # an intimation (bm) or a record date (bc) is published days to weeks before the event


def fetch_pr_feeds(today: str, lookback_days: int = PR_LOOKBACK_DAYS, session=None, with_an: bool = False):
    """(bm_rows, bc_rows, note) from the exchange's daily PR zip on the ARCHIVE host (the host Actions reaches for the
    bhavcopy; owner route (i), 2026-12-03). Each session's zip carries bmDDMMYYYY.txt (board-meeting intimations
    made that day: symbol, meeting date, purpose) and bcDDMMYYYY.csv (record / ex-dates announced: series, symbol,
    ex-date, purpose). The last ``lookback_days`` of zips together give the forward calendar. Read in memory only:
    nothing cached or written. Same host, headers and politeness as nq.data.bhavcopy (<= 2 requests a second, stop
    after 10 minutes of 403s). (None, None, note) when no zip could be read."""
    import io
    import zipfile

    from nq.data import bhavcopy as BC
    pol = BC._Polite(session)
    end = pd.Timestamp(today)
    bm, bc, an, got, days = [], [], [], 0, 0
    an_lo = str((end - pd.Timedelta(days=EVENT_LOOKBACK_DAYS)).date())
    for ts in pd.bdate_range(end - pd.Timedelta(days=lookback_days), end):
        days += 1
        try:
            code, body = pol.get(f"{BC.HOST}/archives/equities/bhavcopy/pr/PR{ts:%d%m%y}.zip")
        except BC.SourceBlocked as exc:
            print(f"::warning::archive PR zips blocked ({exc})", flush=True)
            break
        if code != 200 or body[:2] != b"PK":
            continue
        got += 1
        z = zipfile.ZipFile(io.BytesIO(body))
        for n in z.namelist():
            low = n.split("/")[-1].lower()
            if low.startswith("bm"):
                for line in z.read(n).decode("latin1").splitlines()[1:]:
                    parts = [x.strip() for x in line.split(" : ", 2)]
                    if len(parts) == 3 and parts[0]:
                        bm.append({"symbol": parts[0].split()[-1], "bm_date": parts[1], "purpose": parts[2],
                                   "file_date": str(ts.date())})
            elif low.startswith("an") and with_an and str(ts.date()) >= an_lo:
                an.extend(parse_an(z.read(n).decode("latin1"), str(ts.date())))
            elif low.startswith("bc"):
                df = pd.read_csv(io.BytesIO(z.read(n)), dtype=str)
                for r in df[df["SERIES"].str.strip() == "EQ"].itertuples(index=False):
                    bc.append({"symbol": r.SYMBOL.strip(), "exDate": r.EX_DT, "subject": str(r.PURPOSE).strip(),
                               "file_date": str(ts.date())})
    note = f"{got}/{days} PR zips"
    if with_an:      # (A2) the announcements of the last EVENT_LOOKBACK_DAYS ride along in the same zips
        return (bm, bc, an, note) if got else (None, None, None, note)
    return (bm, bc, note) if got else (None, None, note)


def results_from_bm(bm_rows, start: str, end: str) -> dict:
    """{symbol: [{date, source}]} of board meetings whose purpose names results, meeting date in [start, end].
    A later intimation for the same symbol and purpose replaces nothing: every distinct date is kept [assumed:
    a postponement is a new intimation; the old date stays until it passes]."""
    out: dict[str, list] = {}
    for x in bm_rows or []:
        d = pd.to_datetime(x["bm_date"], format="%d-%b-%Y", errors="coerce")
        if "result" in x["purpose"].lower() and not pd.isna(d) and start <= str(d.date()) <= end:
            e = {"date": str(d.date()), "source": "nse_archive_pr_bm"}
            if e not in out.setdefault(x["symbol"], []):
                out[x["symbol"]].append(e)
    return out


def ca_from_rows(rows, start: str, end: str, source: str) -> dict:
    """{symbol: [{ex_date, kind, source}]} of share-count or price events with ex-date in [start, end], classified
    by nq.data.ca_engine.parse_announcement (the CA engine's own classifier; NONE purposes dropped)."""
    from nq.data import ca_engine as E
    out: dict[str, list] = {}
    for x in rows or []:
        a = E.parse_announcement(x.get("subject"))
        d = E._exdate(x.get("exDate"))
        if a["kind"] != "NONE" and x.get("symbol") and not pd.isna(d) and start <= str(d.date()) <= end:
            e = {"ex_date": str(d.date()), "kind": a["kind"], "source": source}
            if e not in out.setdefault(str(x["symbol"]).strip(), []):
                out[str(x["symbol"]).strip()].append(e)
    return out


def fetch_results_calendar_api(start: str, end: str):
    """FALLBACK: {symbol: [{date, source}]} from NSE's www board-meetings API (refused from Actions on 2026-12-03:
    HTTP 403, diag-feed-probe run 47246953524). None when unreachable."""
    import requests
    hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
           "Referer": "https://www.nseindia.com/", "Accept": "application/json, text/plain, */*"}
    url = ("https://www.nseindia.com/api/corporate-board-meetings?index=equities&from_date={f}&to_date={t}"
           .format(f=pd.Timestamp(start).strftime("%d-%m-%Y"), t=pd.Timestamp(end).strftime("%d-%m-%Y")))
    try:
        s = requests.Session()
        s.get("https://www.nseindia.com/companies-listing/corporate-filings-board-meetings", headers=hdr, timeout=25)
        r = s.get(url, headers=hdr, timeout=30)
        if r.status_code != 200:
            return None
        j = r.json()
        rec = j if isinstance(j, list) else j.get("data", [])
    except Exception:  # noqa: BLE001 - unreachable is a recorded state
        return None
    rows = [{"symbol": str(x.get("bm_symbol") or "").strip(), "bm_date": x.get("bm_date") or "",
             "purpose": f"{x.get('bm_purpose') or ''} {x.get('bm_desc') or ''}"} for x in rec if x.get("bm_symbol")]
    out = results_from_bm(rows, start, end)
    for v in out.values():
        for e in v:
            e["source"] = "nse_api_board_meetings"
    return out


def fetch_ca_events_api(start: str, end: str):
    """FALLBACK: {symbol: [{ex_date, kind, source}]} from NSE's www corporate-actions API (refused from Actions on
    2026-12-03). None when unreachable."""
    from nq.data import ca_engine as E
    rows, ok, _ = E.fetch_announcements(start, end)
    return ca_from_rows(rows, start, end, "nse_api_corporate_actions") if ok else None


def fetch_calendars(today: str, horizon: str, pr=None, api_results=None, api_ca=None):
    """(results_cal, ca_events, sources): the archive-host PR zips first (route (i)); the www APIs only for a feed the
    archive could not give. Each event carries its source; ``sources`` names the one used per feed."""
    bm, bc, note = (pr or fetch_pr_feeds)(today)
    rc = results_from_bm(bm, today, horizon) if bm is not None else None
    ca = ca_from_rows(bc, today, horizon, "nse_archive_pr_bc") if bc is not None else None
    src = {"results_calendar": "nse_archive_pr_bm" if rc is not None else None,
           "corporate_actions": "nse_archive_pr_bc" if ca is not None else None, "pr_zips": note}
    if rc is None:
        rc = (api_results or fetch_results_calendar_api)(today, horizon)
        src["results_calendar"] = "nse_api_board_meetings" if rc is not None else None
    if ca is None:
        ca = (api_ca or fetch_ca_events_api)(today, horizon)
        src["corporate_actions"] = "nse_api_corporate_actions" if ca is not None else None
    return rc, ca, src


def fetch_marks(today: str, tickers, session=None):
    """{ticker: {date, close, prev_close, high, low}} from the exchange's own bhavcopy for the scan date (the #226
    feed, nq.data.bhavcopy: same host, headers and politeness). Read in memory only: nothing is cached or written.
    None when the file is not served (holiday, not yet published, stale copy) or the host refuses."""
    from datetime import date as _date
    from nq.data import bhavcopy as BC
    d = _date.fromisoformat(today)
    try:
        pol = BC._Polite(session)
        u = BC.urls(d)
        code, body = pol.get(u["full"])
        if code == 200 and body[:6] == b"SYMBOL":
            kind, df = BC._dated("full", BC.parse_full(body, d), d)
        else:
            code, cm = pol.get(u["cm"])
            kind, df = (BC._dated("legacy", BC.parse_legacy(cm, None, d), d) if code == 200 and cm[:2] == b"PK"
                        else ("no_file", None))
    except Exception as exc:  # noqa: BLE001 - unreachable is a recorded state; the scan fails open
        print(f"::warning::bhavcopy unreachable ({type(exc).__name__}: {exc})", flush=True)
        return None
    if df is None:
        print(f"::warning::bhavcopy for {today}: {kind}", flush=True)
        return None
    want = set(tickers)
    df = df[df["symbol"].isin(want) & df["series"].isin(["EQ", "BE", "BZ", "SM", "ST"])]
    df = df.assign(_o=df["series"].map({"EQ": 0}).fillna(1)).sort_values("_o").drop_duplicates("symbol")
    return {r.symbol: {"date": today, "close": r.close, "prev_close": r.prev_close, "high": r.high, "low": r.low,
                       "series": r.series} for r in df.itertuples()}


TRI_URL = "https://www.niftyindices.com/BackPage/getTotalReturnIndexString"


def fetch_tri_live(name: str, start: str, end: str, session=None) -> list[tuple[str, float]] | None:
    """[(date, tri)] from niftyindices' /BackPage/ endpoint: the one pipelines/lifecycle/update_records.update_tri
    uses, which answers GitHub Actions (diag-feed-probe run 47250120765, 2026-12-03: JSON for Midcap 150 and
    Momentum 50). The older /Backpage.aspx/ endpoint this scan used returns HTML there. In memory only. None on
    failure."""
    import json as _json

    import requests
    h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
         "Accept": "application/json, text/javascript, */*; q=0.01", "Content-Type": "application/json; charset=utf-8",
         "X-Requested-With": "XMLHttpRequest", "Origin": "https://www.niftyindices.com",
         "Referer": "https://www.niftyindices.com/reports/historical-data"}
    try:
        s = session or requests.Session()
        s.get("https://www.niftyindices.com/reports/historical-data", headers=h, timeout=30)
        cinfo = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (
            name, pd.Timestamp(start).strftime("%d-%b-%Y"), pd.Timestamp(end).strftime("%d-%b-%Y"), name)
        r = s.post(TRI_URL, headers=h, data=_json.dumps({"cinfo": cinfo}), timeout=60)
        rows = _json.loads(r.text)
        if isinstance(rows, dict) and "d" in rows:
            rows = _json.loads(rows["d"])
        return [(str(pd.to_datetime(x["Date"], format="%d %b %Y").date()), float(x["TotalReturnsIndex"]))
                for x in rows if x.get("TotalReturnsIndex") not in (None, "", "-")]
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::TRI fetch failed ({type(exc).__name__}); using the committed series", flush=True)
        return None


def fetch_tri(today: str):
    """The committed Nifty Midcap 150 TRI series, topped up in memory from niftyindices (fetch_tri_live). The source
    used is left on ``fetch_tri.last_source`` for the scan's sources block."""
    import call_metrics as CM
    tri = CM.load_tri()
    live = fetch_tri_live("NIFTY MIDCAP 150", str((pd.Timestamp(today) - pd.Timedelta(days=200)).date()), today)
    if live:
        have = dict(tri)
        have.update(live)
        tri = sorted(have.items())
        fetch_tri.last_source = "niftyindices_backpage"
    else:
        fetch_tri.last_source = "committed_csv"
    return tri


def _load_json(path: Path) -> dict | None:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - display only: a missing file leaves the stage column empty
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="scan date (default: today IST)")
    ap.add_argument("--no-issue", action="store_true", help="do not touch the GitHub issue")
    ap.add_argument("--no-write", action="store_true", help="print the summary only")
    a = ap.parse_args(argv)
    from nq.data import surveillance as SV
    from nq.data import trading_calendar as TC
    from nq.data.ohlcv import download_ohlcv
    today = a.date or str(TC.today_ist())
    sector_of = _sector_of()
    log = pd.read_csv(POSITION_LOG) if POSITION_LOG.exists() else None
    book, meta = book_positions(log, sector_of)
    rows = json.loads(ISSUED.read_text(encoding="utf-8")).get("rows") if ISSUED.exists() else []
    calls = call_positions(rows, sector_of)
    positions = book + calls
    tickers = sorted({p["ticker"] for p in positions})
    try:
        start = str((pd.Timestamp(today) - pd.Timedelta(days=400)).date())
        prices = download_ohlcv(tickers, start=start, end=today, min_bars=1) or {}      # end is inclusive there
    except Exception as exc:  # noqa: BLE001 - fail-open: every position goes AMBER
        print(f"::warning::price download failed ({type(exc).__name__}: {exc})", flush=True)
        prices = None
    cal = lambda x, y: TC.sessions_between(x, y)  # noqa: E731
    horizon = str((pd.Timestamp(today) + pd.Timedelta(days=14)).date())
    marks = fetch_marks(today, tickers)
    bm, bc, an, pr_note = fetch_pr_feeds(today, with_an=True)
    rc, ca, feed_src = fetch_calendars(today, horizon, pr=lambda _d: (bm, bc, pr_note))
    called = called_names(rows)
    events = (held_name_events(an, bm, tickers + [c["ticker"] for c in called], today) if an is not None else None)
    feed_src["announcements"] = "nse_archive_pr_an" if an is not None else None
    surv = SV.load_record()
    reach = {"bhavcopy": marks is not None, "vendor_prices": prices is not None, "results_calendar": rc is not None,
             "corporate_actions": ca is not None, "announcements": an is not None,
             "surveillance_record": bool(surv.get("lists") or surv.get("bands"))}
    tri = fetch_tri(today)
    feed_src["tri"] = getattr(fetch_tri, "last_source", None)
    entry = scan(today, positions, meta, prices=prices, marks=marks, tri=tri, surveillance=surv,
                 results_cal=rc, ca_events=ca, calendar=cal, sources={"reachable": reach, "feeds": feed_src},
                 ca_exits=ca_pending_exits(rows, today), events=events, called=called,
                 events_missing=events is None)
    try:                     # display only: a bad card or tranche field must never stop the save or the RED issue
        attach_exit_stages(entry, _load_json(CARDS), _load_json(TRANCHES))
    except Exception as exc:  # noqa: BLE001 - fail-open
        print(f"::warning::exit-stage column skipped ({type(exc).__name__}: {exc})", flush=True)
        entry["exit_stage_meta"] = {"error": f"{type(exc).__name__}", "display_only": True}
    print(json.dumps({"date": entry["date"], "level": entry["level"], "counts": entry["counts"],
                      "sources": entry["sources"], "data_missing": entry["book"].get("data_missing"),
                      "red_names": entry["red_names"], "book": {k: entry["book"].get(k) for k in
                      ("heat_pct", "largest_name", "largest_cluster", "level")}}, indent=1))
    if not a.no_write:
        write(entry)
    if not a.no_issue:
        print("issue:", sync_issue(entry))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
