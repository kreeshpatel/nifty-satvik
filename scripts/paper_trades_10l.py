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
            and is null when no such row exists (`exit_source = null`; the position left the archived
            snapshots but the artifacts cannot say how). `inferred_fields` lists what was not recorded.

    python scripts/paper_trades_10l.py      # back-fill from committed artifacts (only appends new trade_ids)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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


def rows_from_archives(archive_dir: Path, current_portfolio: dict, ledger: list[dict]) -> list[dict]:
    """Back-fill: positions seen in archived ₹10L snapshots that are no longer held now."""
    seen: dict[tuple, dict] = {}
    for d in sorted(p for p in Path(archive_dir).iterdir() if p.is_dir()):
        f = d / "paper_portfolio_weekly.json"
        if not f.exists():
            continue
        for t, v in (json.loads(f.read_text(encoding="utf-8")).get("positions") or {}).items():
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
               "provenance": "inferred", "source": "results/archive/*/paper_portfolio_weekly.json"}
        if m:
            r = m[0]
            row.update(exit_date=r.get("close_date"), exit_price=r.get("close_price"), exit_reason=r.get("exit_reason"),
                       r_multiple=r.get("r_multiple"), exit_source="signal_ledger_match",
                       inferred_fields=["exit_date", "exit_price", "exit_reason", "r_multiple"])
        else:
            row.update(exit_date=None, exit_price=None, exit_reason=None, r_multiple=None, exit_source=None,
                       inferred_fields=["exit_date", "exit_price", "exit_reason", "r_multiple"],
                       note=(f"left the archived ₹10L snapshots after {v['last']}; no signal-ledger row with the "
                             "same entry date and price, so the exit (or a rebuild restatement) is not recoverable"))
        out.append(row)
    return out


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
