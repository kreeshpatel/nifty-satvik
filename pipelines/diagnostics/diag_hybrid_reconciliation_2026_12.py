"""MEASUREMENT (re-run, no new method): the hybrid R reconciliation table for the filled calls of results/issued_calls.json.

    python pipelines/diagnostics/diag_hybrid_reconciliation_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl

Hybrid R per #257 (scripts/call_metrics.apply_hybrid): weekly ATR13 at the signal week from the live cache. Writes
only derived per-call figures; no raw price data. Until the 2026-12-05 scan writes the hybrid fields into the record,
this script supplies them from the same definition.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import call_metrics as CM  # noqa: E402

OUT = ROOT / "diagnostics" / "research" / "2026-12_hybrid_reconciliation"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    rec = json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    rows = copy.deepcopy(rec["rows"])
    raw = pd.read_pickle(a.live_ohlcv)
    atr = {}
    for r in rows:
        if r.get("state") in ("FILLED", "EXITED") and r.get("entry_date"):
            df = raw[r["ticker"]]
            atr[r["id"]] = CM.weekly_atr13_at(df.index, df["High"], df["Low"], df["Close"], r["entry_date"])
    CM.apply_hybrid(rows, atr)
    tab = CM.hybrid_reconciliation(rows)
    per = pd.DataFrame([{k: r.get(k) for k in ("id", "state", "r_gross", "r_net", "r_unit_hybrid", "atr13_signal",
                                                 "r_hybrid", "designed_r_flag")}
                        for r in rows if r.get("state") in ("FILLED", "EXITED")])
    OUT.mkdir(parents=True, exist_ok=True)
    per.to_csv(OUT / "per_call.csv", index=False)
    res = {"as_of": rec["as_of"], "n_filled": int(len(per)), "table": tab,
           "rp06_reference": {"file": "diagnostics/research/2026-12_rp06_post_trade.md",
                              "all_calls_designed_hybrid_excess": [-0.498, -0.351, 0.099]},
           "live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}
    (OUT / "reconciliation.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
