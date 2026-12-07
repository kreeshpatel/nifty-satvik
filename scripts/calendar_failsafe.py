"""Holiday-calendar fail-safe past the published NSE list (owner decision 6, 2026-12-06).

`config.NSE_HOLIDAYS` is authoritative only through `config.NSE_HOLIDAYS_COVERED_THROUGH` (2026-12-31); NSE had not
published its 2027 trading-holiday list on 2026-12-07. Past that date the calendar falls back to "every weekday is a
session", so an unlisted holiday would read as a session and a vendor bar dated on it could fill a buy or fire a stop.

This job closes that gap from data. For a weekday D past the covered calendar, checked at or after the deadline
(19:00 IST on D):

* the exchange published D's bhavcopy           -> D is a session; nothing recorded (a row previously written for D
                                                   becomes 'published_late', AMBER: D is a session again);
* no bhavcopy (no file, or a stale copy of an   -> D is recorded 'no_bhavcopy' in config.NSE_FAILSAFE_RECORD. The
  earlier session's file)                          trading calendar then treats D as a NON-trading day: no fills, no
                                                   stop actions. AMBER;
* the archive host could not be reached          -> nothing recorded (D stays a session under the weekday rule),
                                                   AMBER "unknown". Suppressing every stop because a download failed
                                                   would be a larger risk than the one this guards.

It can only REMOVE sessions from the weekday rule, never add one; inside the covered window it does nothing. It
writes results/calendar_failsafe.json for scan health. It never raises: any error is an AMBER line.

    python scripts/calendar_failsafe.py [--date YYYY-MM-DD] [--now-ist YYYY-MM-DDTHH:MM]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config as CFG  # noqa: E402
from nq.data import trading_calendar as TC  # noqa: E402

FIELDS = ["date", "status", "checked_at_ist", "detail"]
RECHECK_DAYS = 10          # earlier 'no_bhavcopy' rows this recent are re-checked for a late publication
OUT = ROOT / "results" / "calendar_failsafe.json"
GREEN, AMBER = "GREEN", "AMBER"


def record_path() -> Path:
    p = Path(CFG.NSE_FAILSAFE_RECORD)
    return p if p.is_absolute() else ROOT / p


def deadline() -> time:
    hh, mm = CFG.NSE_BHAVCOPY_DEADLINE_IST.split(":")
    return time(int(hh), int(mm))


def read_record(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["date"][:10]: r for r in csv.DictReader(ln for ln in fh if not ln.startswith("#"))}


def write_record(path: Path, rows: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("# Weekdays past the published NSE holiday list with no bhavcopy by 19:00 IST (owner decision 6,\n"
                 "# 2026-12-06). status no_bhavcopy = non-trading day (no fills, no stop actions); published_late =\n"
                 "# a session again. Written by scripts/calendar_failsafe.py; read by nq/data/trading_calendar.py.\n")
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for k in sorted(rows):
            w.writerow({f: rows[k].get(f, "") for f in FIELDS})


def fetch_status(d: date, session=None) -> tuple[str, str]:
    """('published'|'no_bhavcopy'|'unreachable', detail) for D's bhavcopy on the exchange archive. In memory only:
    nothing is cached or written (the same host, headers and politeness as nq.data.bhavcopy)."""
    try:
        from nq.data import bhavcopy as BC
        pol = BC._Polite(session)
        u = BC.urls(d)
        code, body = pol.get(u["full"])
        if code == 200 and body[:6] == b"SYMBOL":
            kind, df = BC._dated("full", BC.parse_full(body, d), d)
            return ("published", "full") if df is not None else ("no_bhavcopy", kind)
        if code not in (200, 404):
            return "unreachable", f"full bhavcopy HTTP {code}"
        code2, cm = pol.get(u["cm"])
        if code2 == 200 and cm[:2] == b"PK":
            kind, df = BC._dated("legacy", BC.parse_legacy(cm, None, d), d)
            return ("published", "legacy") if df is not None else ("no_bhavcopy", kind)
        if code2 not in (200, 404):
            return "unreachable", f"legacy bhavcopy HTTP {code2}"
        return "no_bhavcopy", "no file on either path"
    except Exception as exc:  # noqa: BLE001 - blocked or offline: unknown, never a closure
        return "unreachable", f"{type(exc).__name__}: {exc}"


def run(day: date, now_ist: datetime, fetch=fetch_status, path: Path | None = None) -> dict:
    """Decide D (and re-check recent 'no_bhavcopy' rows). Returns the scan-health record; writes the CSV record."""
    path = path or record_path()
    flags: list[dict] = []
    rec = {"as_of": day.isoformat(), "checked_at_ist": now_ist.strftime("%Y-%m-%dT%H:%M"),
           "covered_through": TC.covered_through(), "deadline_ist": CFG.NSE_BHAVCOPY_DEADLINE_IST,
           "mode": "fail-safe (can only remove sessions)", "status": GREEN, "flags": flags, "decided": None}
    try:
        rows = read_record(path)
        changed = False
        todo: list[date] = []
        if day.weekday() < 5 and day.isoformat() > TC.covered_through():
            if now_ist.date() > day or (now_ist.date() == day and now_ist.time() >= deadline()):
                todo.append(day)
            else:
                rec["decided"] = "before the deadline: not decided"
        elif day.isoformat() <= TC.covered_through():
            rec["decided"] = "inside the published calendar: the list decides"
        else:
            rec["decided"] = "weekend: not a session"
        for k, r in rows.items():
            dk = date.fromisoformat(k)
            if r.get("status") == TC.FAILSAFE_CLOSED and dk != day and timedelta(0) < day - dk <= timedelta(RECHECK_DAYS):
                todo.append(dk)
        stamp = now_ist.strftime("%Y-%m-%dT%H:%M")
        for d in todo:
            status, detail = fetch(d)
            iso = d.isoformat()
            prior = rows.get(iso, {}).get("status")
            if status == "published":
                if prior == TC.FAILSAFE_CLOSED:
                    rows[iso] = {"date": iso, "status": "published_late", "checked_at_ist": stamp, "detail": detail}
                    changed = True
                    flags.append({"date": iso, "flag": AMBER, "what": "bhavcopy published after the deadline: the "
                                  "day is a session again; actions withheld on it may now be due"})
                if d == day:
                    rec["decided"] = "session (bhavcopy published)"
            elif status == "no_bhavcopy":
                if prior != TC.FAILSAFE_CLOSED:
                    rows[iso] = {"date": iso, "status": TC.FAILSAFE_CLOSED, "checked_at_ist": stamp, "detail": detail}
                    changed = True
                flags.append({"date": iso, "flag": AMBER, "what": f"no bhavcopy by {CFG.NSE_BHAVCOPY_DEADLINE_IST} "
                              f"IST ({detail}): treated as a non-trading day (no fills, no stop actions); the 2027 "
                              f"NSE holiday list is not loaded"})
                if d == day:
                    rec["decided"] = "non-trading day (fail-safe)"
            else:
                flags.append({"date": iso, "flag": AMBER, "what": f"bhavcopy status unknown ({detail}): the day stays "
                              f"a session under the weekday rule"})
                if d == day:
                    rec["decided"] = "unknown (archive unreachable): weekday rule"
        if changed:
            write_record(path, rows)
    except Exception as exc:  # noqa: BLE001 - never stop the EOD chain
        flags.append({"date": day.isoformat(), "flag": AMBER, "what": f"fail-safe job error: {type(exc).__name__}: {exc}"})
    if flags:
        rec["status"] = AMBER
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--date")
    ap.add_argument("--now-ist")
    a = ap.parse_args(argv)
    now = datetime.fromisoformat(a.now_ist) if a.now_ist else TC.now_ist().replace(tzinfo=None)
    day = date.fromisoformat(a.date) if a.date else now.date()
    rec = run(day, now)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rec, indent=1), encoding="utf-8")
    print(f"calendar fail-safe {day}: {rec['status']} — {rec['decided']}", flush=True)
    for f in rec["flags"]:
        print(f"::warning::calendar fail-safe {f['date']}: {f['what']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
