"""Confirm-or-exit corporate-action rule (nq/data/ca_confirm.py, owner 2026-12-04). Shadow only."""
import pandas as pd

from nq.data import ca_confirm as C
from nq.data import ca_release as R

CAL = pd.bdate_range("2024-01-01", "2024-03-29")
GAP = pd.Timestamp("2024-02-13")                    # a Tuesday: the weekly close is Friday 2024-02-16
FRI = pd.Timestamp("2024-02-16")


def _ev(ratio, sources=(), vol=None, open_ratio=None):
    o = None if open_ratio is None else 100 * open_ratio
    return C.evaluate("ABC", GAP, 100.0, 100 * ratio, o, CAL, list(sources), vol)


def _src(source, ca_date, published, detail="BONUS 1:1"):
    return {"source": source, "symbol": "ABC", "ca_date": None if ca_date is None else pd.Timestamp(ca_date),
            "published": pd.Timestamp(published), "detail": detail}


def test_decision_session_is_the_next_weekly_close():
    assert C.decision_session(GAP, CAL) == FRI
    assert C.decision_session(FRI, CAL) == pd.Timestamp("2024-02-23")   # a Friday gap waits for the next Friday


def test_one_for_one_bonus_with_bc_entry_is_restated_and_kept():
    r = _ev(0.5, [_src("bc", GAP, "2024-02-05")])
    assert r["action"] == "restate" and r["confirmed_by"] and not r["red"] and r["exit_session"] is None


def test_k5_change_with_no_source_and_volume_x5_exits_red_then_is_restated_later():
    # a 1-for-5 share-count change (gap ratio 0.2, k = 5), no source by the weekly close, volume x5;
    # the bc file lists it only on the following Monday
    late = _src("bc", GAP, "2024-02-19", "SPLIT FV 10 TO 2")
    r = _ev(0.2, [late], vol=5.0)
    assert r["action"] == "exit_pending_ca" and r["red"] and r["label"] == C.PENDING_LABEL
    assert r["exit_session"] == str(FRI.date()) and r["volume_consistent"] and r["k"] == 5.0
    assert r["later_confirmed_by"] and not r["confirmed_by"] and "restate" in r["reason"]


def test_minus_17_pct_crash_exits_at_the_weekly_close():
    r = _ev(0.83)                                    # within 2% of the 1:5 bonus factor 0.833: ratio-shaped
    assert r["action"] == "exit_pending_ca" and r["exit_session"] == str(FRI.date()) and r["red"]


def test_crash_not_ratio_shaped_and_volume_off_band_gets_normal_stops():
    r = _ev(0.70, vol=4.0)                           # k = 1/0.70 = 1.43, band 0.86..2.29: x4 is outside
    assert r["action"] == "normal" and not r["red"]


def test_volume_consistent_alone_triggers_the_exit():
    r = _ev(0.70, vol=1.5)
    assert r["action"] == "exit_pending_ca" and r["ratio_shape"] is None and r["volume_consistent"]


def test_minus_8_pct_ordinary_gap_takes_normal_stop_rules():
    r = _ev(0.92)                                    # 0.92 is within 2% of the 1:10 bonus factor, but no hold trigger
    assert r["action"] == "normal" and not r["triggered"]


def test_source_published_after_the_weekly_close_does_not_confirm():
    r = _ev(0.5, [_src("vendor", GAP, "2024-02-20")])
    assert r["action"] == "exit_pending_ca" and r["later_confirmed_by"]


def test_dated_source_outside_five_sessions_does_not_confirm():
    r = _ev(0.5, [_src("register", "2024-01-25", "2024-01-25")])
    assert r["action"] == "exit_pending_ca" and not r["confirmed_by"] and not r["later_confirmed_by"]


def test_announcement_confirms_inside_its_reach_only():
    assert _ev(0.5, [_src("an", None, "2024-01-10", "Board approves bonus")])["action"] == "restate"
    early = _src("an", None, CAL[0] - pd.Timedelta(days=200), "Board approves bonus")
    assert _ev(0.5, [early])["action"] == "exit_pending_ca"


def test_no_hold_survives_past_the_weekly_close():
    for ratio, vol in [(0.5, None), (0.83, None), (0.70, 1.5), (0.2, 5.0)]:
        r = _ev(ratio, vol=vol)
        assert r["action"] != "restate" and (r["exit_session"] is None or r["exit_session"] <= str(FRI.date()))


