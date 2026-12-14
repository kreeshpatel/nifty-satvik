"""The issued-calls record: one row per buy card the weekly scan has ever PUBLISHED, and what became of it.

WHY THIS FILE EXISTS. The Research page used to read `signals_history_weekly.json`, which is the signal
ledger's list of FILLS. That file cannot answer "what did we tell people to buy, and how did it go":

  * its `signal_date` is the FILL date (the Monday), not the Friday the card was published;
  * a card whose buy window closed without a fill leaves no row at all, so the page counted only the
    calls that worked out well enough to be bought, and the fill rate was invisible;
  * it carries fills that were never published as a card (weeks with no archived scan).

The source of truth for "issued" is the write-once weekly archive of `signals_today_weekly.json`
(`results/archive/<as_of>[__rerun-...]/`). Every FRESH buy card in any archived snapshot is an issued call.
Each call is joined to the signal ledger's fill (same ticker, entry date inside the card's buy window) and,
if it exited, to the ledger's exit.

THE BOOK. Fills and exits come from the SIGNAL LEDGER — the uncapped book that every card follows
(`signals_history_weekly.json`, `out_all` in the cron). It is the book whose "Bought on" date the cards
print. The ₹10L capital book holds only the subset ₹10L could fund; whether it held the call is reported
alongside (`book_10l_held`) but does not decide the state. In the uncapped book `seats_full` cannot occur;
the reason is kept in the vocabulary for a capped book.

APPEND-ONLY. Rows are keyed `TICKER:issued_date`. A row, once written, is never deleted, and its ISSUED
fields (band, stop, target, window) are frozen at first publication. The OUTCOME fields are refreshed every
scan, because the ledger they come from is itself recomputed from inception; every change of `state` is
appended to `state_history` so a restatement is visible rather than silent.

Formulas (all per share, before costs and tax):
  price_return_pct  = (exit_price or last_price) / fill_price - 1, x100
  dividends_ps      = sum of cash dividends with entry_date < ex_date <= (exit_date or as_of)
                      (data/dividends_post_harvest.csv; a full-position approximation — a partial exit
                      before the ex-date is not netted out)
  total_return_pct  = price_return_pct + dividends_ps / fill_price x100
  r_multiple        = the ledger's own R for a closed call (includes partial exits); None while open
  sessions          = NSE sessions from entry_date to (exit_date or as_of), both inclusive
                      (nq.data.trading_calendar.sessions_between)

    python scripts/issued_calls.py                  # rebuild results/issued_calls.json from committed artifacts
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

OUT_FILE = "issued_calls.json"
DIVIDENDS_FILE = ROOT / "data" / "dividends_post_harvest.csv"
SCHEMA_VERSION = 1

STATES = ("WINDOW_OPEN", "FILLED", "NOT_FILLED", "EXITED")
REASONS = ("outside_band", "no_chase_breached", "seats_full", "guard_refused", "open_at_or_below_stop",
           "pretrade_refused", "unknown",
           # C4 (owner 2026-12-08): reasons only evidence can give, from data/call_reasons_reconstructed.csv
           "filled_then_erased", "published_after_window", "signal_withdrawn")
REASONS_FILE = ROOT / "data" / "call_reasons_reconstructed.csv"
FILLS_FILE = ROOT / "data" / "call_record_fills.csv"
DECISIONS_FILE = "call_decisions.jsonl"      # results/: one row per not-taken call, written once, when it is decided
EXT_CAP = 0.20     # LIVE_DISCIPLINE["ext_cap"] — the fill-time extension refusal ("no chase")

CA_ISSUED_PRICE_FIELDS = ("band_low", "band_high", "card_entry", "stop", "target")
ISSUED_FIELDS = ("ticker", "issued_date", "buy_window_start", "buy_window_end", "band_low", "band_high",
                 "card_entry", "stop", "target", "crs_rank", "ext_pct_over_sma44", "first_seen_in")
import call_metrics as CM  # noqa: E402  (risk-aware display fields; scripts/ is on sys.path when run)
import shadow_sizing as SS  # noqa: E402  (SYS-04 shadow sizing, owner-only fields)
import pretrade_grade as PGL  # noqa: E402  (IDEA-27 shadow pre-trade grade, owner-only fields)
import ca_restate as CR  # noqa: E402  (one CA basis for a card's prices, its fill and its dividends; fault row 33)

OUTCOME_FIELDS = ("state", "not_filled_reason", "not_filled_detail", "entry_date", "fill_price", "exit_date", "exit_price",
                  "exit_reason", "last_price", "price_return_pct", "dividends_ps", "total_return_pct",
                  "r_multiple", "sessions", "corporate_action_pending", "ca_hold", "book_10l_held", "book_10l", "book_10l_exit_unrecorded",
                  # display-only, re-derived every run from the frozen issued fields / this scan's quarantine record
                  "no_chase_price", "vendor_data_quarantined", "window_sessions",
                  # the card's own BUY band and no-chase level (display; the engine's fill band stays band_low/high)
                  "buy_zone_low", "buy_zone_high", "no_chase_above", "sessions_left",
                  # an engine CA hold that the owner reviewed as NOT a corporate action (data/corporate_action_reviews.csv)
                  "ca_hold_reviewed",
                  # prices restated onto the vendor's post-bonus/split basis at the exchange ex-date (owner 2026-12-06,
                  # fault row 33); ca_issued_prices keeps the card's printed values
                  "ca_restated", "ca_issued_prices",
                  # an exit booked on the card's date and the exchange open, not the rebuilt ledger's (owner 2026-12-06)
                  "card_exit",
                  # how the not-filled reason is known: at_decision | reconstructed | classified (C4); and which null
                  # fields were filled from data/call_record_fills.csv (C6)
                  "not_filled_basis", "filled_fields",
                  # owner 2026-12-14 (fault row 41): {mode, evidence} when the fill follows the published card, not the ledger
                  "fill_restated") + CM.FIELDS + CM.HYBRID_FIELDS + SS.SHADOW_FIELDS + PGL.FIELDS


# ── inputs ────────────────────────────────────────────────────────────────────────────────────────────
def load_snapshots(archive_dir: Path) -> list[tuple[str, dict]]:
    """[(label, envelope)] for every archived signals_today_weekly.json, in label (chronological) order."""
    out = []
    if not Path(archive_dir).is_dir():
        return out
    for d in sorted(p for p in Path(archive_dir).iterdir() if p.is_dir()):
        f = d / "signals_today_weekly.json"
        if f.exists():
            out.append((d.name, json.loads(f.read_text(encoding="utf-8"))))
    return out


def load_dividends(path: Path = DIVIDENDS_FILE) -> dict[str, list[tuple[str, float]]]:
    """{symbol: [(ex_date, rupees_per_share)]}. Missing file => no dividends (total == price return)."""
    if not Path(path).exists():
        return {}
    import pandas as pd
    df = pd.read_csv(path, comment="#", dtype={"symbol": str, "ex_date": str})
    out: dict[str, list[tuple[str, float]]] = {}
    for _, r in df.iterrows():
        out.setdefault(str(r["symbol"]).strip(), []).append((str(r["ex_date"]).strip(), float(r["amount"])))
    return out


def issued_cards(snapshots: list[tuple[str, dict]]) -> dict[str, tuple[dict, str]]:
    """{id: (card, first_label)} — every FRESH buy card in any snapshot, frozen at its first appearance."""
    cards: dict[str, tuple[dict, str]] = {}
    for label, env in snapshots:
        for s in (env or {}).get("signals", []) or []:
            if not isinstance(s, dict) or s.get("status") != "FRESH" or s.get("bought_date"):
                continue
            if s.get("tier", "signal") != "signal" or not s.get("signal_date"):
                continue
            key = f"{s['ticker']}:{s['signal_date']}"
            if key not in cards:
                cards[key] = (s, label)
    return cards


# ── calendar ──────────────────────────────────────────────────────────────────────────────────────────
def _sessions(start: str, end: str) -> list[date]:
    from nq.data.trading_calendar import sessions_between
    return sessions_between(start, end, include_start=True, include_end=True)


def _window(card: dict) -> tuple[str, str]:
    """(first, last) NSE session of the buy window: the sessions after the Friday card, up to buy_window_until."""
    ss = _sessions(card["signal_date"], card.get("buy_window_until") or card["signal_date"])
    ss = [d for d in ss if d.isoformat() > card["signal_date"]]
    if not ss:
        return card["signal_date"], card.get("buy_window_until") or card["signal_date"]
    return ss[0].isoformat(), ss[-1].isoformat()


# ── classification ────────────────────────────────────────────────────────────────────────────────────
def classify_not_filled(card: dict, opens: list[tuple[str, float]] | None, w0: str, w1: str) -> str:
    """Why a card's window closed without a fill, from the window's daily opens.

    The live fill rule (run_bhanushali_weekly_rank.backtest, in-range branch): fill at the first session
    whose OPEN is strictly inside (band_low, band_high) and not above SMA_signal x (1 + ext_cap). So:
      no in-band open at all                      -> outside_band
      in-band opens, every one above the ext cap  -> no_chase_breached
      every in-band, under-cap open <= card stop   -> open_at_or_below_stop (the 2026-12-03 guard)
      an in-band, under-cap open and still no fill -> guard_refused (membership / quarantine / sizing)
    The SMA is recovered from the card (entry / (1 + ext_pct/100)); a card without ext_pct cannot be
    judged on the cap, so an in-band open there reads `unknown`.
    """
    if not opens:
        return "unknown"
    lo, hi = float(card["entry_low"]), float(card["entry_high"])
    inband = [o for d, o in opens if w0 <= d <= w1 and lo < o < hi]
    if not [1 for d, _ in opens if w0 <= d <= w1]:
        return "unknown"
    if not inband:
        return "outside_band"
    ext = card.get("ext_pct_over_sma44")
    if ext is None:
        return "unknown"
    sma = float(card["entry"]) / (1.0 + float(ext) / 100.0)
    if all(o > sma * (1.0 + EXT_CAP) for o in inband):
        return "no_chase_breached"
    # the no-fill-at-or-below-the-stop guard (owner prod-fix 2026-12-03): every in-band, under-cap open sat at or
    # below the card's stop, so the engine refused each one
    stop = card.get("stop")
    if stop is not None and all(o <= float(stop) for o in inband if o <= sma * (1.0 + EXT_CAP)):
        return "open_at_or_below_stop"
    return "guard_refused"


def no_chase_price(card: dict) -> float | None:
    """The highest open the no-chase rule accepts: SMA_signal x (1 + ext_cap), the SMA recovered from the card
    exactly as classify_not_filled does. Display only; the engine's own check is unchanged. None without ext_pct."""
    ext, entry = card.get("ext_pct_over_sma44"), card.get("entry")
    if ext is None or entry is None:
        return None
    return round(float(entry) / (1.0 + float(ext) / 100.0) * (1.0 + EXT_CAP), 2)


