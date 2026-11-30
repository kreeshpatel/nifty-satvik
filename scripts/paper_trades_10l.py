"""Append-only record of the ₹10L paper book's CLOSED trades — results/paper_trades_10l.jsonl.

WHY. The ₹10L capital book (`out_paper` in the weekly cron) is rebuilt from inception every scan and its
closed-trade ledger (`led_paper`) was never written anywhere: only its open positions
(paper_portfolio_weekly.json) and daily holdings (brain/position_log.csv.gz) were. So "did the ₹10L book
take this call, and how did it end" had no durable answer, and a rebuild could silently rewrite it.

APPEND-ONLY. One JSON line per closed trade, keyed `trade_id = TICKER:entry_date`. A line, once written, is
NEVER rewritten or deleted. If a later rebuild disagrees with a written trade, a separate
`{"kind": "restatement", ...}` line records the new values beside the old ones; the original stays.

PROVENANCE.
  recorded  written by the weekly scan from the engine's own closed-trade record (led_paper), as decided.
  inferred  back-filled from the write-once archives before the scan wrote this file. The entry side
            (entry_date, entry price, shares, stop) is read from archived paper_portfolio_weekly.json
            snapshots; the exit side is taken from the signal ledger's row for the same ticker, entry date
            and entry price (`exit_source = "signal_ledger_match"`: same rules, same fill, so the same exit),
            and is null when no such row exists: exit_* = null, exit_reason = "exit_unknown: archived fill
            matches no ledger row", and `mismatch` says in one line why. Such a trade is kept, never dropped
            or guessed. `inferred_fields` lists what was not recorded.

    python scripts/paper_trades_10l.py      # back-fill from committed artifacts (only appends new trade_ids)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUT_FILE = "paper_trades_10l.jsonl"
SCHEMA_VERSION = 1


def read_lines(path: Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def trades_written(path: Path) -> dict[str, dict]:
    """{trade_id: the FIRST trade line written for it} (restatement lines are not trades)."""
    out: dict[str, dict] = {}
    for r in read_lines(path):
        if r.get("kind", "trade") == "trade":
            out.setdefault(r["trade_id"], r)
    return out


_COMPARE = ("entry", "exit_date", "exit_price", "exit_reason", "r_multiple")
# Note: an inferred line whose exit is unknown is restated by the first RECORDED line for the same trade_id;
# that is how a later scan supplies the exit without ever rewriting the inferred line.


def append(path: Path, rows: list[dict], as_of: str) -> dict:
    """Append trades whose trade_id is new; for a known id whose values changed, append a restatement line.

    Never opens the file for anything but append. Returns counts.
    """
    have = trades_written(path)
    restated_already = {(r["trade_id"], json.dumps(r.get("new"), sort_keys=True))
                        for r in read_lines(path) if r.get("kind") == "restatement"}
    new, rest = [], []
    for r in rows:
        old = have.get(r["trade_id"])
        if old is None:
            new.append(dict(r, kind="trade", schema_version=SCHEMA_VERSION, written_as_of=as_of))
            have[r["trade_id"]] = r
            continue
        if old.get("provenance") == "inferred" and r.get("provenance") == "inferred":
            continue
        diff = {k: r.get(k) for k in _COMPARE if r.get(k) is not None and old.get(k) != r.get(k)}
        if diff and (r["trade_id"], json.dumps(diff, sort_keys=True)) not in restated_already:
            rest.append({"kind": "restatement", "trade_id": r["trade_id"], "as_of": as_of,
                         "provenance": r.get("provenance"), "old": {k: old.get(k) for k in diff}, "new": diff})
    if new or rest:
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            for r in new + rest:
                fh.write(json.dumps(r, sort_keys=True, default=str) + "\n")
    return {"appended": len(new), "restatements": len(rest)}


def rows_from_engine(led_paper: list[dict]) -> list[dict]:
    """Closed trades exactly as the engine recorded them (the rec dicts of R94.backtest's ledger)."""
    out = []
    for r in led_paper or []:
        ed = str(r["entry_date"])[:10]
        out.append({
            "trade_id": f"{r['tkr']}:{ed}", "ticker": r["tkr"], "entry_date": ed,
            "entry": round(float(r["entry"]), 2), "stop0": r.get("stop0"),
            "exit_date": str(r.get("exit_date"))[:10] if r.get("exit_date") is not None else None,
            "exit_price": r.get("exit_px"), "exit_reason": r.get("reason"), "r_multiple": r.get("R"),
            "net_pnl": r.get("net_pnl"), "half_date": str(r["half_date"])[:10] if r.get("half_date") is not None else None,
            "half_price": r.get("half_px"), "held_weeks": r.get("held_weeks"),
            "provenance": "recorded", "source": "weekly scan (led_paper)", "exit_source": "engine",
            "inferred_fields": [],
        })
    return out


EXIT_UNKNOWN = "exit_unknown: archived fill matches no ledger row"


def _days(a: str, b: str) -> int:
    from datetime import date
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)


