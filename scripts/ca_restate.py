"""Restate a call's prices onto the vendor's post-corporate-action basis, at the TRUE ex-date (owner 2026-12-06).

WHY THIS FILE EXISTS. The engine fills, marks and stops on the vendor's price series, and the vendor back-adjusts
the whole history for a bonus or split. A card is printed once, on the exchange prices of its week. After the
ex-date the record therefore mixed two bases: TECHM:2026-10-16 showed a fill restated for its 1:1 bonus
(1,745.57 -> 872.78) beside the card's un-restated stop (1,611), a fill "below its stop" that never happened
(fault register row 33). The same mix doubled TECHM's pre-bonus dividend (Rs 15 on the old share, counted on the
post-bonus share count) and marked the post-bonus share count on raw pre-bonus exchange closes.

THE RULE. For every event in the CA register whose vendor treatment is BACK_ADJUSTED_BY_VENDOR and whose ex-date is
on or before the record's as-of:
  * every price field of a card issued before the ex-date (band, card entry, stop, target, buy zone, no-chase)
    is multiplied by the event's nominal factor (`nq.data.ca_engine.parse_announcement`: bonus a:b -> b/(a+b));
  * every cash dividend with an ex-date before the event's ex-date is multiplied by the same factor (rupees per
    post-event share);
  * every exchange close dated before the ex-date is multiplied by the same factor.
One factor and one ex-date per event, and the factors of several events multiply. The ex-date is the register's
(the exchange's), never the date the vendor began adjusting (TECHM: vendor from 2026-11-17, exchange 2026-11-30).
Demergers are LEFT_UNADJUSTED by the vendor and are not restated here.

Nothing here changes a fill, a stop the engine trades on, or a size. The engine already runs on one basis.
"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REGISTER = ROOT / "data" / "corporate_actions_post_harvest.csv"
RESTATED_BY_VENDOR = "BACK_ADJUSTED_BY_VENDOR"
# the issued-call row's price fields (all on the card's printed basis until restated)
ROW_PRICE_FIELDS = ("band_low", "band_high", "card_entry", "stop", "target",
                    "buy_zone_low", "buy_zone_high", "no_chase_above", "no_chase_price")
# the published card's price keys
CARD_PRICE_KEYS = ("entry", "entry_low", "entry_high", "stop", "stop_week_low", "target",
                   "buy_zone_low", "buy_zone_high", "no_chase_above", "current_price", "close")


def load_events(as_of: str, path: Path = REGISTER) -> dict[str, list[dict]]:
    """{ticker: [{ex_date, factor, subject}]} for vendor-restated share-count events with ex_date <= as_of."""
    from nq.data.ca_engine import parse_announcement
    p = Path(path)
    if not p.exists():
        return {}
    text = "".join(ln for ln in p.read_text(encoding="utf-8").splitlines(True) if not ln.lstrip().startswith("#"))
    out: dict[str, list[dict]] = {}
    for r in csv.DictReader(io.StringIO(text)):
        if (r.get("resolution") or "").strip() != RESTATED_BY_VENDOR:
            continue
        ex = (r.get("ex_date") or "").strip()[:10]
        if not ex or ex > str(as_of)[:10]:
            continue
        f = parse_announcement(r.get("subject") or "").get("factor")
        if f is None or not (0.0 < float(f) < 1.0):
            continue
        out.setdefault(r["symbol"].strip(), []).append({"ex_date": ex, "factor": float(f),
                                                        "subject": (r.get("subject") or "").strip()})
    for v in out.values():
        v.sort(key=lambda e: e["ex_date"])
    return out


def factor_before(events: list[dict] | None, day: str) -> tuple[float, list[dict]]:
    """(product of factors, events) over the events whose ex-date is AFTER `day`: what a price printed on `day`
    must be multiplied by to sit on the post-event basis."""
    hit = [e for e in events or [] if str(day)[:10] < e["ex_date"]]
    f = 1.0
    for e in hit:
        f *= e["factor"]
    return f, hit


def restate_card(card: dict, events: list[dict] | None) -> dict:
    """A copy of a published card with every price key on the post-event basis (unchanged if none applies)."""
    f, hit = factor_before(events, card.get("signal_date") or "")
    if not hit:
        return card
    c = dict(card)
    for k in CARD_PRICE_KEYS:
        if c.get(k) is not None:
            c[k] = round(float(c[k]) * f, 2)
    return c


def restatement_note(events: list[dict] | None, issued_date: str) -> dict | None:
    f, hit = factor_before(events, issued_date)
    if not hit:
        return None
    return {"factor": round(f, 6), "ex_dates": [e["ex_date"] for e in hit], "subjects": [e["subject"] for e in hit],
            "source": "data/corporate_actions_post_harvest.csv (exchange ex-date)",
            "fields": list(ROW_PRICE_FIELDS)}


def restate_dividends(dividends: dict[str, list[tuple[str, float]]],
                      events: dict[str, list[dict]]) -> dict[str, list[tuple[str, float]]]:
    """Rupees per post-event share: a dividend with an ex-date before a share-count event is scaled by its factor."""
    out = {}
    for t, rows in (dividends or {}).items():
        ev = events.get(t)
        out[t] = [(d, round(a * factor_before(ev, d)[0], 6)) for d, a in rows] if ev else list(rows)
    return out


def restate_closes(closes: list[list], events: list[dict] | None) -> list[list]:
    """[[date, close]] with every close dated before an event's ex-date on the post-event basis."""
    if not events:
        return closes
    return [[d, round(float(c) * factor_before(events, d)[0], 4)] for d, c in closes]