def _tranches(sd: Path) -> dict | None:
    import call_tranches as CT
    return CT.load(Path(sd) / CT.OUT_FILE)


def _bench_6040() -> list[dict]:
    try:
        return [json.loads(ln) for ln in CM.BENCH_6040.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except Exception:  # noqa: BLE001 - no 60/40 record yet
        return []


def _refusals(state_dir: Path) -> list[dict]:
    """The engine's live pre-trade refusals this scan (results/pretrade_refusals.json); missing reads as none."""
    try:
        return list(json.loads((Path(state_dir) / "pretrade_refusals.json").read_text(encoding="utf-8")).get("refused") or [])
    except Exception:  # noqa: BLE001 - no record = no refusals
        return []


def quarantined_names(state_dir: Path, envelope: dict | None = None) -> set[str]:
    """Names held back by vendor-data checks this scan: data_quarantine.json `quarantined[]` plus the scan
    envelope's demerger-suspect `quarantined` list. Missing or malformed files read as none."""
    out: set[str] = set()
    try:
        rec = json.loads((Path(state_dir) / "data_quarantine.json").read_text(encoding="utf-8"))
        out |= {str(q.get("ticker")) for q in rec.get("quarantined") or [] if isinstance(q, dict) and q.get("ticker")}
    except Exception:  # noqa: BLE001 - no quarantine record = nothing quarantined
        pass
    out |= {str(t) for t in (envelope or {}).get("quarantined") or [] if isinstance(t, str)}
    return out


def _match_fill(card: dict, ledger: list[dict], w0: str, w1: str) -> dict | None:
    """The ledger row this card became: same ticker, entry date inside the buy window (earliest wins)."""
    m = [r for r in ledger if isinstance(r, dict) and r.get("ticker") == card["ticker"]
         and w0 <= str(r.get("signal_date"))[:10] <= w1]
    return min(m, key=lambda r: str(r["signal_date"])) if m else None


def _detail(reason: str, card: dict, ledger: list[dict], w0: str) -> str:
    """One plain sentence for the page. `guard_refused` names the guard when the ledger shows it."""
    if reason == "outside_band":
        return "no session in the buy window opened inside the band"
    if reason == "no_chase_breached":
        return f"every in-band open was more than {EXT_CAP:.0%} above the 44-week SMA (the no-chase rule)"
    if reason == "seats_full":
        return "the book had no free capital on the in-band sessions"
    if reason == "open_at_or_below_stop":
        return "Not filled: open at or below stop"
    if reason == "unknown":
        return "the artifacts do not settle it (no daily opens, or no extension recorded on the card)"
    held = [r for r in ledger if isinstance(r, dict) and r.get("ticker") == card["ticker"]
            and str(r.get("signal_date"))[:10] < w0
            and (r.get("status") == "ACTIVE" or str(r.get("close_date") or "")[:10] >= w0)]
    if held:
        return f"already held in the signal ledger since {str(held[0]['signal_date'])[:10]}"
    return ("an in-band open under the no-chase cap, but no fill: index membership, a data quarantine, "
            "or the week's Grade-A set restated when the ledger was rebuilt")


def _dividends_between(divs: list[tuple[str, float]], after: str, upto: str) -> float:
    return round(sum(a for d, a in divs if after < d <= upto), 4)


def _ca_pending(envelope: dict | None) -> dict[str, dict]:
    """{ticker: ca_hold} for every held card the engine has frozen for a corporate-action review."""
    out = {}
    for s in (envelope or {}).get("signals", []) or []:
        if isinstance(s, dict) and s.get("ca_hold"):
            out[s["ticker"]] = s["ca_hold"]
    return out


# ── build ─────────────────────────────────────────────────────────────────────────────────────────────
def build_rows(snapshots: list[tuple[str, dict]], ledger: list[dict], as_of: str, *,
               opens: dict[str, list[tuple[str, float]]] | None = None,
               dividends: dict[str, list[tuple[str, float]]] | None = None,
               ca_pending: dict[str, dict] | None = None,
               book_10l: set[tuple[str, str]] | None = None,
               paper_trades: dict[str, dict] | None = None,
               quarantined: set[str] | None = None,
               tri: list[tuple[str, float]] | None = None,
               reviewed: set[tuple[str, str]] | None = None,
               refusals: list[dict] | None = None,
               ca_events: dict[str, list[dict]] | None = None,
               exit_overrides: dict[str, dict] | None = None,
               restated: list[dict] | None = None) -> list[dict]:
    """One row per issued card. Pure: every input is passed in.

    snapshots  [(label, envelope)] in chronological order (archives, then the scan's own envelope)
    ledger     the signal ledger's rows (signals_history_weekly.json shape)
    as_of      the data's last session (the scan's generated_at)
    opens      {ticker: [(YYYY-MM-DD, open)]} daily opens, for the not-filled reason
    dividends  {ticker: [(ex_date, rupees)]}
    ca_pending {ticker: ca_hold} for held names frozen by the engine's corporate-action hold
    book_10l   {(ticker, entry_date)} the ₹10L capital book held (None => not reported)
    paper_trades {trade_id: trade} from results/paper_trades_10l.jsonl (current values), joined by ticker and an
               entry date in (issued_date, buy_window_end]; a trade whose exit is unknown is shown as such
    quarantined {ticker} names this scan's vendor-data quarantine holds (display flag only)
    tri        [(YYYY-MM-DD, level)] Nifty Midcap 150 TRI for the benchmark/excess columns (call_metrics.py)
    refusals   [{ticker, date, reason}] the engine's live pre-trade refusals (results/pretrade_refusals.json); a card
               that never filled and was refused inside its window reads `pretrade_refused` with that reason
    ca_events  {ticker: [{ex_date, factor, subject}]} vendor-restated share-count events (scripts/ca_restate.py): a card
               issued before an ex-date has every price field multiplied by the event's factor, so the card, the
               fill and the stop sit on one basis. Pass the dividends restated the same way.
    """
    opens, dividends, ca_pending = opens or {}, dividends or {}, ca_pending or {}
    quarantined = quarantined or set()
    rows = []
    # grade from any published copy of the card (a row re-issued from the prior record carries none)
    grades = {f"{c.get('ticker')}:{c.get('signal_date')}": c.get("grade") for _, env in snapshots
              for c in (env or {}).get("signals") or [] if isinstance(c, dict) and c.get("grade")}
    # the card's buy zone and no-chase level from any published copy (the prior-record pseudo-card carries none)
    zones = {f"{c.get('ticker')}:{c.get('signal_date')}": c for _, env in snapshots
             for c in (env or {}).get("signals") or [] if isinstance(c, dict) and c.get("buy_zone_low") is not None}
    for key, (card0, first) in issued_cards(snapshots).items():
        ev = (ca_events or {}).get(card0["ticker"])
        card = CR.restate_card(card0, ev)
        w0, w1 = _window(card)
        row = {
            "id": key, "ticker": card["ticker"], "issued_date": card["signal_date"],
            "buy_window_start": w0, "buy_window_end": w1,
            "band_low": card.get("entry_low"), "band_high": card.get("entry_high"),
            "card_entry": card.get("entry"), "stop": card.get("stop"), "target": card.get("target"),
            "crs_rank": card.get("crs_rank"), "ext_pct_over_sma44": card.get("ext_pct_over_sma44"),
            "first_seen_in": first,
        }
        row.update({k: None for k in OUTCOME_FIELDS})
        row["corporate_action_pending"] = False
        z0 = zones.get(key) or {}
        z = CR.restate_card(z0, ev) if z0 else z0
        row["buy_zone_low"], row["buy_zone_high"] = z.get("buy_zone_low"), z.get("buy_zone_high")
        row["no_chase_above"] = z.get("no_chase_above")
        row["no_chase_price"] = no_chase_price(card)
        row["vendor_data_quarantined"] = card["ticker"] in quarantined
        note = CR.restatement_note(ev, card0["signal_date"])
        if note is not None:
            row["ca_restated"] = note
            row["ca_issued_prices"] = {"band_low": card0.get("entry_low"), "band_high": card0.get("entry_high"),
                                       "card_entry": card0.get("entry"), "stop": card0.get("stop"),
                                       "target": card0.get("target"), "buy_zone_low": z0.get("buy_zone_low"),
                                       "buy_zone_high": z0.get("buy_zone_high"),
                                       "no_chase_above": z0.get("no_chase_above"),
                                       "no_chase_price": no_chase_price(card0)}
        fill = _match_fill(card, ledger, w0, w1)
        rs = next((x for x in restated or [] if x["id"] == key), None)
        if rs is not None and (fill is None) == (rs["mode"] == "outcome_lost"):
            # the published fill, which the rebuilt ledger lost (no fill) or re-dated (the replayed fill is in `ledger`)
            row["fill_restated"] = {"mode": rs["mode"], "evidence": rs["evidence"]}
        if rs is not None and fill is None and rs["mode"] == "outcome_lost":
            row["state"], row["entry_date"], row["fill_price"] = "FILLED", rs["entry_date"], float(rs["fill_price"])
            row["corporate_action_pending"] = False
        elif fill is None:
            if as_of < w1:
                row["state"] = "WINDOW_OPEN"
                # the window's NSE sessions, so the page can count those still ahead without its own calendar
                row["window_sessions"] = [d.isoformat() for d in _sessions(w0, w1)]
                row["sessions_left"] = len([d for d in row["window_sessions"] if d > as_of])
            else:
                row["state"] = "NOT_FILLED"
                row["not_filled_reason"] = classify_not_filled(card, opens.get(card["ticker"]), w0, w1)
                row["not_filled_detail"] = _detail(row["not_filled_reason"], card, ledger, w0)
                _rf = [r for r in refusals or [] if r.get("ticker") == card["ticker"] and w0 <= str(r.get("date")) <= w1]
                if _rf:
                    row["not_filled_reason"] = "pretrade_refused"
                    row["not_filled_detail"] = "Not filled: " + "; ".join(sorted({str(r["reason"]) for r in _rf}))
        else:
            closed = fill.get("status") != "ACTIVE"
            ed = str(fill["signal_date"])[:10]
            fp = float(fill["entry"])
            row["state"] = "EXITED" if closed else "FILLED"
            row["entry_date"], row["fill_price"] = ed, round(fp, 2)
            if closed:
                row["exit_date"] = str(fill.get("close_date"))[:10] if fill.get("close_date") else None
                row["exit_price"] = fill.get("close_price")
                row["exit_reason"] = fill.get("exit_reason")
                row["r_multiple"] = fill.get("r_multiple")
                ov = (exit_overrides or {}).get(key)
                # the override carries a measured exchange open, so it may be booked ahead of the record's as-of
                if ov and ov["ledger_exit_date"] == row["exit_date"]:
                    # the record follows the card (owner 2026-12-06): the card's exit replaces the rebuilt ledger's
                    lp = float(row["exit_price"])
                    d_ps = ov["exit_price"] - lp
                    row["card_exit"] = {"ledger_exit_date": row["exit_date"], "ledger_exit_price": lp,
                                        "exit_date": ov["exit_date"], "exit_price": ov["exit_price"],
                                        "hold_week_ps": round(d_ps, 2), "hold_week_pct_of_fill": round(d_ps / fp * 100, 2),
                                        "price_source": ov["price_source"], "reason": ov["reason"],
                                        "booked_after_record_as_of": ov["exit_date"] > as_of}
                    row["exit_date"], row["exit_price"] = ov["exit_date"], ov["exit_price"]
                px, end = row["exit_price"], row["exit_date"] or as_of
            else:
                px, end = fill.get("current_price", fill.get("close_price")), as_of
                row["last_price"] = px
            if px is not None and fp > 0:
                pr = (float(px) / fp - 1.0) * 100.0
                dps = _dividends_between(dividends.get(card["ticker"], []), ed, end)
                row["price_return_pct"] = round(pr, 2)
                row["dividends_ps"] = dps
                row["total_return_pct"] = round(pr + dps / fp * 100.0, 2)
            row["sessions"] = len(_sessions(ed, end))
            if not closed and card["ticker"] in ca_pending:
                hold = ca_pending[card["ticker"]]
                row["ca_hold"] = hold
                key_r = (card["ticker"], str((hold or {}).get("date") or "")[:10])
                if key_r in (reviewed or set()):
                    # reviewed as NOT a corporate action (owner, e.g. APLAPOLLO 2026-11-23, PR #224): the hold is
                    # resolved, so the call counts in every average even if the last scan's flag is still set
                    row["corporate_action_pending"] = False
                    row["ca_hold_reviewed"] = {"date": key_r[1], "verdict": "GENUINE_MOVE",
                                               "source": "data/corporate_action_reviews.csv"}
                else:
                    row["corporate_action_pending"] = True
        row.update(CM.call_fields(row, fill, as_of, tri or []))
        row["grade"], row["sector"] = card.get("grade") or grades.get(key), _sector(card["ticker"])
        _join_book_10l(row, book_10l, paper_trades)
        rows.append(row)
    rows.sort(key=lambda r: (r["issued_date"], r["ticker"]))
    return rows


REVIEWS_FILE = ROOT / "data" / "corporate_action_reviews.csv"
EXIT_OVERRIDES_FILE = ROOT / "data" / "record_exit_overrides.csv"


def load_exit_overrides(path: Path = EXIT_OVERRIDES_FILE) -> dict[str, dict]:
    """{call id: {ledger_exit_date, exit_date, exit_price, price_source, reason}} (owner 2026-12-06: the record
    follows the card). Missing file => none."""
    import csv, io as _io
    if not Path(path).exists():
        return {}
    text = "".join(ln for ln in Path(path).read_text(encoding="utf-8").splitlines(True) if not ln.lstrip().startswith("#"))
    return {r["id"].strip(): {**r, "exit_price": float(r["exit_price"])} for r in csv.DictReader(_io.StringIO(text))}


def card_exit_tranches(tranches: dict | None, rows: list[dict]) -> dict | None:
    """The tranche record with each card-exit override applied to its final tranche: same shares, the card's exit
    date and price, gross and engine cost recomputed. Marked `card_exit_override` (the ledger reconciliation does
    not apply to it). The input is not modified."""
    if not tranches:
        return tranches
    ov = {f"{r['ticker']}:{r['entry_date']}": r["card_exit"] for r in rows if r.get("card_exit")}
    if not ov:
        return tranches
    out = dict(tranches)
    trades = []
    for t in tranches.get("trades") or []:
        c = ov.get(t.get("trade_id"))
        trs = t.get("tranches") or []
        if c and trs and trs[-1]["date"] == c["ledger_exit_date"]:
            t = json.loads(json.dumps(t))
            last = t["tranches"][-1]
            px, en = float(c["exit_price"]), float(t["entry"])
            cost_frac = last["engine_cost"] / (last["shares"] * last["price"]) if last["shares"] * last["price"] else 0.0
            last.update(date=c["exit_date"], price=px, gross=round(last["shares"] * (px - en), 2),
                        engine_cost=round(last["shares"] * px * cost_frac, 2), reason=f"{last.get('reason')} (card exit)")
            gr = sum(x["gross"] for x in t["tranches"])
            cost = float(t["engine_cost_entry"]) + sum(x["engine_cost"] for x in t["tranches"])
            t.update(gross_realised=round(gr, 2), engine_net_realised=round(gr - cost, 2), gross_pnl=round(gr, 2),
                     engine_net_pnl=round(gr - cost, 2), exit_date=c["exit_date"], card_exit_override=True,
                     engine_r=round(gr / float(t["risk0_inr"]), 3) if t.get("risk0_inr") else t.get("engine_r"))
        trades.append(t)
    out["trades"] = trades
    return out


def load_reviewed(path: Path = REVIEWS_FILE) -> set[tuple[str, str]]:
    """{(symbol, date)} holds the owner reviewed as NOT a corporate action (verdict GENUINE_MOVE). Missing file: none."""
    try:
        import pandas as pd
        df = pd.read_csv(path, comment="#", dtype=str)
        return {(str(r["symbol"]).strip(), str(r["date"]).strip()[:10]) for _, r in df.iterrows()
                if str(r.get("verdict", "")).strip() == "GENUINE_MOVE"}
    except Exception:  # noqa: BLE001
        return set()


def _sector(ticker: str) -> str | None:
    """Static sector label (config.py SECTOR_MAP via get_sector) — not point-in-time."""
    try:
        from config import get_sector
        return get_sector(ticker)
    except Exception:  # noqa: BLE001 - a missing map only blanks the label
        return None


def _join_book_10l(row: dict, book_10l, paper_trades) -> None:
    """Did the ₹10L book take this call? From its position log and its closed-trade record (either suffices).

    `book_10l` lists EVERY ₹10L closed trade whose entry date falls in (issued_date, buy_window_end], oldest first,
    each with exit_recorded; `book_10l_exit_unrecorded` is true when any of them has no exit on record.
    """
    t, lo, hi = row["ticker"], row["issued_date"], row["buy_window_end"]
    trades = sorted((v for v in (paper_trades or {}).values()
                     if v.get("ticker") == t and lo < str(v.get("entry_date")) <= hi), key=lambda v: v["entry_date"])
    if trades:
        row["book_10l"] = [dict({k: v.get(k) for k in ("trade_id", "entry_date", "entry", "exit_date", "exit_price",
                                                       "exit_reason", "r_multiple", "provenance", "mismatch")},
                                exit_recorded=v.get("exit_price") is not None) for v in trades]
        row["book_10l_exit_unrecorded"] = any(not x["exit_recorded"] for x in row["book_10l"])
    if book_10l is None and paper_trades is None:
        return
    in_log = any(tk == t and lo < d <= hi for tk, d in (book_10l or ()))
    row["book_10l_held"] = bool(in_log or trades)


def merge_append_only(prior: list[dict], new: list[dict], as_of: str) -> list[dict]:
    """Prior rows are never deleted and keep their ISSUED fields; outcomes come from `new`.

    A prior row absent from `new` (its archive is gone) is carried unchanged. A state change is appended
    to `state_history` as {state, as_of}.
    """
    by_id = {r["id"]: dict(r) for r in prior or []}
    for r in new:
        old = by_id.get(r["id"])
        if old is None:
            r = dict(r)
            r["state_history"] = [{"state": r["state"], "as_of": as_of}]
            by_id[r["id"]] = r
            continue
        merged = {k: old.get(k) for k in ISSUED_FIELDS}
        merged["id"] = r["id"]
        merged.update({k: r.get(k) for k in OUTCOME_FIELDS})
        if r.get("ca_restated"):
            # a CA restatement replaces the frozen card prices with the same prices on the post-event basis
            for k in CA_ISSUED_PRICE_FIELDS:
                merged[k] = r.get(k)
        elif old.get("ca_restated") and old.get("ca_issued_prices"):
            for k in CA_ISSUED_PRICE_FIELDS:
                merged[k] = old["ca_issued_prices"].get(k, old.get(k))
        if (r["state"] == "NOT_FILLED" and old.get("state") == "NOT_FILLED" and r.get("not_filled_reason") == "unknown"
                and old.get("not_filled_reason") not in (None, "unknown")):
            # a run that cannot see the window's opens must not erase a reason an earlier run measured
            merged["not_filled_reason"], merged["not_filled_detail"] = old["not_filled_reason"], old.get("not_filled_detail")
        hist = list(old.get("state_history") or [{"state": old.get("state"), "as_of": None}])
        if hist[-1].get("state") != r["state"]:
            hist.append({"state": r["state"], "as_of": as_of})
        if r.get("ca_restated") and not old.get("ca_restated"):
            hist.append({"state": r["state"], "as_of": as_of,
                         "restated": {"factor": r["ca_restated"]["factor"], "ex_dates": r["ca_restated"]["ex_dates"]}})
        merged["state_history"] = hist
        by_id[r["id"]] = merged
    return sorted(by_id.values(), key=lambda r: (r["issued_date"], r["ticker"]))


def summarize(rows: list[dict]) -> dict:
    """Headline counts. Averages are over FILLED + EXITED rows only, excluding corporate-action-pending ones."""
    filled = [r for r in rows if r["state"] in ("FILLED", "EXITED")]
    notf = [r for r in rows if r["state"] == "NOT_FILLED"]
    lost = [r for r in filled if (r.get("fill_restated") or {}).get("mode") == "outcome_lost"]
    scored = [r for r in filled if not r.get("corporate_action_pending") and r not in lost]

    def _avg(key):
        v = [float(r[key]) for r in scored if r.get(key) is not None]
        return round(sum(v) / len(v), 2) if v else None

    decided = len(filled) + len(notf)
    return {
        "issued": len(rows), "filled": len(filled), "exited": sum(r["state"] == "EXITED" for r in rows),
        "open": sum(r["state"] == "FILLED" for r in rows) - len(lost), "not_filled": len(notf),
        **({"outcome_lost": len(lost)} if lost else {}),
        "window_open": sum(r["state"] == "WINDOW_OPEN" for r in rows),
        "corporate_action_pending": sum(bool(r.get("corporate_action_pending")) for r in rows),
        "fill_rate_pct": round(len(filled) / decided * 100.0, 1) if decided else None,
        "avg_price_return_pct": _avg("price_return_pct"), "avg_total_return_pct": _avg("total_return_pct"),
        "n_in_averages": len(scored),
        # open_at_or_below_stop (2026-12-03) is listed only once it has occurred, so the record stays byte-identical
        # to the pre-guard record while no fill has ever been refused by it
        "not_filled_reasons": {k: n for k in REASONS
                               if (n := sum(r.get("not_filled_reason") == k for r in notf)) or k != "open_at_or_below_stop"},
    }


def _cards_from_rows(rows: list[dict]) -> dict:
    """A pseudo-envelope re-issuing prior rows from their frozen ISSUED fields, so a row whose archive is
    gone still has its outcome refreshed (and is never dropped). A CA-restated row re-issues its PRINTED prices
    (ca_issued_prices), so the restatement is applied once, never compounded week on week."""
    def _p(r, k):
        return (r.get("ca_issued_prices") or {}).get(k, r.get(k))
    return {"signals": [{"ticker": r["ticker"], "signal_date": r["issued_date"], "buy_window_until": r["buy_window_end"],
                         "entry_low": _p(r, "band_low"), "entry_high": _p(r, "band_high"), "entry": _p(r, "card_entry"),
                         "stop": _p(r, "stop"), "target": _p(r, "target"), "crs_rank": r.get("crs_rank"),
                         "ext_pct_over_sma44": r.get("ext_pct_over_sma44"), "grade": r.get("grade"),
                         "status": "FRESH", "tier": "signal"}
                        for r in rows or [] if r.get("issued_date")]}


def _restated_notes() -> list[dict]:
    import call_tranches as CT
    return CT.load_restated()


def _read_notes(path: Path) -> list[dict]:
    import csv
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(ln for ln in f if not ln.startswith("#")))