def _mismatch(t: str, ed: str, entry, first_seen: str, last_seen: str, ledger: list[dict], arch_ledgers: list[tuple[str, list]],
              paper_snaps: list[tuple[str, dict]]) -> str:
    """One line: why this archived Rs 10L fill matches no current signal-ledger row. Measured, not guessed."""
    parts = []
    try:
        from nq.data.trading_calendar import is_session
        if not is_session(ed):
            parts.append(f"{ed} is not an NSE session (a closed-market bar, later purged)")
    except Exception:  # noqa: BLE001 - the calendar is a nicety here
        pass
    near = sorted((r for r in ledger if r.get("ticker") == t and _days(str(r.get("signal_date"))[:10], ed) <= 10),
                  key=lambda r: _days(str(r["signal_date"])[:10], ed))
    if near:
        r = near[0]
        rd, rp = str(r["signal_date"])[:10], r.get("entry")
        if rd == ed:
            parts.append(f"same fill date, but the ledger's price is {rp} vs {entry} archived (the series was re-based after the fill)")
        else:
            parts.append(f"the ledger fills {t} on {rd} @ {rp}, not {ed} @ {entry}")
    else:
        gone = [(lab, r) for lab, led in arch_ledgers for r in led
                if r.get("ticker") == t and _days(str(r.get("signal_date"))[:10], ed) <= 10]
        if gone:
            lab = gone[-1][0]
            r = next((r for lb, r in gone if lb == first_seen), gone[0][1])   # same snapshot as the archived fill
            rd = str(r["signal_date"])[:10]
            when = "a day apart" if _days(rd, ed) == 1 else ("same day" if rd == ed else f"{_days(rd, ed)} days apart")
            parts.append(f"the ledger filled {t} on {rd} @ {r.get('entry')} ({when}; the capped book filled later "
                         f"@ {entry}), and that ledger trade was dropped by a rebuild after {lab}")
        else:
            parts.append(f"no ledger fill for {t} near {ed}: a Rs 10L-only fill")
    later = sorted({str(v.get("entry_date"))[:10] for lab, pos in paper_snaps if lab > last_seen
                    for tk, v in pos.items() if tk == t and str(v.get("entry_date"))[:10] != ed
                    and _days(str(v.get("entry_date"))[:10], ed) <= 60})
    if later:
        parts.append(f"later Rs 10L rebuilds hold {t} from {', '.join(later)} instead")
    return "; ".join(parts)


def rows_from_archives(archive_dir: Path, current_portfolio: dict, ledger: list[dict]) -> list[dict]:
    """Back-fill: positions seen in archived Rs 10L snapshots that are no longer held now.

    The entry side is the FIRST archived value. An exit is filled only from a signal-ledger row with the same
    ticker, entry date and entry price; otherwise every exit field is null, exit_reason says so, and `mismatch`
    states in one line why the fill matches no ledger row. Nothing is dropped and nothing is guessed.
    """
    seen: dict[tuple, dict] = {}
    paper_snaps: list[tuple[str, dict]] = []
    arch_ledgers: list[tuple[str, list]] = []
    for d in sorted(p for p in Path(archive_dir).iterdir() if p.is_dir()):
        f = d / "paper_portfolio_weekly.json"
        if not f.exists():
            continue
        pos = json.loads(f.read_text(encoding="utf-8")).get("positions") or {}
        paper_snaps.append((d.name, pos))
        h = d / "signals_history_weekly.json"
        if h.exists():
            arch_ledgers.append((d.name, json.loads(h.read_text(encoding="utf-8"))))
        for t, v in pos.items():
            k = (t, str(v.get("entry_date"))[:10])
            rec = seen.setdefault(k, {"first": d.name, "entry": v.get("entry_price"), "shares": v.get("shares"),
                                      "stop": v.get("atr_stop")})
            rec["last"] = d.name
    now = {(t, str(v.get("entry_date"))[:10]) for t, v in (current_portfolio.get("positions") or {}).items()}
    out = []
    for (t, ed), v in sorted(seen.items(), key=lambda x: (x[0][1], x[0][0])):
        if (t, ed) in now:
            continue
        m = [r for r in ledger if r.get("ticker") == t and str(r.get("signal_date"))[:10] == ed
             and r.get("status") != "ACTIVE" and v["entry"] is not None
             and abs(float(r["entry"]) - float(v["entry"])) < 0.01]
        row = {"trade_id": f"{t}:{ed}", "ticker": t, "entry_date": ed, "entry": v["entry"], "shares": v["shares"],
               "stop_last_seen": v["stop"], "first_seen_in": v["first"], "last_seen_in": v["last"],
               "provenance": "inferred", "source": "results/archive/*/paper_portfolio_weekly.json",
               "inferred_fields": ["exit_date", "exit_price", "exit_reason", "r_multiple"]}
        if m:
            r = m[0]
            row.update(exit_date=r.get("close_date"), exit_price=r.get("close_price"), exit_reason=r.get("exit_reason"),
                       r_multiple=r.get("r_multiple"), exit_source="signal_ledger_match")
        else:
            row.update(exit_date=None, exit_price=None, exit_reason=EXIT_UNKNOWN, r_multiple=None, exit_source=None,
                       mismatch=_mismatch(t, ed, v["entry"], v["first"], v["last"], ledger, arch_ledgers, paper_snaps))
        out.append(row)
    return out


