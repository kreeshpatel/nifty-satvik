"""0153 L1 harness: lock, point-in-time, holdout guard, MASE known answer, synthetic signal/null."""
from __future__ import annotations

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


def _signed(tmp_path, text=PREREG_TEXT):
    p = tmp_path / "0153.md"
    p.write_text(text + h.signature_line(text) + "\n", encoding="utf-8")
    return p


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


def test_signed_temp_prereg_allows_real_panel(tmp_path, signal_panel, origins):
    p = _signed(tmp_path)
    assert h.signature_status(p) == "signed"
    res = h.run_l1(_real_like(signal_panel), h.synthetic_spec(origins[-4:]), membership=None, prereg_path=p)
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
    spec = h.L1Spec(target="x", horizon=1, candidate="foster_sar1", drift="expanding_mean",
                    mase_scale="insample_snaive_m4", aggregation="pooled_mean", improvement_kind="relative",
                    origins=(pd.Timestamp("2021-06-01"), pd.Timestamp("2022-06-01")), actual_version="first",
                    min_pairs=1, window_on="origin", universe="all_filers", basis="primary_only")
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