def load_decisions(path: Path) -> dict[str, dict]:
    """{call id: its logged decision}. The first row of an id wins: a decision is written once."""
    out: dict[str, dict] = {}
    try:
        for ln in Path(path).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                d = json.loads(ln)
                if d.get("outcome") == "not_filled":
                    out.setdefault(d["id"], d)
    except FileNotFoundError:
        pass
    return out


def apply_reasons(rows: list[dict], reconstructed: list[dict], decisions: dict[str, dict]) -> None:
    """C4: a NOT_FILLED row says how its reason is known. A decision logged by the scan beats a later
    classification; a reconstructed reason is always labelled so. The state never changes here."""
    rec = {r["id"]: r for r in reconstructed}
    for r in rows:
        r["not_filled_basis"] = None
        if r.get("state") != "NOT_FILLED":
            continue
        if r["id"] in rec:
            r["not_filled_reason"] = rec[r["id"]]["reason"]
            r["not_filled_detail"] = "Reconstructed: " + rec[r["id"]]["detail"]
            r["not_filled_basis"] = "reconstructed"
        elif r["id"] in decisions:
            d = decisions[r["id"]]
            r["not_filled_reason"], r["not_filled_detail"] = d["rule"], d["detail"]
            r["not_filled_basis"] = "at_decision"
        else:
            r["not_filled_basis"] = "classified"