def test_bc_parser_keeps_comma_in_purpose():
    raw = (b"SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
           b"EQ,ABC,ABC LTD,20/10/2019, , ,19/10/2019, , ,BONUS 1:1, INT DIV-RS 2\n")
    df = R.parse_bc(raw)
    assert df.loc[0, "PURPOSE"] == "BONUS 1:1, INT DIV-RS 2" and R.SHARE.search(df.loc[0, "PURPOSE"])


def test_bc_dates_iso_and_dayfirst():
    assert R._date("2025-12-05") == pd.Timestamp("2025-12-05")
    assert R._date("05/12/2025") == pd.Timestamp("2025-12-05")


def test_announcement_parser_keeps_ca_lines_only():
    raw = (b"COMPANY NAME    SYMBOL    : ANNOUNCEMENTS\n"
           b"Abc Limited ABC : Bonus issue ABC : Abc Limited has informed the Exchange that the Board approved a bonus 1:1\n"
           b"Xyz Limited XYZ : Appointment XYZ : Xyz Limited appointed a CFO\n")
    df = C.parse_an(raw)
    assert list(df.symbol) == ["ABC"] and "bonus" in df.text[0].lower()


def test_volume_ratio_needs_enough_sessions():
    q = pd.Series(100.0, index=CAL)
    q[q.index >= GAP] = 500.0
    assert C.volume_ratio(q, GAP) == 5.0
    assert C.volume_ratio(q[q.index < GAP + pd.Timedelta(days=1)], GAP) is None


def test_shadow_reports_each_held_gap_and_quiet_names():
    idx = pd.bdate_range("2024-01-01", "2024-02-16")
    px = pd.DataFrame({"Open": 100.0, "Close": 100.0, "Volume": 1000.0}, index=idx)
    px.loc["2024-02-13":, ["Open", "Close"]] = 50.0             # a 1:1-shaped gap on Tuesday
    quiet = pd.DataFrame({"Open": 100.0, "Close": 100.0, "Volume": 1000.0}, index=idx)
    pos = {"ABC": {"entry_date": "2024-01-10"}, "XYZ": {"entry_date": "2024-01-10"}}
    rows = C.shadow_positions({"ABC": px, "XYZ": quiet}, pos, {}, "2024-02-16")
    by = {r["symbol"]: r for r in rows}
    assert by["ABC"]["action"] == "exit_pending_ca" and by["ABC"]["exit_session"] == "2024-02-16"
    assert by["XYZ"]["action"] == "no_gap"


def test_shadow_friday_gap_decides_at_the_next_weekly_close():
    idx = pd.bdate_range("2024-01-01", "2024-02-16")
    px = pd.DataFrame({"Open": 100.0, "Close": 100.0, "Volume": 1000.0}, index=idx)
    px.loc["2024-02-16", ["Open", "Close"]] = 50.0
    src = {"ABC": [{"source": "bc", "ca_date": pd.Timestamp("2024-02-16"), "published": pd.Timestamp("2024-02-09"),
                    "detail": "BONUS 1:1"}]}
    r = C.shadow_positions({"ABC": px}, {"ABC": {"entry_date": "2024-01-10"}}, src, "2024-02-16")[0]
    assert r["decision_session"] == "2024-02-23" and r["action"] == "restate"


def test_register_sources_skip_non_ca_corrections(tmp_path):
    (tmp_path / "corporate_actions_factor_corrections.csv").write_text(
        "symbol,ex_date,true_kind\nAAA,2020-03-06,DEMERGER\nBBB,2020-03-23,NONE\n", encoding="utf-8")
    out = C.register_sources(tmp_path)
    assert set(out) == {"AAA"} and out["AAA"][0]["source"] == "register"


def test_scan_health_line_is_amber_and_never_red(tmp_path):
    import json
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import scan_health as SH
    p = tmp_path / "ca_confirm_shadow.json"
    p.write_text(json.dumps({"held": 2, "gaps": 1, "decisions": [
        {"symbol": "ABC", "date": "2024-02-13", "triggered": True, "action": "exit_pending_ca", "reason": "x"},
        {"symbol": "XYZ", "action": "no_gap"}]}), encoding="utf-8")
    r = SH.check_ca_confirm_shadow(p)
    assert r.status == SH.AMBER and len(r.findings) == 1 and "1 gap" in r.note
    assert SH.check_ca_confirm_shadow(tmp_path / "none.json").status == SH.AMBER


