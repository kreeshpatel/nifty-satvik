"""Hybrid R as the primary measure (owner 2026-12-03; IDEA-26 / #244 definition). Display/reporting only.

hybrid R = net R x (entry - stop0) / max(entry - stop0, 1.0 x weekly ATR13 at the signal week).
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import call_metrics as CM  # noqa: E402

FILLED = ("FILLED", "EXITED")


def _committed_rows():
    d = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))
    return d["rows"]


def test_vmart_sliver_stop_gets_a_finite_hybrid_r_and_its_designed_r_is_flagged():
    # VMART 2019-05-06: entry 676.74, stop 676.69 (Rs 0.05 basis), designed R -389.751 on a -Rs 8,041 loss
    sh = 8041.0 / (389.751 * 0.05)
    row = dict(id="VMART:2019-05-03", state="EXITED", fill_price=676.74, sh0=sh, risk0_inr=0.05 * sh,
               r_net=-389.751, bench_return_pct=0.0)
    CM.apply_hybrid([row], {"VMART:2019-05-03": 30.0})        # an ordinary weekly ATR for a ~Rs 680 stock
    assert math.isfinite(row["r_hybrid"]) and abs(row["r_hybrid"]) < 1.0
    assert row["r_hybrid"] == round(-389.751 * 0.05 / 30.0, 3)
    assert row["designed_r_flag"] == "stop distance < 1 ATR"
    assert row["r_net"] == -389.751                            # designed R stays available, unchanged


def test_every_live_call_hybrid_magnitude_is_at_most_designed():
    rows = copy.deepcopy(_committed_rows())
    rng = np.random.default_rng(0)
    for scale in (0.0, 0.5, 1.0, 3.0):                         # ATR below, at and above each call's stop distance
        atr = {}
        for r in rows:
            if r["state"] in FILLED and r.get("risk0_inr") and r.get("sh0"):
                rps = float(r["risk0_inr"]) / float(r["sh0"])
                atr[r["id"]] = None if scale == 0.0 else rps * scale * float(rng.uniform(0.8, 1.2))
        CM.apply_hybrid(rows, atr)
        filled = [r for r in rows if r["state"] in FILLED and r.get("r_net") is not None]
        assert len(filled) >= 39
        for r in filled:
            assert r["r_hybrid"] is not None
            assert abs(r["r_hybrid"]) <= abs(float(r["r_net"])) + 1e-3, r["id"]
            if scale == 0.0:
                assert r["designed_r_flag"] == "ATR unavailable: hybrid = designed"


def test_apply_hybrid_changes_only_the_new_fields():
    before = _committed_rows()
    after = copy.deepcopy(before)
    CM.apply_hybrid(after, {r["id"]: 10.0 for r in after})
    for a, b in zip(before, after):
        assert {k: v for k, v in b.items() if k not in CM.HYBRID_FIELDS} == \
               {k: v for k, v in a.items() if k not in CM.HYBRID_FIELDS}, a["id"]
        for k in ("fill_price", "stop", "stop0", "sh0", "size_inr", "risk0_inr"):
            assert b.get(k) == a.get(k)


def test_unfilled_rows_carry_no_hybrid_r():
    rows = copy.deepcopy(_committed_rows())
    CM.apply_hybrid(rows, {})
    for r in rows:
        if r["state"] not in FILLED:
            assert r["r_hybrid"] is None and r["r_unit_hybrid"] is None


def test_weekly_atr13_uses_only_weeks_before_the_entry_week():
    import pandas as pd
    d = pd.bdate_range("2026-01-05", "2026-06-26")
    h = np.full(len(d), 110.0); lo = np.full(len(d), 100.0); c = np.full(len(d), 105.0)
    base = CM.weekly_atr13_at(d, h, lo, c, "2026-06-22")
    assert base == 10.0
    h2 = h.copy(); h2[d >= "2026-06-22"] = 200.0                # a huge range in the entry week itself
    assert CM.weekly_atr13_at(d, h2, lo, c, "2026-06-22") == 10.0
    assert CM.weekly_atr13_at(d[:20], h[:20], lo[:20], c[:20], "2026-02-02") is None   # < 13 weeks: no ATR


def test_summary_headline_is_hybrid_with_designed_and_excess_beside_it():
    rows = copy.deepcopy(_committed_rows())
    CM.apply_hybrid(rows, {r["id"]: 1e9 for r in rows})        # a huge ATR: every hybrid R ~ 0
    s = CM.accounting_summary(rows)
    assert "hybrid R" in s["headline_r"]
    for blk in (s["closed"], s["all"]):
        assert abs(blk["expectancy_r_hybrid"]) < 0.01
        assert "expectancy_r_net" in blk and "expectancy_r_excess_hybrid" in blk
    curve = CM.r_curve(rows, "2026-11-27")
    assert curve["unit"] == "hybrid R" and abs(curve["final_r"]) < 0.5


def test_reconciliation_table_is_absent_for_a_pre_hybrid_record_and_consistent_when_present():
    rows = copy.deepcopy(_committed_rows())
    assert CM.hybrid_reconciliation(rows) is None if not CM.has_hybrid(rows) else True
    CM.apply_hybrid(rows, {r["id"]: 1e-9 for r in rows})       # ATR ~0: hybrid == designed on every call
    t = CM.hybrid_reconciliation(rows)
    for g in ("closed", "open", "all", "headline_population"):
        assert t[g]["hybrid_net"]["mean"] == pytest.approx(t[g]["designed_net"]["mean"], abs=2e-3)
        assert t[g]["hybrid_gross"]["mean"] == pytest.approx(t[g]["designed_gross"]["mean"], abs=2e-3)
    assert t["closed"]["designed_net"]["n"] + t["open"]["designed_net"]["n"] == t["all"]["designed_net"]["n"]
    assert "RP-06" in t["note"]