def apply_fills(rows: list[dict], fills: list[dict]) -> None:
    """C6: fill a NULL field from the fills register; never overwrite a value."""
    by = {}
    for f in fills:
        by.setdefault(f["id"], []).append(f)
    for r in rows:
        done = {}
        for f in by.get(r["id"], []):
            val = float(f["value"]) if f["value"] != "" else None
            if r.get(f["field"]) is None or r[f["field"]] == val:          # null, or filled by an earlier run
                done[f["field"]], r[f["field"]] = f["basis"], val
        r["filled_fields"] = done or None
        if "ext_pct_over_sma44" in done and r.get("ext_pct_over_sma44") is not None:
            r["no_chase_price"] = no_chase_price({"ext_pct_over_sma44": r["ext_pct_over_sma44"], "entry": r["card_entry"]})


def log_decisions(path: Path, rows: list[dict], opens: dict, held_signals: list[dict], decided_at: str) -> int:
    """C4: append one row per call NOT taken, with the rule, its inputs and the date, at the scan that decides it.

    not_filled   the first scan on which a call's window has closed without a fill
    already_held a name that signalled this week but is held, so no card is published (C3)
    Append-only and idempotent on (id, outcome). Record-only: nothing reads it back into a selection or a fill."""
    path = Path(path)
    seen = set()
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                d = json.loads(ln)
                seen.add((d["id"], d["outcome"]))
    out = []
    for r in rows:
        if r.get("state") != "NOT_FILLED" or r.get("not_filled_basis") != "classified":
            continue
        if _days(r["buy_window_end"], decided_at) > 7:                     # an older call was not decided by this scan
            continue
        w0, w1 = r["buy_window_start"], r["buy_window_end"]
        out.append({"id": r["id"], "outcome": "not_filled", "decided_at": decided_at, "rule": r["not_filled_reason"],
                    "detail": r["not_filled_detail"], "basis": "at_decision",
                    "inputs": {"window": [w0, w1], "opens": [[d, o] for d, o in opens.get(r["ticker"], []) if w0 <= d <= w1],
                               "band_low": r.get("band_low"), "band_high": r.get("band_high"), "stop": r.get("stop"),
                               "no_chase_price": r.get("no_chase_price"), "crs_rank": r.get("crs_rank")}})
    out += [{"id": f"{h['ticker']}:{h['signal_date']}", "outcome": "already_held", "decided_at": decided_at,
             "rule": "already_held", "detail": f"already held in the signal ledger since {h['held_since']}; no new call",
             "basis": "at_decision", "inputs": h} for h in held_signals]
    new = [d for d in out if (d["id"], d["outcome"]) not in seen]
    if new:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps(d, sort_keys=True) + "\n" for d in new)
    return len(new)


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(str(b)[:10]) - date.fromisoformat(str(a)[:10])).days


