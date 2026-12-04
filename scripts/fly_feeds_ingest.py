"""Actions side of the Fly feed fetcher (owner route (iii), 2026-12-03). [UNVERIFIED] until the owner's
FLY_API_TOKEN exists and a machine has run.

Reads the throwaway machine's log on stdin, takes the LAST `FEEDS_JSON {...}` line, checks its schema, and writes
only derived records, with Actions as the only writer to the repo:
  * TRI: new dates appended to the committed CSVs (date,tri). A date already in a file is never rewritten
    (append-only, the same rule update_records.update_tri follows).
  * results/fly_feeds.json: the results calendar and corporate-action events, with the source per row, for the EOD
    scan to read as a third source (not wired in this PR).
  * results/fly_feeds_state.json: per run, which feeds NSE refused; the stop rule moves a feed's primary to BSE after
    3 consecutive weekday refusals, and the scan says so.

    flyctl logs ... | python scripts/fly_feeds_ingest.py
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import fly_feed_fetcher as FF  # noqa: E402

TRI_FILES = {"NIFTY MIDCAP 150": ROOT / "diagnostics" / "research" / "benchmarks" / "tri" / "nifty_midcap_150_tri.csv",
             "NIFTY MIDCAP150 MOMENTUM 50": ROOT / "diagnostics" / "research" / "benchmarks" / "tri" /
             "nifty_midcap150_momentum_50_tri.csv"}
FEEDS = ROOT / "results" / "fly_feeds.json"
STATE = ROOT / "results" / "fly_feeds_state.json"


def parse(log_text: str) -> dict:
    lines = [x for x in log_text.splitlines() if "FEEDS_JSON " in x]
    if not lines:
        raise ValueError("no FEEDS_JSON line in the machine log")
    doc = json.loads(lines[-1].split("FEEDS_JSON ", 1)[1])
    if doc.get("schema_version") != FF.SCHEMA or not {"date", "tri", "status", "used"} <= set(doc):
        raise ValueError("FEEDS_JSON schema mismatch")
    for sym, evs in (doc.get("corporate_actions") or {}).items():
        assert all(set(e) == {"ex_date", "kind", "source"} for e in evs), sym
    for sym, evs in (doc.get("results_calendar") or {}).items():
        assert all(set(e) == {"date", "source"} for e in evs), sym
    return doc


def append_tri(doc: dict, files: dict = TRI_FILES) -> dict:
    added = {}
    for name, rows in (doc.get("tri") or {}).items():
        f = files.get(name)
        if f is None or not f.exists():
            continue
        with open(f, newline="", encoding="utf-8") as fh:
            have = {r["date"] for r in csv.DictReader(fh)}
        new = [(d, v) for d, v in rows if d not in have and d > max(have, default="")]
        if new:
            with open(f, "a", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh, lineterminator="\n")
                for d, v in new:
                    w.writerow([d, f"{v:.12g}"])
        added[name] = len(new)
    return added


def update_state(doc: dict, path: Path = STATE) -> dict:
    st = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"history": []}
    nse = (doc.get("status") or {}).get("nse") or {}
    refused = {f: not str(nse.get(f, "")).startswith("ok") for f in ("corporate_actions", "results_calendar")}
    st["history"] = [h for h in st["history"] if h["date"] != doc["date"]] + [{"date": doc["date"], "refused": refused}]
    st["history"] = st["history"][-30:]
    st["primary"] = {f: FF.stop_rule(st["history"], f) for f in ("corporate_actions", "results_calendar")}
    st["note"] = ("BSE is primary for " + ", ".join(f for f, v in st["primary"].items() if v == "bse") +
                  " (NSE refused 3 consecutive weekdays)") if "bse" in st["primary"].values() else "NSE primary"
    path.write_text(json.dumps(st, indent=1) + "\n", encoding="utf-8")
    return st


def main() -> int:
    doc = parse(sys.stdin.read())
    added = append_tri(doc)
    FEEDS.write_text(json.dumps({k: doc[k] for k in ("date", "unverified", "results_calendar", "corporate_actions",
                                                     "used", "status")}, indent=1, sort_keys=True) + "\n",
                     encoding="utf-8")
    st = update_state(doc)
    print(json.dumps({"date": doc["date"], "tri_rows_added": added, "used": doc["used"], "primary": st["primary"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