def trades_current(path: Path) -> dict[str, dict]:
    """{trade_id: trade} with every later restatement's `new` values applied (the file itself is untouched)."""
    return current_from_lines(read_lines(path))


def current_from_lines(lines: list[dict]) -> dict[str, dict]:
    """trades_current over already-read lines (the dashboard reads the file over the network). Annotation lines
    never change a trade."""
    out: dict[str, dict] = {}
    for r in lines or []:
        if r.get("kind", "trade") == "trade":
            out.setdefault(r["trade_id"], dict(r))
        elif r.get("kind") == "restatement" and r["trade_id"] in out:
            out[r["trade_id"]].update(r.get("new") or {})
            if (r.get("new") or {}).get("exit_price") is not None and out[r["trade_id"]].get("exit_reason") == EXIT_UNKNOWN:
                out[r["trade_id"]]["exit_reason"] = (r.get("new") or {}).get("exit_reason")
    return out


# ── annotations: append-only notes on a trade or an open position; they never change its numbers ─────
ANNOTATION_CODES = ("vendor_price_entry",)


def annotations_from_lines(lines: list[dict]) -> list[dict]:
    return [r for r in lines or [] if r.get("kind") == "annotation"]


def annotate(path: Path, *, trade_id: str, ticker: str, entry_date: str, code: str, note: str, evidence: dict,
             as_of: str) -> bool:
    """Append one annotation line (never rewrites). A second identical (trade_id, code) annotation is a no-op.

    `trade_id` follows the trade lines' TICKER:entry_date form, so an annotation can name a position that is
    still open (it has no trade line yet)."""
    if code not in ANNOTATION_CODES:
        raise ValueError(f"unknown annotation code {code!r}")
    if any(a.get("trade_id") == trade_id and a.get("code") == code for a in annotations_from_lines(read_lines(path))):
        return False
    line = {"kind": "annotation", "schema_version": SCHEMA_VERSION, "trade_id": trade_id, "ticker": ticker,
            "entry_date": entry_date, "code": code, "note": note, "evidence": evidence, "written_as_of": as_of}
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(line, sort_keys=True, default=str) + "\n")
    return True


def write_from_scan(sd: Path, led_paper: list[dict], as_of: str) -> dict:
    """Weekly cron hook: append the engine's closed ₹10L trades. Called after the history is written."""
    return append(Path(sd) / OUT_FILE, rows_from_engine(led_paper), as_of)


def main(argv=None) -> int:
    sd = ROOT / "results"
    cur = json.loads((sd / "paper_portfolio_weekly.json").read_text(encoding="utf-8"))
    ledger = json.loads((sd / "signals_history_weekly.json").read_text(encoding="utf-8"))
    as_of = json.loads((sd / "signals_today_weekly.json").read_text(encoding="utf-8"))["generated_at"]
    rows = rows_from_archives(sd / "archive", cur, ledger)
    res = append(sd / OUT_FILE, rows, as_of)
    w = trades_written(sd / OUT_FILE)
    n_inf = sum(r.get("provenance") == "inferred" for r in w.values())
    n_exit = sum(r.get("exit_source") == "signal_ledger_match" for r in w.values())
    print(f"Rs 10L closed trades -> {sd / OUT_FILE}: {res} | written {len(w)} "
          f"(recorded {len(w) - n_inf}, inferred {n_inf}: exit matched {n_exit}, exit unknown {n_inf - n_exit})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
