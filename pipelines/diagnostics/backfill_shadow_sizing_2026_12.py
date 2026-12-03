"""Backfill the SHADOW sizing fields into results/issued_calls.json and report live Rs 2L sizing vs shadow.

    python pipelines/diagnostics/backfill_shadow_sizing_2026_12.py --live-ohlcv C:/ns-techm/data/ohlcv.pkl

Writes ONLY the shadow_* keys into the committed record; every other field is asserted byte-identical before the
file is written. The report has the per-call live vs shadow size, the rupee-risk dispersion, which cap binds how
often and the gap stress. Only derived figures are committed, never raw prices.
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-ohlcv", required=True)
    a = ap.parse_args()
    raw_text = REC.read_text(encoding="utf-8")
    rec = json.loads(raw_text)
    before = copy.deepcopy(rec["rows"])
    ohlcv = pd.read_pickle(a.live_ohlcv)
    rep = SS.apply_shadow_sizing(rec["rows"], ohlcv)
    for x, y in zip(before, rec["rows"]):                      # every live field byte-identical
        assert {k: v for k, v in y.items() if k not in SS.SHADOW_FIELDS} == x, x["id"]
    # the committed record is indent-2, non-ASCII kept; refuse to rewrite a file that does not round-trip
    assert json.dumps(json.loads(raw_text), indent=2, ensure_ascii=False) + "\n" == raw_text.replace("\r\n", "\n")
    REC.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    filled = [r for r in rec["rows"] if r.get("state") in ("FILLED", "EXITED")]
    per = pd.DataFrame([{"id": r["id"], "state": r["state"], "live_size_inr": r.get("size_inr"),
                         "live_risk_inr": r.get("risk0_inr"), "shadow_size_inr": r["shadow_size_inr"],
                         "shadow_risk_inr": r["shadow_risk_inr"], "shadow_binding_cap": r["shadow_binding_cap"],
                         "shadow_gap3x_loss_x_budget": r["shadow_gap3x_loss_x_budget"]} for r in rec["rows"]])
    OUT.mkdir(parents=True, exist_ok=True)
    per.to_csv(OUT / "per_call.csv", index=False)
    worst = [x["worst_loss_x_budget"] for x in rep["rows"] if x["worst_loss_x_budget"] == x["worst_loss_x_budget"]]
    res = {"as_of": rec["as_of"], "n_calls": len(rec["rows"]), "n_filled": len(filled),
           "binding_cap_all": dict(Counter(r["shadow_binding_cap"] for r in rec["rows"])),
           "binding_cap_filled": dict(Counter(r["shadow_binding_cap"] for r in filled)),
           "n_zero_size": sum(1 for r in rec["rows"] if r["shadow_size_shares"] == 0),
           "risk_dispersion_live_filled": dispersion([r.get("risk0_inr") for r in filled]),
           "risk_dispersion_shadow_filled": dispersion([r["shadow_risk_inr"] for r in filled]),
           "risk_dispersion_shadow_all": dispersion([r["shadow_risk_inr"] for r in rec["rows"]]),
           # the heat cap's residual headroom gives tiny sizes; the per-call rule itself is read where heat does not bind
           "risk_dispersion_shadow_not_heat_bound": dispersion([r["shadow_risk_inr"] for r in rec["rows"]
                                                                 if r["shadow_binding_cap"] != "heat"]),
           "risk_dispersion_live_all_cards": dispersion([r.get("risk0_inr") for r in rec["rows"]]),
           # live rupee risk in hybrid units: live shares x max(stop distance, 1 weekly ATR13)
           "risk_dispersion_live_hybrid_filled": dispersion([
               float(r["sh0"]) * max(float(r["risk0_inr"]) / float(r["sh0"]),
                                     SS.atr13(ohlcv.get(r["ticker"]), SS.call_date(r)) or 0.0)
               for r in filled if r.get("sh0") and r.get("risk0_inr")]),
           "size_live_filled_median_inr": float(np.median([r["size_inr"] for r in filled if r.get("size_inr")])),
           "size_shadow_filled_median_inr": float(np.median([r["shadow_size_inr"] for r in filled])),
           "gap3x_x_budget_max": max(r["shadow_gap3x_loss_x_budget"] or 0 for r in rec["rows"]),
           "worst_loss_x_budget_max": max(worst) if worst else None,
           "worst_loss_x_budget_median": float(np.median(worst)) if worst else None,
           "notes": dict(Counter(n for x in rep["rows"] for n in x["notes"])),
           "live_ohlcv_sha256": hashlib.sha256(Path(a.live_ohlcv).read_bytes()).hexdigest()}
    (OUT / "report.json").write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