# ---- v2 (owner 2026-12-06): ex-date within 1 session AND ratio match; An never confirms
def _v2(ratio, sources=(), vol=None, atr=None):
    return C.evaluate_v2("ABC", GAP, 100.0, 100 * ratio, None, CAL, list(sources), vol, atr)


def test_v2_bonus_with_matching_bc_ex_date_is_restated():
    assert _v2(0.5, [_src("bc", GAP, "2024-02-05", "BONUS 1:1")])["action"] == "restate"


def test_v2_announcement_never_confirms_but_raises_amber():
    r = _v2(0.5, [_src("an", None, "2024-01-10", "Board approves bonus 1:1")])
    assert r["action"] == "exit_pending_ca" and r["amber_ca_expected"] and not r["confirmed_by"]


def test_v2_ex_date_two_sessions_away_does_not_confirm():
    r = _v2(0.5, [_src("bc", "2024-02-15", "2024-02-05", "BONUS 1:1")])
    assert r["action"] == "exit_pending_ca"


def test_v2_ratio_must_match_the_gap():
    r = _v2(0.80, [_src("bc", GAP, "2024-02-05", "BONUS 1:1")])      # bonus 1:1 = 0.5, a 20% gap is not it
    assert r["action"] != "restate" and r["dated_no_match"]


def test_v2_atr_widens_the_tolerance():
    src = [_src("bc", GAP, "2024-02-05", "BONUS 1:1")]
    assert _v2(0.53, src)["action"] != "restate"                    # 6% off with the 2% floor
    assert _v2(0.53, src, atr=0.07)["action"] == "restate"          # inside 1 x ATR20 = 7%


def test_v2_vendor_multiplier_is_inverted():
    s = {"source": "vendor", "symbol": "ABC", "ca_date": GAP, "published": GAP, "detail": "split", "factor": 0.2}
    assert _v2(0.2, [s])["action"] == "restate"


def test_v2_demerger_without_ratio_cannot_confirm():
    r = _v2(0.70, [_src("bc", GAP, "2024-02-05", "DEMERGER")], vol=4.0)
    assert r["action"] == "normal" and "no ratio" in r["dated_no_match"][0]


def test_v2_minus_17_crash_exits_and_8_pct_gap_is_normal():
    assert _v2(0.83)["action"] == "exit_pending_ca"
    assert _v2(0.92)["action"] == "normal"


def test_atr_pct():
    px = pd.DataFrame({"high": 102.0, "low": 98.0, "close": 100.0}, index=CAL)
    assert abs(C.atr_pct(px, GAP) - 0.04) < 1e-9
    assert C.atr_pct(px.head(5), GAP) is None


# ---- v2-final (owner 2026-12-06, decision 4; METHOD_v2final.md): fixed 2% tolerance, dated mismatch -> exit RED
def _vf(ratio, sources=(), vol=None, open_ratio=None):
    o = None if open_ratio is None else 100 * open_ratio
    return C.evaluate_v2_final("ABC", GAP, 100.0, 100 * ratio, o, CAL, list(sources), vol)


def test_v2final_bonus_with_matching_bc_ex_date_is_restated_and_kept():
    r = _vf(0.5, [_src("bc", GAP, "2024-02-05", "BONUS 1:1")])
    assert r["action"] == "restate" and not r["red"] and r["exit_session"] is None and r["rule"] == "v2-final"


def test_v2final_tolerance_is_fixed_at_two_percent_with_no_atr():
    src = [_src("bc", GAP, "2024-02-05", "BONUS 1:1")]
    assert _vf(0.509, src)["action"] == "restate"                  # 1.8% off: inside 2%
    r = _vf(0.53, src)                                              # 6% off: v2 with ATR 7% would have restated
    assert r["action"] == "exit_pending_ca" and r["red"] and r["tolerance"] == 0.02 and r["atr_pct"] is None
    assert C.evaluate_v2("ABC", GAP, 100.0, 53.0, None, CAL, src, None, 0.07)["action"] == "restate"


def test_v2final_dated_source_whose_ratio_does_not_match_exits_red():
    r = _vf(0.80, [_src("bc", GAP, "2024-02-05", "BONUS 1:1")])     # 1:1 bonus = 0.5, the gap is 0.80
    assert r["action"] == "exit_pending_ca" and r["red"] and r["dated_mismatch_exit"]
    assert r["exit_session"] == str(FRI.date()) and r["label"] == C.PENDING_LABEL


