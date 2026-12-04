"""Backfill the SHADOW pre-trade grade (IDEA-27) into results/issued_calls.json, marked "backfilled".

    NQ_ROOT=C:/nifty-satvik python pipelines/diagnostics/backfill_pretrade_grade_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl

Each call is graded at its issued_date (the signal Friday) from data on or before that date only: the live cron's
OHLCV cache (the same series the Saturday scan reads), the PR-zip board-meeting intimations filed by that date, the
ASM circular history (results/surveillance_record.json starts 2026-12-02, after every call), the PIT peer cluster, the
call record's positions open at that date, and the Momentum 50 list [assumed current constituents]. The grade ->
P(win) table is the frozen fit (grade_table.json). Every other field is asserted byte-identical before the file is
written. Only derived figures are committed, never raw prices.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import pretrade_grade as PGL  # noqa: E402

REC = ROOT / "results" / "issued_calls.json"
OUT = ROOT / "diagnostics" / "research" / "2026-12_pretrade_grade"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    raw_text = REC.read_text(encoding="utf-8")
    assert json.dumps(json.loads(raw_text), indent=2, ensure_ascii=False) + "\n" == raw_text.replace("\r\n", "\n")
    rec = json.loads(raw_text)
    for r in rec["rows"]:
        for k in PGL.FIELDS:
            r.pop(k, None)
    before = copy.deepcopy(rec["rows"])
    ohlcv = pd.read_pickle(a.live_ohlcv)
    dates = [r["issued_date"] for r in rec["rows"]]
    inputs = PGL.load_inputs(min(dates), max(dates))
    rep = PGL.apply_shadow_grade(rec["rows"], ohlcv, None, source="backfilled", inputs=inputs)
    for x, y in zip(before, rec["rows"]):
        assert {k: v for k, v in y.items() if k not in PGL.FIELDS} == x, x["id"]
    REC.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rows = rec["rows"]
    per = pd.DataFrame([{"id": r["id"], "issued_date": r["issued_date"], "state": r["state"],
                         "shadow_grade": r["shadow_grade"], "shadow_p_win": r["shadow_p_win"],
                         "score": r["shadow_grade_score"], "missing": ";".join(r["shadow_grade_missing"] or []),
                         **{f"s_{k}": (r["shadow_grade_factors"] or {}).get(k, {}).get("score") for k in
                            ("ext", "gap_through", "liquidity", "event", "crash", "cluster", "index_overlap")}}
                        for r in rows])
    per.to_csv(OUT / "backfill_per_call.csv", index=False)
    res = {"as_of": rec["as_of"], "n_calls": len(rows), "n_graded": len(rep),
           "grade": dict(Counter(r["shadow_grade"] for r in rows)),
           "missing": dict(Counter(m for r in rows for m in (r["shadow_grade_missing"] or []))),
           "bm_zip_days_read": len(inputs["bm_days"]),
           "asm_history_to": str(inputs["asm"]["date"].max().date()) if inputs["asm"] is not None else None,
           "live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}
    (OUT / "backfill_report.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