def held_signals(P: dict, sig_hist: list, envelope: dict) -> list[dict]:
    """C3: names whose latest completed week signalled while the ledger already holds them from an earlier week."""
    import pandas as pd
    carded = {s.get("ticker") for s in (envelope or {}).get("signals") or [] if s.get("status") == "FRESH"}
    out = []
    for h in sig_hist or []:
        s = (P or {}).get(h.get("ticker")) if h.get("status") == "ACTIVE" else None
        ls = (s or {}).get("last_signal")
        if not ls or h["ticker"] in carded:
            continue
        fri = str(pd.Timestamp(s["dates"][ls["fri_idx"]]).date())
        if str(h["signal_date"])[:10] <= fri:
            out.append({"ticker": h["ticker"], "signal_date": fri, "held_since": str(h["signal_date"])[:10],
                        "crs_rank": round(float(ls.get("rank", 0.0)), 4)})
    return out


def build_record(snapshots, ledger, as_of, prior_rows=None, bench_6040=None, tranches=None, **kw) -> dict:
    # owner 2026-12-14: fills restated to the published card; a replayed one rides in the tranche record
    kw["restated"] = restated = _restated_notes() if kw.get("restated") is None else kw["restated"]
    ids = {x["id"] for x in restated}
    ledger = list(ledger) + [t["ledger_row"] for t in (tranches or {}).get("trades") or [] if t.get("restated_fill") in ids]
    panel = kw.pop("panel", None)          # the scan's price panel, read only for the hybrid-R ATR
    fills, reasons, decisions = kw.pop("fills", None), kw.pop("reasons", None), kw.pop("decisions", None)
    ohlcv = kw.pop("ohlcv", None)          # daily OHLCV (with Volume), read only for the SHADOW sizing
    snaps = ([("record", _cards_from_rows(prior_rows))] if prior_rows else []) + list(snapshots)
    rows = merge_append_only(prior_rows or [], build_rows(snaps, ledger, as_of, **kw), as_of)
    apply_fills(rows, _read_notes(FILLS_FILE) if fills is None else fills)
    apply_reasons(rows, _read_notes(REASONS_FILE) if reasons is None else reasons, decisions or {})
    tri = kw.get("tri") or []
    # the trade-accounting standard (owner 2026-11-29): tranches when the cron wrote them, else the ledger
    tranches = card_exit_tranches(tranches, rows)
    tr_by_id = {t["trade_id"]: t for t in (tranches or {}).get("trades") or []}
    acct = CM.apply_accounting(rows, tr_by_id, CM.load_statutory(), kw.get("dividends") or {}, tri, as_of)
    CM.apply_hybrid(rows, _atr13_by_id(rows, panel, prior_rows))
    # SHADOW sizing (SYS-04 Build 1, owner 2026-12-03): owner-only standalone_size_* / book_size_* fields, never read by the engine.
    # Without price data the prior record's shadow fields are carried, never recomputed blind.
    if ohlcv is not None:
        from nq.data.surveillance import load_record as _load_surv
        SS.apply_shadow_sizing(rows, ohlcv, prior_rows, bands=_load_surv(), book_log=_book_log())
    else:
        old = {r["id"]: r for r in prior_rows or []}
        for r in rows:
            for k in SS.SHADOW_FIELDS:
                if k in old.get(r["id"], {}):
                    r[k] = old[r["id"]][k]
    # SHADOW pre-trade grade (IDEA-27, Build track item 5): owner-only shadow_grade* / shadow_p_win fields, never read by
    # the engine. Computed once per call at its issued_date from data on or before it, then frozen; without price data
    # the prior record's grade is carried and no new grade is written. A failure costs the grade fields, never the record.
    try:
        PGL.apply_shadow_grade(rows, ohlcv, prior_rows, source="live")
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::shadow grade skipped ({type(exc).__name__}: {exc})", flush=True)
        old_g = {r["id"]: r for r in prior_rows or []}
        for r in rows:
            for k in PGL.FIELDS:
                r[k] = old_g.get(r["id"], {}).get(k)
    return {
        "schema_version": SCHEMA_VERSION, "as_of": as_of,
        "book": "signal ledger (uncapped; the book the cards follow)",
        "source": "results/archive/*/signals_today_weekly.json (FRESH cards) joined to signals_history_weekly.json",
        "definitions": {
            "issued_date": "the Friday the call was published (the card's signal_date)",
            "entry_date": "the call record's fill (the uncapped signal ledger: every card acted on inside the band)",
            "book_10l_held": "whether the Rs 10L paper book also took the call (its position log or its closed-trade record)",
            "book_10l": "the Rs 10L closed trade for this call from results/paper_trades_10l.jsonl; exit_recorded false = 'Exit not recorded'",
            "price_return_pct": "(exit or last price) / fill price - 1",
            "total_return_pct": "price return + cash dividends per share with ex-date in (entry, exit-or-as_of], / fill price",
            "sessions": "NSE sessions from entry to exit (or as_of), both inclusive",
            "no_chase_price": "the highest open the no-chase rule accepts: the card's 44-week SMA x (1 + 20%); display only",
            "buy_zone_low": "the card's buy band (buy_zone_low..buy_zone_high), as printed on the card; cards before 2026-08-12 carry none",
            "no_chase_above": "the card's no-chase level, as printed on the card",
            "sessions_left": "WINDOW_OPEN rows: NSE sessions of the buy window after the record's as-of date",
            "window_sessions": "WINDOW_OPEN rows only: the buy window's NSE sessions (the page counts those not yet past)",
            "vendor_data_quarantined": "the name is in this scan's vendor-data quarantine (data_quarantine.json or the scan's suspect list)",
            "crs_rank": "relative strength at the signal week: (close / Nifty 50) / its 40-week average - 1. Higher is "
                        "stronger. A distance, not a rank; unchanged since 2026-07-06 (fault row 40)",
            "not_filled_basis": "at_decision = logged by the scan that closed the window; reconstructed = worked out later "
                                "from archives; classified = derived from the window's opens",
            "averages": "over FILLED and EXITED calls only; corporate-action-pending calls excluded",
            "r_hybrid": "PRIMARY R (owner 2026-12-03): net R x (entry - stop0) / max(entry - stop0, 1.0 x weekly ATR13 at "
                        "the signal week); the IDEA-26 / #244 unit. Display only: no fill, stop or size changes",
            "r_net": "designed R: net R on the stop distance (entry - stop0) alone; flagged 'stop distance < 1 ATR' when "
                     "the stop sits inside one weekly ATR13",
            "r_excess_hybrid": "hybrid R less the Nifty Midcap 150 TRI return over the same days, in hybrid units",
        },
        "summary": summarize(rows),
        "risk_summary": CM.risk_summary(rows),
        "accounting": {**acct, "tranches_as_of": (tranches or {}).get("as_of"),
                       "statutory_rates": "models/bhanushali_weekly/statutory_charges.json",
                       "engine_cost_model": "scripts/run_bhanushali_sixstep.py:_cost_leg"},
        "accounting_summary": CM.accounting_summary(rows),
        "breakdowns": CM.breakdowns(rows),
        "r_curve": CM.r_curve(rows, as_of),
        **({"hybrid_reconciliation": CM.hybrid_reconciliation(rows)} if CM.has_hybrid(rows) else {}),
        "equity_curve": CM.daily_curve(rows, tr_by_id, as_of, tri, bench_6040 or [])
                        or {**CM.equity_curve(rows, as_of, tri, bench_6040 or []), "daily": False},
        "rows": rows,
    }