def test_v2final_dated_source_with_no_ratio_exits_red_where_v2_kept_normal_stops():
    src = [_src("bc", GAP, "2024-02-05", "DEMERGER")]
    assert C.evaluate_v2("ABC", GAP, 100.0, 70.0, None, CAL, src, 4.0, None)["action"] == "normal"
    r = _vf(0.70, src, vol=4.0)
    assert r["action"] == "exit_pending_ca" and r["red"] and "no ratio" in r["dated_no_match"][0]
    assert "restate if later confirmed" in r["reason"]


def test_v2final_dated_source_two_sessions_away_is_not_dated():
    r = _vf(0.70, [_src("bc", "2024-02-15", "2024-02-05", "DEMERGER")])
    assert r["action"] == "normal" and not r["dated_no_match"]


def test_v2final_mismatch_published_after_the_weekly_close_does_not_decide():
    r = _vf(0.70, [_src("bc", GAP, "2024-02-20", "DEMERGER")])     # published after D: not known at D
    assert r["action"] == "normal" and not r["dated_no_match"]


def test_v2final_later_matching_source_is_a_restatement_not_a_hold():
    r = _vf(0.5, [_src("bc", GAP, "2024-02-20", "BONUS 1:1")])
    assert r["action"] == "exit_pending_ca" and r["red"] and r["later_confirmed_by"] and "restate" in r["reason"]


def test_v2final_unconfirmed_ratio_shaped_or_volume_consistent_exits_red():
    assert _vf(0.5)["action"] == "exit_pending_ca"                  # ratio-shaped, no source
    r = _vf(0.70, vol=1.4)                                          # k = 1/0.7 = 1.43, volume x1.4 in band
    assert r["action"] == "exit_pending_ca" and r["red"] and r["volume_consistent"]


def test_v2final_other_gaps_get_normal_stops_and_small_gaps_never_trigger():
    assert _vf(0.70, vol=4.0)["action"] == "normal"                 # crash, not shaped, volume off band
    assert _vf(0.92)["action"] == "normal" and not _vf(0.92)["triggered"]


def test_v2final_announcement_never_confirms_but_raises_amber():
    r = _vf(0.5, [_src("an", None, "2024-01-10", "Board approves bonus 1:1")])
    assert r["action"] == "exit_pending_ca" and r["amber_ca_expected"] and not r["confirmed_by"]


def test_v2final_no_hold_survives_past_the_weekly_close():
    srcs = [[], [_src("bc", GAP, "2024-02-05", "DEMERGER")], [_src("bc", GAP, "2024-02-05", "BONUS 1:1")],
            [_src("an", None, "2024-02-05", "bonus")], [_src("bc", GAP, "2024-02-20", "BONUS 1:1")]]
    for ratio in (0.5, 0.6, 0.7, 0.8, 0.83, 0.84):
        for s in srcs:
            for vol in (None, 1.0, 1.5, 2.0, 5.0):
                r = _vf(ratio, s, vol=vol)
                # only a confirmed restatement keeps the position; every exit is at the weekly close and RED
                assert r["action"] in ("restate", "exit_pending_ca", "normal")
                if r["action"] == "exit_pending_ca":
                    assert r["red"] and r["exit_session"] == str(FRI.date())
                if r["action"] == "restate":
                    assert r["confirmed_by"]


def test_v2final_calendar_end_is_a_fail_safe_exit():
    r = C.evaluate_v2_final("ABC", CAL[-1], 100.0, 50.0, None, CAL, [], None)
    assert r["action"] == "exit_pending_ca" and r["red"]


def test_shadow_carries_v2final_beside_v2():
    idx = pd.bdate_range("2024-01-01", periods=40)
    close = pd.Series(100.0, index=idx)
    close.iloc[30:] = 70.0
    vol = pd.Series(1000.0, index=idx)
    vol.iloc[30:] = 10000.0                                         # x10: off the 0.6k..1.6k band for k = 1.43
    df = pd.DataFrame({"Open": close, "High": close, "Low": close, "Close": close, "Volume": vol})
    src = {"ABC": [_src("bc", idx[30], idx[25], "DEMERGER")]}
    rows = C.shadow_positions({"ABC": df}, {"ABC": {"entry_date": str(idx[5].date())}}, src, idx[-1], lookback=15)
    g = [r for r in rows if r.get("triggered")]
    assert len(g) == 1 and g[0]["action"] == "normal" and g[0]["v2final_action"] == "exit_pending_ca"
    assert g[0]["v2final_red"] is True
