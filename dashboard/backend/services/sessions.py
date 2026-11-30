"""NSE trading sessions between two dates, for every 'days held' figure on the site (owner 2026-11-30).

Uses the repo's exchange calendar (nq/data/trading_calendar.sessions_between), so holidays and special sessions
count as the exchange counts them. Replaces weeks x 5 and calendar-day counts at display time; the cron's own
fields are left as written.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parents[3])


def sessions_held(entry_date: str | None, as_of: str | None = None) -> int | None:
    """Sessions from the entry (inclusive) to as_of (inclusive; default today). None if unknown."""
    if not entry_date:
        return None
    try:
        if _ROOT not in sys.path:
            sys.path.append(_ROOT)
        from nq.data.trading_calendar import sessions_between
        end = (as_of or date.today().isoformat())[:10]
        return len(sessions_between(str(entry_date)[:10], end, include_start=True, include_end=True))
    except Exception:  # noqa: BLE001 - an unknown count is shown as unknown, never guessed
        return None
