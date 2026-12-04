"""Two-source corporate-action hold release (nq/data/ca_release.py, owner item F). Research/shadow only."""
import pandas as pd

from nq.data import ca_release as R

CAL = pd.bdate_range("2024-01-01", "2024-03-29")
DAY = CAL[30]
FILES = set(CAL)


def _bc(rows):
    raw = pd.DataFrame(rows, columns=["SYMBOL", "EX_DT", "RECORD_DT", "PURPOSE", "file_date"])
    return R.prepare_bc(raw)


EMPTY = _bc([])


def _one(bc=EMPTY, ratio=0.80, files=FILES, sym="ABC", opens=None):
    return R.two_source_release([(sym, DAY, 100 * ratio, 100.0)], bc, files, {sym: CAL}, None, opens)[0]


def test_genuine_drop_released():
    r = _one()
    assert r["released"] and r["bc_clear"] and r["ca_shaped"] is None


def test_bonus_shaped_gap_held_even_with_clean_bc():
    r = _one(ratio=0.5 * 1.01)                       # 1:1 bonus within 2%
    assert not r["released"] and r["ca_shaped"].startswith(("BONUS", "SPLIT"))


def test_open_ratio_alone_can_make_it_ca_shaped():
    r = _one(ratio=0.80, opens={("ABC", DAY): 50.0})
    assert not r["released"]


def test_bc_exdate_inside_window_holds_any_purpose():
    d = CAL[33].strftime("%d-%b-%Y")
    r = _one(bc=_bc([["ABC", d, None, "INTERIM DIVIDEND RS 5", str(CAL[20].date())]]))
    assert not r["released"] and "within" in r["reason"]


def test_bc_record_date_inside_window_holds():
    r = _one(bc=_bc([["ABC", None, CAL[27].strftime("%d/%m/%Y"), "BONUS 1:1", str(CAL[20].date())]]))
    assert not r["released"]


def test_bc_entry_outside_window_releases():
    r = _one(bc=_bc([["ABC", CAL[40].strftime("%d-%b-%Y"), None, "INTERIM DIVIDEND", str(CAL[20].date())]]))
    assert r["released"]


def test_pending_share_count_entry_holds():
    r = _one(bc=_bc([["ABC", CAL[50].strftime("%d-%b-%Y"), None, "DEMERGER", str(CAL[25].date())]]))
    assert not r["released"] and "pending" in r["reason"]


def test_missing_bc_file_in_window_holds():
    r = _one(files=FILES - {CAL[32]})
    assert not r["released"] and "missing" in r["reason"]


def test_no_bc_table_holds():
    assert not R.two_source_release([("ABC", DAY, 80.0, 100.0)], None, None, {"ABC": CAL})[0]["released"]


def test_missing_prev_close_holds():
    assert not R.two_source_release([("ABC", DAY, 80.0, None)], EMPTY, FILES, {"ABC": CAL})[0]["released"]


def test_renamed_ticker_entry_holds():
    ch = pd.DataFrame({"old": ["ABC"], "new": ["ABCNEW"], "effective": ["01-Jan-2025"]})
    bc = _bc([["ABCNEW", CAL[31].strftime("%d-%b-%Y"), None, "DEMERGER", str(CAL[20].date())]])
    r = R.two_source_release([("ABC", DAY, 80.0, 100.0)], bc, FILES, {"ABC": CAL}, ch)[0]
    assert not r["released"]


def test_bc_parser_keeps_comma_in_purpose():
    import importlib.util
    from pathlib import Path
    p = Path(__file__).resolve().parents[1] / "pipelines" / "diagnostics" / "bc_file_cache_2026_12.py"
    spec = importlib.util.spec_from_file_location("bcc", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    raw = (b"SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
           b"BE,TCS,TATA CONSULTANCY SERV LTD,18/10/2019, , ,17/10/2019, , ,INT DIV-RS 5, SPL DIV-RS 40\n")
    df = m.parse_bc(raw)
    assert df.loc[0, "PURPOSE"] == "INT DIV-RS 5, SPL DIV-RS 40" and df.loc[0, "SYMBOL"] == "TCS"


# ---- revised rule (lead quant 2026-12-04) and the library parser (fault register row 30)

def _rev(bc=EMPTY, ratio=0.80, files=FILES):
    return R.revised_release([("ABC", DAY, 100 * ratio, 100.0)], bc, files, {"ABC": CAL})[0]


def test_revised_releases_ratio_shaped_gap_with_red():
    r = _rev(ratio=0.5)
    assert r["released"] and r["red"] and r["hold_sessions"] == 2


def test_revised_plain_drop_released_without_red():
    r = _rev()
    assert r["released"] and not r["red"]


def test_revised_bc_entry_holds_and_routes_to_ca_engine():
    r = _rev(ratio=0.5, bc=_bc([["ABC", CAL[30].strftime("%d-%b-%Y"), None, "BONUS 1:1", str(CAL[22].date())]]))
    assert not r["released"] and r["route"] == "ca_engine_restate" and r["weekly_cap_red"]


def test_revised_is_point_in_time_a_file_after_gap_plus_2_is_not_seen():
    # an entry first published on gap+3 cannot be known at the gap+2 decision
    late = _bc([["ABC", CAL[31].strftime("%d-%b-%Y"), None, "BONUS 1:1", str(CAL[33].date())]])
    assert _rev(bc=late)["released"]
    assert not _one(bc=late)["released"]          # the original rule decides at gap+5 and sees it


def test_revised_needs_the_two_confirming_files():
    assert not _rev(files=FILES - {CAL[32]})["released"]
    assert _rev(files=FILES - {CAL[34]})["released"]   # gap+4 is not needed at the gap+2 decision


def test_library_parser_keeps_comma_in_purpose():
    raw = (b"SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE\n"
           b"BE,TCS,TATA CONSULTANCY SERV LTD,18/10/2019, , ,17/10/2019, , ,INT DIV-RS 5, SPL DIV-RS 40\n"
           b"EQ,ABC,ABC LTD,,,,20/10/2019,,,BONUS 1:1\n")
    df = R.parse_bc(raw)
    assert list(df.PURPOSE) == ["INT DIV-RS 5, SPL DIV-RS 40", "BONUS 1:1"] and list(df.SYMBOL) == ["TCS", "ABC"]


def test_library_parser_empty_file():
    assert R.parse_bc(b"").empty


def test_bc_dates_iso_and_dayfirst_both_parse_correctly():
    # the exchange switched the bc file to ISO dates in late 2025; day-first parsing of ISO swaps month and day
    assert R._date("2025-12-05") == pd.Timestamp("2025-12-05")
    assert R._date("05/12/2025") == pd.Timestamp("2025-12-05")
    assert R._date("17-Oct-2019") == pd.Timestamp("2019-10-17")
    assert pd.isna(R._date(" ")) and pd.isna(R._date(None))
