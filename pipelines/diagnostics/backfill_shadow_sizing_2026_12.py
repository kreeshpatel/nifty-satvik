"""Backfill the SHADOW sizing fields into results/issued_calls.json and report live sizing vs the two shadow outputs.

    python pipelines/diagnostics/backfill_shadow_sizing_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl

Owner revision 2026-12-03: two labelled outputs. standalone_size_* (per call, heat cap OFF) and book_size_fills
(the Rs 10L paper book's fills from results/brain/position_log.csv.gz, heat cap ON against the book's actual
open positions). The gap stress uses each
stock's price band from results/surveillance_record.json at the signal date, 20% fallback flagged. The first
revision's single shadow_* output is removed. Every other field is asserted byte-identical before the file is
written. Binding caps and rupee-risk dispersion are reported separately for each output. Only derived figures are
committed, never raw prices.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import shadow_sizing as SS  # noqa: E402

REC = ROOT / "results" / "issued_calls.json"
OUT = ROOT / "diagnostics" / "research" / "2026-12_sizing_shadow"


def dispersion(v) -> dict:
    v = np.asarray([x for x in v if x is not None and x > 0], float)
    if not len(v):
        return {"n": 0}
    return {"n": int(len(v)), "min": float(v.min()), "median": float(np.median(v)), "max": float(v.max()),
            "max_over_min": float(v.max() / v.min()), "p90_over_p10": float(np.percentile(v, 90) / np.percentile(v, 10))}


def _gap(vals):
    v = [x for x in vals if x is not None]
    return max(v) if v else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    from nq.data.surveillance import load_record
    raw_text = REC.read_text(encoding="utf-8")
    rec = json.loads(raw_text)
    old_keys = ("shadow_size_shares", "shadow_size_inr", "shadow_risk_inr", "shadow_binding_cap",
                "shadow_gap3x_loss_x_budget")                    # the first revision's single output, retired
    drop = set(old_keys) | set(SS.SHADOW_FIELDS)
    for r in rec["rows"]:
        for k in drop:
            r.pop(k, None)
    before = copy.deepcopy(rec["rows"])
    ohlcv = pd.read_pickle(a.live_ohlcv)
    log = pd.read_csv(ROOT / "results" / SS.POSITION_LOG)
    rep = SS.apply_shadow_sizing(rec["rows"], ohlcv, bands=load_record(), book_log=log)
    for x, y in zip(before, rec["rows"]):                      # every live field byte-identical
        assert {k: v for k, v in y.items() if k not in SS.SHADOW_FIELDS} == x, x["id"]
    # the committed record is indent-2, non-ASCII kept; refuse to rewrite a file that does not round-trip
    assert json.dumps(json.loads(raw_text), indent=2, ensure_ascii=False) + "\n" == raw_text.replace("\r\n", "\n")
    REC.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    rows = rec["rows"]
    filled = [r for r in rows if r.get("state") in ("FILLED", "EXITED")]
    book = [b for b in rep["book"] if "skipped" not in b]
    per = pd.DataFrame([{"id": r["id"], "state": r["state"], "live_size_inr": r.get("size_inr"),
                         "live_risk_inr": r.get("risk0_inr"),
                         **{k: r[k] for k in SS.STANDALONE_FIELDS}} for r in rows])
    OUT.mkdir(parents=True, exist_ok=True)
    per.to_csv(OUT / "per_call.csv", index=False)
    pd.DataFrame(rep["book"]).to_csv(OUT / "per_book_fill.csv", index=False)
    sa = [r for r in rows if r["standalone_size_binding_cap"] is not None]
    res = {"as_of": rec["as_of"], "n_calls": len(rows), "n_filled": len(filled),
           "standalone": {
               "heat_cap": "OFF", "n_sized": len(sa),
               "binding_cap_all": dict(Counter(r["standalone_size_binding_cap"] for r in rows)),
               "binding_cap_filled": dict(Counter(r["standalone_size_binding_cap"] for r in filled)),
               "n_zero_size": sum(1 for r in sa if r["standalone_size_shares"] == 0),
               "risk_dispersion_all": dispersion([r["standalone_size_risk_inr"] for r in sa]),
               "risk_dispersion_filled": dispersion([r["standalone_size_risk_inr"] for r in filled]),
               "band_source": dict(Counter(r["standalone_size_band_source"] for r in sa)),
               "band_pct_from_record": dict(Counter(r["standalone_size_band_pct"] for r in sa
                                                    if r["standalone_size_band_source"] == "record")),
               "gap3x_x_budget_max": _gap(r["standalone_size_gap3x_x_budget"] for r in sa),
               "circuit_x_budget_max": _gap(r["standalone_size_circuit_x_budget"] for r in sa),
               "circuit_x_budget_max_record_band": _gap(r["standalone_size_circuit_x_budget"] for r in sa
                                                        if r["standalone_size_band_source"] == "record"),
               "circuit_x_budget_median": float(np.median([r["standalone_size_circuit_x_budget"] for r in sa]))},
           "book": {
               "heat_cap": "ON (6% of the book's equity, its actual open positions from results/brain/position_log.csv.gz)", "n_fills": len(rep["book"]),
               "n_sized": len(book), "n_joined_to_a_call": sum(1 for b in book if b.get("joined_call")),
               "skipped": [b for b in rep["book"] if "skipped" in b],
               "binding_cap": dict(Counter(b["binding_cap"] for b in book)),
               "n_zero_size": sum(1 for b in book if b["shares"] == 0),
               "risk_dispersion": dispersion([b["risk_inr"] for b in book]),
               "open_heat_pct_at_fill": [b["open_heat_pct"] for b in book],
               "risk_dispersion_actual": dispersion([b["actual_risk_inr"] for b in book]),
               "band_source": dict(Counter(b["band_source"] for b in book)),
               "gap3x_x_budget_max": _gap(b["gap3x_x_budget"] for b in book),
               "circuit_x_budget_max": _gap(b["circuit_x_budget"] for b in book),
               "actual_vs_shadow_shares": [(b["trade_id"], b["actual_shares"], b["shares"], b["binding_cap"], b["open_heat_pct"]) for b in book]},
           "live": {"risk_dispersion_filled": dispersion([r.get("risk0_inr") for r in filled]),
                    "risk_dispersion_hybrid_filled": dispersion([
                        float(r["sh0"]) * max(float(r["risk0_inr"]) / float(r["sh0"]),
                                              SS.atr13(ohlcv.get(r["ticker"]), SS.call_date(r)) or 0.0)
                        for r in filled if r.get("sh0") and r.get("risk0_inr")])},
           "notes": dict(Counter(n for x in rep["standalone"] for n in x["notes"])),
           "live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}
    (OUT / "report.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
