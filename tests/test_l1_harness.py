"""0153 L1 harness: lock, point-in-time, holdout guard, MASE known answer, synthetic signal/null."""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

from nq.research import l1_harness as h
from nq.research.holdout import HoldoutViolation

PREREG_TEXT = "# 0153 test copy\n\nL1 must beat the seasonal random walk by 5% MASE.\n"


# ------------------------------------------------------------------------------------------------ fixtures
@pytest.fixture(scope="module")
def origins():
    return h.synthetic_origins()


@pytest.fixture(scope="module")
def signal_panel():
    return h.make_synthetic_panel(phi=0.6, seed=1, n_companies=120)


@pytest.fixture(scope="module")
def null_panel():
    return h.make_synthetic_panel(phi=0.0, seed=1, n_companies=120)


def _real_like(panel: pd.DataFrame) -> pd.DataFrame:
    """Same rows, without the synthetic token: the harness must treat it as real data."""
    df = pd.DataFrame(panel.to_dict("list"))
    assert not h.is_synthetic(df)
    return df


def _signed(tmp_path, text=PREREG_TEXT, name="0153.md"):
    p = tmp_path / name
    p.write_text(text + h.signature_line(text) + "\n", encoding="utf-8")
    return p


def _signed_a1(tmp_path):
    return _signed(tmp_path, "# 0153-A1 test copy\n\nBoth baselines.\n", name="0153-A1.md")


def _all_members(panel):
    return pd.DataFrame({"ticker": sorted(panel["symbol"].unique()), "from_date": pd.Timestamp("2000-01-01"),
                         "to_date": pd.Timestamp("2030-12-31")})


A1_SIGNAL = (0.0, 0.10, 0.02, 0.7)    # partly persistent company drift: damping it is right
A1_NULL = (0.0, 0.0, 0.08)            # growth is pure noise: the no-drift walk is optimal


@pytest.fixture(scope="module")
def a1_signal_panel():
    return h.synthetic_a1_panel(phi=0, seed=3, n_companies=120, growth=A1_SIGNAL)


@pytest.fixture(scope="module")
def a1_null_panel():
    return h.synthetic_a1_panel(phi=0, seed=3, n_companies=120, growth=A1_NULL)


def _syn_a1(tg, hz):
    return h.synthetic_a1_spec(tg, hz, n_boot=1000)


# --------------------------------------------------------------------------------------------------- lock
def test_live_prereg_is_unsigned_and_locks():
    assert h.signature_status(h.PREREG_0153) == "unsigned"
    with pytest.raises(h.L1Locked):
        h.require_signed(h.PREREG_0153)


def test_unsigned_prereg_refuses_real_panel(tmp_path, signal_panel, origins):
    p = tmp_path / "0153.md"
    p.write_text(PREREG_TEXT, encoding="utf-8")
    with pytest.raises(h.L1Locked, match="unsigned"):
        h.run_l1(_real_like(signal_panel), h.synthetic_spec(origins[:2]), membership=None, prereg_path=p)


def test_default_prereg_refuses_real_panel(signal_panel, origins):
    with pytest.raises(h.L1Locked):
        h.run_l1(_real_like(signal_panel), h.synthetic_spec(origins[:2]), membership=None)


def test_signed_temp_prereg_allows_real_panel(tmp_path, a1_signal_panel):
    p, a1 = _signed(tmp_path), _signed_a1(tmp_path)
    assert h.signature_status(p) == "signed" and h.signature_status(a1) == "signed"
    panel = _real_like(a1_signal_panel)
    res = h.run_l1(panel, h.a1_spec(), membership=_all_members(panel), prereg_path=p, a1_path=a1)
    assert res["primary_from_2018"]["n_points"] > 0


def test_signed_with_crlf_line_endings(tmp_path):
    p = tmp_path / "0153.md"
    text = PREREG_TEXT + h.signature_line(PREREG_TEXT) + "\n"
    p.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert h.signature_status(p) == "signed"


def test_tampered_body_refuses(tmp_path, signal_panel, origins):
    p = _signed(tmp_path)
    p.write_text(p.read_text(encoding="utf-8").replace("5% MASE", "2% MASE"), encoding="utf-8")
    assert h.signature_status(p) == "tampered"
    with pytest.raises(h.L1Locked, match="tampered"):
        h.run_l1(_real_like(signal_panel), h.synthetic_spec(origins[:2]), membership=None, prereg_path=p)