def read_prior(path: Path) -> list[dict]:
    try:
        return list(json.loads(Path(path).read_text(encoding="utf-8")).get("rows") or [])
    except Exception:  # noqa: BLE001 - no record yet
        return []


def write_record(path: Path, record: dict) -> None:
    Path(path).write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")


def _atr13_by_id(rows: list[dict], P: dict | None, prior: list[dict] | None) -> dict[str, float | None]:
    """{row id: weekly ATR13 at the signal week} from the scan's panel `P` (daily h/l/c), for every filled row. A name
    the panel no longer carries keeps the value the prior record had."""
    old = {r["id"]: r.get("atr13_signal") for r in prior or [] if r.get("atr13_signal") is not None}
    out: dict[str, float | None] = {}
    for r in rows:
        if r.get("state") not in ("FILLED", "EXITED") or not r.get("entry_date"):
            continue
        s = (P or {}).get(r["ticker"])
        a = None
        if s is not None:
            try:
                a = CM.weekly_atr13_at(s["dates"], s["h"], s["l"], s["c"], r["entry_date"])
            except Exception:  # noqa: BLE001 - a malformed panel entry only costs that call its ATR
                a = None
        out[r["id"]] = a if a is not None else old.get(r["id"])
    return out


# ── cron entry point ──────────────────────────────────────────────────────────────────────────────────
def write_from_scan(sd: Path, envelope: dict, sig_hist: list, generated_at: str, P: dict,
                    plog: list | None = None) -> dict:
    """Called by the weekly cron right after signals_history_weekly.json is written.

    The scan's own envelope is appended to the archived snapshots (the archiver runs after the cron), the
    daily opens come from the panel `P` the engine just used, and the ₹10L book's holdings from its
    position log. Returns the record written.
    """
    import pandas as pd
    snaps = load_snapshots(Path(sd) / "archive") + [("current", envelope)]
    opens = {}
    for t, s in (P or {}).items():
        try:
            opens[t] = [(str(pd.Timestamp(d).date()), float(o)) for d, o in zip(s["dates"], s["o"])]
        except Exception:  # noqa: BLE001 - a malformed panel entry only costs that name its reason
            continue
    book = None
    if plog is not None:
        book = book_10l_entries(pd.DataFrame(plog, columns=["date", "tkr", "entry"]))
    prior = read_prior(Path(sd) / OUT_FILE)
    ca_ev = CR.load_events(str(generated_at)[:10])
    rec = build_record(snaps, sig_hist, generated_at, prior, opens=opens, panel=P,
                       dividends=CR.restate_dividends(load_dividends(), ca_ev), ca_events=ca_ev, exit_overrides=load_exit_overrides(),
                       ca_pending=_ca_pending(envelope), book_10l=book, paper_trades=_paper_trades(sd),
                       quarantined=quarantined_names(sd, envelope), tri=CM.load_tri(), bench_6040=_bench_6040(),
                       tranches=_tranches(sd), reviewed=load_reviewed(), refusals=_refusals(sd),
                       ohlcv=_ohlcv_for_shadow(), decisions=load_decisions(Path(sd) / DECISIONS_FILE))
    write_record(Path(sd) / OUT_FILE, rec)
    try:                                                   # C4/C3: the decision log costs itself, never the record
        n = log_decisions(Path(sd) / DECISIONS_FILE, rec["rows"], opens, held_signals(P, sig_hist, envelope), str(generated_at)[:10])
        print(f"call decisions: {n} new row(s) logged", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::call decision log FAILED ({type(exc).__name__}: {exc})", flush=True)
    return rec


def _book_log():
    """The Rs 10L book's daily holdings (results/brain/position_log.csv.gz) for the book-aware shadow sizing."""
    try:
        import pandas as pd
        p = ROOT / "results" / SS.POSITION_LOG
        return pd.read_csv(p) if p.exists() else None
    except Exception:  # noqa: BLE001 - a missing log costs the book shadow one week, never the scan
        return None


def _ohlcv_for_shadow() -> dict | None:
    """The daily OHLCV cache the cron saved this run (nq.data.ohlcv.OHLCV_CACHE), for the shadow sizing's ATR and
    liquidity only. A failure costs the shadow fields one week (the prior values are carried), never the scan."""
    try:
        from nq.data.ohlcv import load_ohlcv_cache
        return load_ohlcv_cache() or None
    except Exception as exc:  # noqa: BLE001
        print(f"::warning::shadow sizing: OHLCV cache unreadable ({type(exc).__name__}: {exc})", flush=True)
        return None


# ── offline rebuild from committed artifacts ──────────────────────────────────────────────────────────
def book_10l_entries(df) -> set[tuple[str, str]]:
    """{(ticker, entry_date)} from the ₹10L book's daily position log (columns date, tkr, entry).

    A holding starts on a ticker's first logged session, and again after a gap of more than 7 calendar days
    or when the entry price moves by more than 2% (a new fill; B′ re-bases are far smaller for every
    registered event to date).
    """
    import pandas as pd
    out: set[tuple[str, str]] = set()
    if df is None or not len(df):
        return out
    df = df.assign(date=pd.to_datetime(df["date"]))
    for t, g in df.sort_values("date").groupby("tkr"):
        prev_d = prev_e = None
        for d, e in zip(g["date"], g["entry"].astype(float)):
            if prev_d is None or (d - prev_d).days > 7 or abs(e / prev_e - 1.0) > 0.02:
                out.add((str(t), str(d.date())))
            prev_d, prev_e = d, e
    return out


def _book_10l_from_position_log(path: Path) -> set[tuple[str, str]] | None:
    """{(ticker, entry_date)} from results/brain/position_log.csv.gz (the ₹10L book, daily)."""
    if not Path(path).exists():
        return None
    import pandas as pd
    return book_10l_entries(pd.read_csv(path))


def _paper_trades(sd: Path) -> dict[str, dict] | None:
    from paper_trades_10l import OUT_FILE as PT_FILE, trades_current
    f = Path(sd) / PT_FILE
    return trades_current(f) if f.exists() else None


def _yf_opens(tickers: list[str], start: str, end: str) -> dict[str, list[tuple[str, float]]]:
    """Daily opens from the same vendor the cron uses (nq.data.ohlcv.download_ohlcv). Network."""
    if not tickers:
        return {}
    from nq.data.ohlcv import download_ohlcv
    data = download_ohlcv(tickers, start=start, end=end, min_bars=1) or {}
    return {t: [(str(d.date()), float(o)) for d, o in df["Open"].items()] for t, df in data.items()
            if df is not None and len(df)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--state-dir", default=str(ROOT / "results"))
    ap.add_argument("--no-network", action="store_true", help="skip the vendor fetch (reasons read 'unknown')")
    args = ap.parse_args(argv)
    sd = Path(args.state_dir)
    snaps = load_snapshots(sd / "archive")
    current = json.loads((sd / "signals_today_weekly.json").read_text(encoding="utf-8"))
    as_of = str(current["generated_at"])[:10]
    if not snaps or snaps[-1][1].get("generated_at") != current.get("generated_at"):
        snaps.append(("current", current))
    ledger = json.loads((sd / "signals_history_weekly.json").read_text(encoding="utf-8"))
    pre = build_rows(snaps, ledger, as_of)
    need = sorted({r["ticker"] for r in pre if r["state"] == "NOT_FILLED"})
    opens = {}
    if need and not args.no_network:
        lo = min(r["buy_window_start"] for r in pre if r["state"] == "NOT_FILLED")
        hi = max(r["buy_window_end"] for r in pre if r["state"] == "NOT_FILLED")
        import pandas as pd
        opens = _yf_opens(need, lo, str((pd.Timestamp(hi) + pd.Timedelta(days=1)).date()))
    ca_ev = CR.load_events(as_of)
    rec = build_record(snaps, ledger, as_of, read_prior(sd / OUT_FILE), opens=opens,
                       dividends=CR.restate_dividends(load_dividends(), ca_ev), ca_events=ca_ev, exit_overrides=load_exit_overrides(),
                       ca_pending=_ca_pending(current),
                       book_10l=_book_10l_from_position_log(sd / "brain" / "position_log.csv.gz"),
                       paper_trades=_paper_trades(sd), quarantined=quarantined_names(sd, current),
                       tri=CM.load_tri(), bench_6040=_bench_6040(), tranches=_tranches(sd), reviewed=load_reviewed(),
                       refusals=_refusals(sd))
    write_record(sd / OUT_FILE, rec)
    s = rec["summary"]
    print(f"issued calls -> {sd / OUT_FILE}: issued {s['issued']} | filled {s['filled']} "
          f"({s['open']} open, {s['exited']} exited) | not filled {s['not_filled']} {s['not_filled_reasons']} | "
          f"window open {s['window_open']} | fill rate {s['fill_rate_pct']}% | "
          f"avg price {s['avg_price_return_pct']}% total {s['avg_total_return_pct']}% over {s['n_in_averages']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