def test_text_after_signature_unsigns(tmp_path):
    p = _signed(tmp_path)
    p.write_text(p.read_text(encoding="utf-8") + "\n## Amendment after signing\n", encoding="utf-8")
    assert h.signature_status(p) == "unsigned"


def test_wrong_hash_format_is_unsigned(tmp_path):
    p = tmp_path / "0153.md"
    p.write_text(PREREG_TEXT + "Owner signature: sha256=abc\n", encoding="utf-8")
    assert h.signature_status(p) == "unsigned"


def test_synthetic_token_cannot_be_serialised(signal_panel):
    import pickle
    with pytest.raises(TypeError):
        pickle.dumps(h._SYNTHETIC)
    assert h.is_synthetic(signal_panel) and not h.is_synthetic(_real_like(signal_panel))


# ---------------------------------------------------------------------------------------------- no peek
def test_no_peek_future_filings_change_nothing(signal_panel, origins):
    spec = h.synthetic_spec(origins)
    t = origins[len(origins) // 2]
    base = h._forecast_points(signal_panel, spec, None)
    future = signal_panel[signal_panel["broadcast_ts"] > t].copy()
    # (a) revisions of every quarter already filed, broadcast after t, with absurd values
    rev = signal_panel[signal_panel["broadcast_ts"] <= t].copy()
    rev["broadcast_ts"] = t + pd.Timedelta(days=1)
    rev["version"] = 1
    rev["synthetic_earnings"] = 1e9
    # (b) brand-new quarters beyond the panel, also after t
    new = future.copy()
    new["qn"] = new["qn"] + 100
    new["synthetic_earnings"] = -1e9
    grown = pd.concat([signal_panel, rev, new], ignore_index=True)
    after = h._forecast_points(grown, spec, None)
    cols = ["company", "origin", "last_qn", "target_qn", "f_base", "f_cand", "scale", "lost"]
    b = base[base["origin"] <= t][cols].reset_index(drop=True)
    a = after[after["origin"] <= t][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, b)


def test_forecast_uses_latest_version_known_at_origin():
    rows = []
    for q in range(8):
        rows.append({"company": "A", "symbol": "A", "qn": 8000 + q, "version": 0, "is_primary": True,
                     "is_financial": False, "x": float(10 + q),
                     "broadcast_ts": pd.Timestamp("2020-01-01") + pd.Timedelta(days=30 * q)})
    df = pd.DataFrame(rows)
    rev = df.iloc[[4]].copy()
    rev["version"], rev["x"], rev["broadcast_ts"] = 1, 100.0, pd.Timestamp("2022-01-01")
    df = pd.concat([df, rev], ignore_index=True)
    spec = dataclasses.replace(h.synthetic_spec([pd.Timestamp("2021-06-01"), pd.Timestamp("2022-06-01")]),
                               target="x", min_pairs=1)
    pts = h._forecast_points(df, spec, None).set_index("origin")
    # target qn 8008 -> base quarter 8004: 14 before the revision is known, 100 after; drift moves with it
    assert pts.loc[pd.Timestamp("2021-06-01"), "f_base"] == pytest.approx(14 + 4.0)
    assert pts.loc[pd.Timestamp("2022-06-01"), "f_base"] == pytest.approx(100 + (90 + 4 + 4 + 4) / 4)


# ------------------------------------------------------------------------------------------------ holdout
def _pts(dates_ok=True):
    d = pd.Timestamp("2024-03-31") if dates_ok else pd.Timestamp("2024-09-30")
    return pd.DataFrame({"company": ["A", "B"], "origin": [pd.Timestamp("2023-12-01")] * 2,
                         "target_quarter_end": [pd.Timestamp("2023-12-31"), d], "target_qn": [8095, 8096],
                         "actual_known_at": [pd.Timestamp("2024-02-10"), pd.Timestamp("2024-05-10")],
                         "actual": [10.0, 12.0], "f_base": [9.0, 11.0], "f_cand": [9.5, 11.5], "scale": [1.0, 1.0]})


@pytest.mark.parametrize("col,val", [("target_quarter_end", "2024-09-30"), ("actual_known_at", "2024-07-01"),
                                     ("origin", "2024-07-15")])
def test_holdout_row_reaching_statistic_raises(col, val):
    spec = h.synthetic_spec([pd.Timestamp("2023-12-01")])
    pts = _pts()
    pts.loc[1, col] = pd.Timestamp(val)
    with pytest.raises(HoldoutViolation):
        h._mase_stats(pts, spec)


def test_pre_holdout_rows_pass_statistic():
    spec = h.synthetic_spec([pd.Timestamp("2023-12-01")])
    r = h._mase_stats(_pts(), spec)
    assert r["n_points"] == 2


def test_pipeline_censors_actuals_known_after_cutoff():
    panel = h.make_synthetic_panel(phi=0.6, seed=2, n_companies=30, end_qn=2024 * 4 + 1)   # through 2024Q2
    spec = h.synthetic_spec([pd.Timestamp("2024-06-20")])   # targets 2024Q2, filed after 2024-06-30
    res = h.run_l1(panel, spec, membership=None)
    assert res["point_accounting"].get("censored_at_cutoff", 0) > 0
    assert res["point_accounting"].get("evaluated", 0) == 0
    assert res["primary_from_2018"]["n_points"] == 0


# --------------------------------------------------------------------------------------- MASE known answer
def test_mase_known_answer_hand_computed():
    y = np.array([10, 12, 14, 16, 11, 13, 15, 17], dtype=float)
    # seasonal pairs: 11-10, 13-12, 15-14, 17-16 -> |d| = 1 each -> scale 1; drift 1
    assert h.insample_scale(y) == pytest.approx(1.0)
    assert h.drift_of(y, "expanding_mean") == pytest.approx(1.0)
    # h=1: y(9) = y(5) + 1 = 12 ; h=5: y(13) = y(5) + 2*1 = 13
    assert h.srw_drift_forecast(y, 1, 1.0) == pytest.approx(12.0)
    assert h.srw_drift_forecast(y, 5, 1.0) == pytest.approx(13.0)
    # actuals 13 and 14.5; baseline forecasts 12 and 13.5 -> errors 1, 1; candidate 12.5 and 14 -> 0.5, 0.5
    assert h.mase([13, 14.5], [12, 13.5], [1, 1]) == pytest.approx(1.0)
    assert h.mase([13, 14.5], [12.5, 14], [1, 1]) == pytest.approx(0.5)
    # scale 2: |13-12|/2 = 0.5, |14.5-12|/2 = 1.25 -> mean 0.875
    assert h.mase([13, 14.5], [12, 12], [2, 2]) == pytest.approx(0.875)


def test_mase_stats_aggregation_and_improvement():
    spec = h.synthetic_spec([pd.Timestamp("2023-12-01")])
    pts = _pts()   # base errors 1, 1 ; cand 0.5, 0.5 -> relative improvement 50%
    r = h._mase_stats(pts, spec)
    assert r["mase_base"] == pytest.approx(1.0) and r["mase_cand"] == pytest.approx(0.5)
    assert r["improvement"] == pytest.approx(0.5) and r["passes"]


def test_gap_in_base_quarter_is_lost_not_filled():
    # h=1 forecasts index 8 from index 4, which is a gap: the point is lost, never interpolated
    assert np.isnan(h.srw_drift_forecast(np.array([1, 2, 3, 4, np.nan, 6, 7, 8.0]), 1, 0.0))


# ----------------------------------------------------------------------------------- synthetic signal/null
def test_synthetic_signal_found(signal_panel, origins):
    r = h.run_l1(signal_panel, h.synthetic_spec(origins), membership=None)
    assert r["primary_from_2018"]["improvement"] >= h.KILL_IMPROVEMENT
    assert r["verdict"] == "PASS"


def test_synthetic_null_rejected(null_panel, origins):
    r = h.run_l1(null_panel, h.synthetic_spec(origins), membership=None)
    assert r["primary_from_2018"]["improvement"] < h.KILL_IMPROVEMENT
    assert r["verdict"] == "FAIL"


def test_financials_excluded(signal_panel, origins):
    pts = h._forecast_points(signal_panel, h.synthetic_spec(origins[:1]), None)
    fin = set(signal_panel.loc[signal_panel["is_financial"], "company"])
    assert fin and not (set(pts["company"]) & fin)


def test_spec_has_no_defaults():
    with pytest.raises(TypeError):
        h.L1Spec(target="pat")   # type: ignore[call-arg]


# ------------------------------------------------------------------------------------------------ readiness
def test_readiness_reads_no_values(signal_panel):
    panel = _real_like(signal_panel).rename(columns={"synthetic_earnings": "pat"})
    panel["fiscal_quarter_end"] = pd.to_datetime(panel["fiscal_quarter_end"])
    a = h.readiness_counts(panel, None)
    shuffled = panel.copy()
    vals = shuffled["pat"].to_numpy().copy()
    fin = np.isfinite(vals)
    vals[fin] = np.random.default_rng(0).normal(size=fin.sum()) * 1e6    # change every value, keep presence
    shuffled["pat"] = vals
    assert h.readiness_counts(shuffled, None) == a
    assert max(a["by_year"]) <= 2024


# ======================================================================== 0153-A1 harness changes (C1-C11)
# ------------------------------------------------------------------------------------------------ C8 lock
def test_live_a1_is_unsigned_and_locks():
    assert h.PREREG_A1.exists()
    assert h.signature_status(h.PREREG_A1) == "unsigned"


def test_real_panel_needs_a1_signed_too(tmp_path, a1_signal_panel):
    p = _signed(tmp_path)                                    # 0153 signed, A1 not
    a1 = tmp_path / "0153-A1.md"
    a1.write_text("# A1 unsigned\n", encoding="utf-8")
    panel = _real_like(a1_signal_panel)
    with pytest.raises(h.L1Locked, match="0153-A1.md is unsigned"):
        h.run_l1(panel, h.a1_spec(), membership=_all_members(panel), prereg_path=p, a1_path=a1)
    with pytest.raises(h.L1Locked):
        h.run_a1(panel, membership=_all_members(panel), prereg_path=p, a1_path=a1)


def test_real_panel_refuses_a_spec_that_is_not_a1(tmp_path, a1_signal_panel):
    p, a1 = _signed(tmp_path), _signed_a1(tmp_path)
    panel = _real_like(a1_signal_panel)
    loose = dataclasses.replace(h.a1_spec(), n_boot=500)
    for spec in (h.synthetic_spec(h.synthetic_origins()), loose, dataclasses.replace(h.a1_spec(), min_quarters=8),
                 dataclasses.replace(h.a1_spec(), baselines=("srw_nodrift",))):
        with pytest.raises(h.L1Locked, match="frozen"):
            h.run_l1(panel, spec, membership=_all_members(panel), prereg_path=p, a1_path=a1)
    with pytest.raises(h.L1Locked):
        h.run_a1(panel, membership=None, prereg_path=p, a1_path=a1, _spec_fn=_syn_a1)


def test_a1_spec_frozen_values():
    s = h.a1_spec()
    assert (s.target, s.horizon, s.candidate, s.drift) == ("revenue_ops", 1, "srw_damped_growth", h.GROWTH_DRIFT)
    assert s.baselines == ("srw_nodrift", "srw_drift_growth")          # both must be beaten (owner 2026-12-08)
    assert (s.aggregation, s.min_points_per_company, s.min_quarters) == ("median_of_company_mase", 4, 12)
    assert (s.inference, s.n_boot, s.boot_seed) == ("company_block_bootstrap", 10_000, 20261207)
    assert (s.actual_version, s.window_on, s.universe, s.basis) == ("first", "origin", "pit_nifty500",
                                                                    "fixed_first_filing")   # row 14, owner 12-08
    assert h.KILL_IMPROVEMENT == 0.05
    with pytest.raises(ValueError):
        h.a1_spec("pat", 1)
    with pytest.raises(ValueError):
        h.a1_spec("revenue_ops", 2)


# ------------------------------------------------------------------------------------- C2/C3 known answers
def test_growth_rates_and_damped_candidate_known_answer():
    # quarters 0..7; YoY rates for t=4..7: 11/10, 12/10, 9/10, 15/10 -> +0.1, +0.2, -0.1, +0.5 ; median = 0.15
    y = np.array([10, 10, 10, 10, 11, 12, 9, 15], dtype=float)
    assert h.growth_rates(y) == pytest.approx([0.1, 0.2, -0.1, 0.5])
    assert h.median_growth(y) == pytest.approx(0.15)
    # h=1: base y(4) = 11 ; candidate 11 * (1 + 0.075) ; B1 11 * 1.15 ; B0 11
    spec = h.a1_spec()
    assert h.srw_damped_growth(y, 1, spec) == pytest.approx(11 * 1.075)
    assert h.baseline_forecast("srw_drift_growth", y, 1, spec) == pytest.approx(11 * 1.15)
    assert h.baseline_forecast("srw_nodrift", y, 1, spec) == pytest.approx(11.0)
    # h=4: base y(7) = 15, k = 1 ; h=5: base y(4) = 11, k = 2
    assert h.srw_damped_growth(y, 4, spec) == pytest.approx(15 * 1.075)
    assert h.srw_damped_growth(y, 5, spec) == pytest.approx(11 * 1.075 ** 2)


def test_growth_base_nonpositive_sets_the_drift_to_zero_and_short_history_is_lost():
    """Owner 2026-12-08 (B3): if any of the last 4 same-quarter bases is <= 0, drift = 0 (the seasonal random walk),
    flagged for counting; fewer than 4 known pairs among the last 8 quarters -> lost_drift_history."""
    y = np.array([10, -5, 0, 10, 11, 12, 9, 15], dtype=float)       # 4 pairs; bases y(1) = -5, y(2) = 0
    assert h.growth_rates(y) == pytest.approx([0.1, 0.5])            # reporting: positive-base rates only
    assert h.growth_drift(y) == (0.0, True)
    assert h.median_growth(y) == 0.0
    spec = h.a1_spec()
    assert h.srw_damped_growth(y, 1, spec) == pytest.approx(11.0)    # y(T+1-4) = y(4) = 11, no drift
    assert h.baseline_forecast("srw_drift_growth", y, 1, spec) == pytest.approx(11.0)
    pos = np.array([10, 10, 10, 10, 11, 12, 13, 15], dtype=float)
    g, flag = h.growth_drift(pos)
    assert not flag and g == pytest.approx(np.median([0.1, 0.2, 0.3, 0.5]))
    short = np.array([np.nan] * 5 + [10, 11, 12], dtype=float)
    assert np.isnan(h.growth_drift(short)[0]) and np.isnan(h.srw_damped_growth(short, 1, spec))
    # only the last 8 quarters count: 16 quarters, rates exist only at t = 4..7 -> none among t = 8..15
    y2 = np.array([10, 10, 10, 10, 11, 11, 11, 11] + [np.nan] * 8, dtype=float)
    assert len(h.growth_rates(y2)) == 0


def test_lost_drift_history_counted_for_both_models():
    rows = []
    for q in range(16):
        val = 10.0 + q if q < 8 else np.nan                        # last 8 quarters unknown -> no rate among them
        rows.append({"company": "A", "symbol": "A", "qn": 8000 + q, "version": 0, "is_primary": True,
                     "is_financial": False, "revenue_ops": val,
                     "broadcast_ts": pd.Timestamp("2000-01-01") + pd.Timedelta(days=91 * q)})
    df = pd.DataFrame(rows)
    spec = dataclasses.replace(h.synthetic_a1_spec(origins=[pd.Timestamp("2004-06-01")]), min_quarters=0)
    pts = h._forecast_points(df, spec, None)
    assert pts["lost"].tolist() == ["lost_drift_history"]
    assert np.isnan(pts["f_cand"]).all() and np.isnan(pts["f_srw_nodrift"]).all()


# ---------------------------------------------------------------------------------------------- C6 history
def test_min_quarters_twelve():
    def panel(nq):
        return pd.DataFrame([{"company": "A", "symbol": "A", "qn": 8000 + q, "version": 0, "is_primary": True,
                              "is_financial": False, "revenue_ops": 100.0 + q,
                              "broadcast_ts": pd.Timestamp("2000-01-01") + pd.Timedelta(days=91 * q)}
                             for q in range(nq)])
    spec = h.synthetic_a1_spec(origins=[pd.Timestamp("2010-01-01")])
    assert h._forecast_points(panel(11), spec, None)["lost"].tolist() == ["insufficient_history"]
    assert h._forecast_points(panel(12), spec, None)["lost"].isna().all()


# ------------------------------------------------------------------------------------------------- C7 target
def test_op_profit_is_pbeit_plus_finance_costs_nan_if_either():
    df = pd.DataFrame({"company": ["A"] * 3, "pbeit": [10.0, np.nan, 5.0], "finance_costs": [2.0, 1.0, np.nan],
                       "is_primary": True, "is_financial": False})
    out = h._prepare(df, h.a1_spec(h.OP_PROFIT, 1))
    assert out[h.OP_PROFIT].iloc[0] == 12.0 and out[h.OP_PROFIT].iloc[1:].isna().all()


def test_run_a1_runs_both_targets_and_horizons_verdict_from_revenue_h1(a1_signal_panel):
    panel = a1_signal_panel.copy()
    panel["pbeit"] = panel["revenue_ops"] * 0.2
    panel["finance_costs"] = 1.0
    panel.attrs["nq_l1_synthetic"] = a1_signal_panel.attrs["nq_l1_synthetic"]
    r = h.run_a1(panel, membership=None, _spec_fn=_syn_a1)
    assert set(r["runs"]) == {"revenue_ops|h1", "revenue_ops|h4", f"{h.OP_PROFIT}|h1", f"{h.OP_PROFIT}|h4"}
    assert r["verdict"] == r["runs"]["revenue_ops|h1"]["verdict"]


# ------------------------------------------------------------------------------- C1/C4/C5 statistics, verdict
def _pts_multi(n_comp=6, n_per=5, cand=0.5, b0=1.0, b1=1.0):
    rows = []
    for c in range(n_comp):
        for k in range(n_per):
            rows.append({"company": f"C{c}", "origin": pd.Timestamp("2020-03-16") + pd.Timedelta(days=91 * k),
                         "target_quarter_end": pd.Timestamp("2020-06-30"), "target_qn": 8081 + k,
                         "actual_known_at": pd.Timestamp("2020-08-10"), "actual": 10.0, "scale": 1.0,
                         "f_cand": 10.0 + cand, "f_srw_nodrift": 10.0 + b0, "f_srw_drift_growth": 10.0 + b1,
                         "f_base": 10.0 + b0})
    return pd.DataFrame(rows)


def test_verdict_needs_every_baseline_beaten():
    spec = h.synthetic_a1_spec(origins=[pd.Timestamp("2020-03-16")], n_boot=200)
    both = h._mase_stats(_pts_multi(cand=0.5, b0=1.0, b1=1.0), spec)
    assert both["passes"] and all(r["passes"] for r in both["by_baseline"].values())
    one = h._mase_stats(_pts_multi(cand=0.5, b0=1.0, b1=0.51), spec)     # beats B0 by 50%, B1 by only 2%
    assert one["by_baseline"]["srw_nodrift"]["passes"]
    assert not one["by_baseline"]["srw_drift_growth"]["passes"] and not one["passes"]


def test_median_of_company_mase_and_company_minimum():
    spec = h.synthetic_a1_spec(origins=[pd.Timestamp("2020-03-16")], n_boot=200)
    pts = _pts_multi(n_comp=5, n_per=4)
    # one extra company with 3 points and a huge candidate error: below the 4-point minimum, dropped and counted
    extra = _pts_multi(n_comp=1, n_per=3, cand=50.0).assign(company="SHORT")
    r = h._mase_stats(pd.concat([pts, extra], ignore_index=True), spec)
    assert r["companies_under_min_points"] == 1 and r["n_companies"] == 5
    assert r["mase_cand"] == pytest.approx(0.5) and r["mase_base"] == pytest.approx(1.0)
    # median, not mean: one company far worse does not move the median of 5
    bad = _pts_multi(n_comp=1, n_per=4, cand=40.0).assign(company="BAD")
    r2 = h._mase_stats(pd.concat([pts, bad], ignore_index=True), spec)
    assert r2["mase_cand"] == pytest.approx(0.5)


def test_bootstrap_interval_must_lie_below_one():
    spec = h.synthetic_a1_spec(origins=[pd.Timestamp("2020-03-16")], n_boot=2000)
    # half the companies: candidate far better; half: candidate worse. Point R <= 0.95 can hold with a wide interval.
    good = _pts_multi(n_comp=3, n_per=4, cand=0.1, b0=1.0, b1=1.0)
    bad = _pts_multi(n_comp=2, n_per=4, cand=1.5, b0=1.0, b1=1.0).assign(company=lambda d: "W" + d["company"])
    r = h._mase_stats(pd.concat([good, bad], ignore_index=True), spec)
    b = r["by_baseline"]["srw_nodrift"]
    assert b["point_bar"] and b["ratio_ci95"][1] >= 1.0 and not b["passes"] and not r["passes"]


def test_bootstrap_is_seeded_and_deterministic():
    spec = h.synthetic_a1_spec(origins=[pd.Timestamp("2020-03-16")], n_boot=500)
    pts = _pts_multi(n_comp=8, n_per=4)
    pts["f_cand"] = pts["f_cand"] + np.random.default_rng(0).normal(0, 0.3, len(pts))
    a, b = h._mase_stats(pts, spec), h._mase_stats(pts, spec)
    assert a["by_baseline"]["srw_nodrift"]["ratio_ci95"] == b["by_baseline"]["srw_nodrift"]["ratio_ci95"]
    c = h._mase_stats(pts, dataclasses.replace(spec, boot_seed=1))
    assert c["by_baseline"]["srw_nodrift"]["ratio_ci95"] != a["by_baseline"]["srw_nodrift"]["ratio_ci95"]


def test_spec_validation_of_new_fields():
    base = h.a1_spec()
    for bad in (dict(baselines=()), dict(baselines=("srw_nodrift", "srw_nodrift")), dict(baselines=("x",)),
                dict(baselines=("srw_drift",)), dict(drift="expanding_mean"), dict(n_boot=0),
                dict(inference="point_only"), dict(min_points_per_company=0), dict(min_quarters=-1),
                dict(improvement_kind="absolute")):
        with pytest.raises(ValueError):
            dataclasses.replace(base, **bad).validate()


# ------------------------------------------------------------------------------------------------ C10 origins
def test_quarter_origins_end_plus_75():
    o = h.quarter_origins("2018-01-01", "2018-12-31")
    assert [d.strftime("%Y-%m-%d") for d in o] == ["2018-03-16", "2018-06-14", "2018-09-13", "2018-12-14"]
    assert h.quarter_origins(*h.A1_HOLDOUT_ORIGINS)[0] == pd.Timestamp("2024-09-13")
    assert max(h.quarter_origins(*h.A1_DEV_ORIGINS)) <= h.CUTOFF


# ------------------------------------------------------------------------------------------------- C11 counts
def test_counts_report_lost_reasons_models_and_nonpositive(a1_signal_panel):
    r = h.run_a1(a1_signal_panel, membership=None, _spec_fn=_syn_a1)["runs"]["revenue_ops|h1"]
    c = r["counts"]
    assert c["points_total"] == sum(c["points_lost_by_reason"].values())
    for k in ("points_candidate_could_forecast", "points_srw_nodrift_could_forecast",
              "points_srw_drift_growth_could_forecast", "companies_with_nonpositive_target"):
        assert k in c
    assert "companies_under_min_points" in r["primary_from_2018"]
    assert r["primary_from_2018"]["per_year_ratio"]                    # reported, no pass role


# ---------------------------------------------------------------------------------------- synthetic A1 check
def test_a1_synthetic_signal_passes_both_baselines(a1_signal_panel):
    r = h.run_a1(a1_signal_panel, membership=None, _spec_fn=_syn_a1)
    v = r["runs"]["revenue_ops|h1"]["primary_from_2018"]
    assert r["verdict"] == "PASS"
    for b in ("srw_nodrift", "srw_drift_growth"):
        assert v["by_baseline"][b]["ratio"] <= 0.95 and v["by_baseline"][b]["ratio_ci95"][1] < 1.0


def test_a1_synthetic_null_is_killed(a1_null_panel):
    r = h.run_a1(a1_null_panel, membership=None, _spec_fn=_syn_a1)
    assert r["verdict"] == "FAIL"
    assert not r["runs"]["revenue_ops|h1"]["primary_from_2018"]["by_baseline"]["srw_nodrift"]["passes"]


# ----------------------------------------------------------------------------------------- C9 holdout read
def _holdout_panel():
    return h.synthetic_a1_panel(phi=0, seed=4, n_companies=60, growth=A1_SIGNAL, end_qn=2026 * 4 + 1)


def _holdout_spec():
    return h.synthetic_a1_spec(*h.A1_VERDICT, origins=h.quarter_origins(*h.A1_HOLDOUT_ORIGINS), n_boot=500)


def test_holdout_read_refusals(tmp_path):
    panel = _holdout_panel()
    seal, dev = tmp_path / "seal.json", tmp_path / "dev.json"
    kw = dict(membership=None, dev_record=dev, seal_path=seal, _spec=_holdout_spec())
    with pytest.raises(h.L1Locked, match="token"):
        h.holdout_read_a1(panel, token="AMD-2026-12-0153-A1", **kw)
    with pytest.raises(h.L1Locked, match="no recorded development verdict"):
        h.holdout_read_a1(panel, token="0153-A1", **kw)
    dev.write_text(json.dumps({"id": "0153-A1", "verdict": "FAIL", "synthetic": True}), encoding="utf-8")
    with pytest.raises(h.L1Locked, match="KILL is final"):
        h.holdout_read_a1(panel, token="0153-A1", **kw)
    assert not seal.exists()


def test_holdout_read_once_then_refused(tmp_path):
    panel = _holdout_panel()
    seal, dev = tmp_path / "seal.json", tmp_path / "dev.json"
    dev.write_text(json.dumps({"id": "0153-A1", "verdict": "PASS", "synthetic": True}), encoding="utf-8")
    kw = dict(membership=None, dev_record=dev, seal_path=seal, _spec=_holdout_spec())
    res = h.holdout_read_a1(panel, token="0153-A1", **kw)
    assert seal.exists() and res["holdout"]["n_points"] > 0
    assert res["point_accounting"].get("censored_at_cutoff", 0) >= 0
    with pytest.raises(h.L1Locked, match="already read"):
        h.holdout_read_a1(panel, token="0153-A1", **kw)


def test_holdout_dates_still_refused_without_the_read():
    """The development path never reads a post-2024-06-30 row, even with holdout origins in the spec."""
    panel = _holdout_panel()
    spec = _holdout_spec()
    with pytest.raises(HoldoutViolation):
        h._evaluate(panel, spec, None, cutoff=h.A1_HOLDOUT_CUTOFF, windows={"holdout": pd.Timestamp("2024-07-01")})


def test_run_a1_writes_development_record(tmp_path, a1_null_panel):
    rec = tmp_path / "dev.json"
    r = h.run_a1(a1_null_panel, membership=None, _spec_fn=_syn_a1, record_path=rec)
    d = json.loads(rec.read_text(encoding="utf-8"))
    assert d == {"id": "0153-A1", "verdict": r["verdict"], "synthetic": True}


def test_fixed_basis_is_set_at_the_first_in_sample_filing_and_changes_are_reported():
    """Row 14 (owner 2026-12-08, B3): consolidated where the company files consolidated results, else standalone,
    fixed at its first in-sample filing; a later basis change is counted and the company stays on the fixed basis."""
    ts = lambda q: pd.Timestamp(year=2018 + q // 4, month=(q % 4) * 3 + 3, day=1) + pd.offsets.MonthEnd(0)         + pd.Timedelta(days=40)
    rows = []
    for q in range(8):
        rows.append({"company": "S2C", "qn": q, "basis": "standalone", "broadcast_ts": ts(q)})   # standalone first
        if q >= 4:
            rows.append({"company": "S2C", "qn": q, "basis": "consolidated", "broadcast_ts": ts(q)})
        rows.append({"company": "CON", "qn": q, "basis": "consolidated", "broadcast_ts": ts(q)})
        rows.append({"company": "CON", "qn": q, "basis": "standalone", "broadcast_ts": ts(q)})
        rows.append({"company": "STA", "qn": q, "basis": "standalone", "broadcast_ts": ts(q)})
    p = pd.DataFrame(rows)
    fb, rep = h.fixed_basis(p)
    assert fb.to_dict() == {"CON": "consolidated", "S2C": "standalone", "STA": "standalone"}
    assert rep["basis_changed"] == 1 and rep["basis_changed_companies"] == ["S2C"]
    assert rep["fixed_consolidated"] == 1 and rep["fixed_standalone"] == 2
