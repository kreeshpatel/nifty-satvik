"""Live pre-trade refusals (owner-approved live change 2026-12-02; nq/data/surveillance.py).

One test per refusal (GSM, long-term ASM stage >= II, trade-to-trade, upper-limit lock), the fail-open path, the
effective date, the engine hook (refused names vanish from the uncapped ledger and nothing else moves; None is
inert), the card reason in the issued-calls record and the scan-health line.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from nq.data import surveillance as SV  # noqa: E402

EFF = "2026-12-07"
REC = {
    "lists": {"2026-12-04": {"gsm": {"GSMCO": "GSM - I (1)"}, "asm_lt": {"ASM1": 1, "ASM2": 2, "ASM4": 4}}},
    "bands": {"2026-12-07": {"b": {"LOCKCO": 20.0, "FREECO": 20.0}, "s": {"BECO": "BE", "BZCO": "BZ", "SMCO": "SM"}}},
}


def _bar(o, h, prev_close):
    return {"o": np.array([prev_close, o]), "h": np.array([prev_close, h]), "c": np.array([prev_close, o])}


def test_gsm_any_stage_is_refused():
    r = SV.PretradeRefusal(REC, EFF)
    assert r.reason("GSMCO", "2026-12-07").startswith("surveillance: GSM")


def test_long_term_asm_stage_two_and_above_only():
    r = SV.PretradeRefusal(REC, EFF)
    assert r.reason("ASM1", "2026-12-07") is None
    assert "stage 2" in r.reason("ASM2", "2026-12-07")
    assert "stage 4" in r.reason("ASM4", "2026-12-07")


def test_trade_to_trade_series_is_refused_and_other_series_are_not():
    r = SV.PretradeRefusal(REC, EFF)
    assert r.reason("BECO", "2026-12-07") == "trade-to-trade: series BE"
    assert r.reason("BZCO", "2026-12-07") == "trade-to-trade: series BZ"
    assert r.reason("SMCO", "2026-12-07") is None


def test_upper_limit_lock_on_the_entry_session():
    r = SV.PretradeRefusal(REC, EFF)
    assert "upper-limit lock" in r.reason("LOCKCO", "2026-12-07", _bar(120.0, 120.0, 100.0), 1)
    assert r.reason("FREECO", "2026-12-07", _bar(110.0, 110.0, 100.0), 1) is None     # open == high, below the band
    assert r.reason("FREECO", "2026-12-07", _bar(120.0, 121.0, 100.0), 1) is None     # at the band but traded above
    assert r.reason("NOBAND", "2026-12-07", _bar(120.0, 120.0, 100.0), 1) is None     # F&O: no band, cannot lock


def test_sessions_before_the_effective_date_are_never_refused():
    r = SV.PretradeRefusal(REC, EFF)
    assert r.reason("GSMCO", "2026-12-04") is None
    assert r.log == []


def test_fail_open_when_data_is_missing():
    r = SV.PretradeRefusal({"lists": {}, "bands": {}}, EFF)
    assert r.reason("GSMCO", "2026-12-08") is None
    assert {m["check"] for m in r.summary()["missing"]} == {"surveillance_lists", "band_list"}
    stale = {"lists": {"2026-11-20": REC["lists"]["2026-12-04"]}, "bands": {}}
    r2 = SV.PretradeRefusal(stale, EFF)
    assert r2.reason("GSMCO", "2026-12-08") is None                                     # lists 18 days old
    assert ("surveillance_lists", "2026-12-08") in r2.missing


def test_lists_fetched_on_the_entry_day_are_not_used_for_it():
    rec = {"lists": {"2026-12-07": REC["lists"]["2026-12-04"]}, "bands": {}}
    assert SV.PretradeRefusal(rec, EFF).reason("GSMCO", "2026-12-07") is None             # point in time


def test_refusals_are_logged_once_per_name_and_session():
    r = SV.PretradeRefusal(REC, EFF)
    r.reason("GSMCO", "2026-12-07"); r.reason("GSMCO", "2026-12-07")
    assert r.summary()["refused"] == [{"ticker": "GSMCO", "date": "2026-12-07", "reason": "surveillance: GSM (GSM - I (1))"}]


def test_parsers():
    assert SV.asm_stage("LTASM - III (15)") == 3 and SV.asm_stage("STASM - I (11)") == 1 and SV.asm_stage("x") == 0
    txt = "Symbol,Series,Security Name,Band,Remarks\nAAA,EQ,A,20,-\nBBB,BE,B,5,-\nCCC,EQ,C,No Band,-\nDDD,SM,D,5,-\n"
    out = SV.parse_sec_list(txt, universe={"AAA", "BBB", "CCC"})
    assert out == {"b": {"AAA": 20.0, "BBB": 5.0}, "s": {"BBB": "BE"}}
    assert SV.parse_asm_lt({"longterm": {"data": [{"symbol": "X", "survCode": "LTASM - II (14)"}]}}) == {"X": 2}


def test_record_round_trip(tmp_path):
    p = tmp_path / "rec.json"
    SV.save_record(json.loads(json.dumps(REC)), p, today="2026-12-07")
    back = SV.load_record(p)
    assert back["lists"] == REC["lists"] and back["bands"] == REC["bands"]


def test_card_flag():
    assert SV.card_flag(REC, "GSMCO", "2026-12-07").startswith("Not filled: surveillance (GSM")
    assert SV.card_flag(REC, "BECO", "2026-12-07") == "Not filled: trade-to-trade (series BE)"
    assert SV.card_flag(REC, "FREECO", "2026-12-07") is None


class _RefuseOne:
    def __init__(self, t):
        self.t = t

    def reason(self, t, d, s=None, i=None):
        return "test" if t == self.t else None


def test_engine_hook_removes_only_the_refused_name():
    import run_bhanushali_weekly_rank as R94
    from build_r94_golden_fixture import START_FIX, synth_universe
    from run_bhanushali_cron import LIVE_DISCIPLINE, LIVE_EXIT
    ohlcv, index = synth_universe()
    P = R94.prep_weekly_rank(ohlcv, index_provider=lambda _t: index)
    kw = dict(start=START_FIX, return_state=True, uncapped=True, **LIVE_DISCIPLINE, **LIVE_EXIT)
    base, none, cut = [], [], []
    R94.backtest(P, None, ledger=base, **kw)
    R94.backtest(P, None, ledger=none, pretrade_refusal=None, **kw)
    assert json.dumps(base, default=str, sort_keys=True) == json.dumps(none, default=str, sort_keys=True)
    victim = base[0]["tkr"]
    R94.backtest(P, None, ledger=cut, pretrade_refusal=_RefuseOne(victim), **kw)
    keep = [r for r in base if r["tkr"] != victim]
    assert not any(r["tkr"] == victim for r in cut)
    assert json.dumps(keep, default=str, sort_keys=True) == json.dumps(cut, default=str, sort_keys=True)


def test_issued_calls_names_the_refusal():
    import test_issued_calls as T
    rows = T._rows(refusals=[{"ticker": "B", "date": "2026-11-17", "reason": "surveillance: GSM (GSM - 0 (99))"}])
    assert rows["B"]["state"] == "NOT_FILLED"
    assert rows["B"]["not_filled_reason"] == "pretrade_refused"
    assert rows["B"]["not_filled_detail"] == "Not filled: surveillance: GSM (GSM - 0 (99))"
    assert T._rows()["B"]["not_filled_reason"] == "outside_band"


def test_scan_health_surveillance_line(tmp_path):
    import scan_health as SH
    p, q = tmp_path / "rec.json", tmp_path / "ref.json"
    SV.save_record(json.loads(json.dumps(REC)), p, today="2026-12-07")
    q.write_text(json.dumps({"refused": [], "missing": []}), encoding="utf-8")
    assert SH.check_surveillance(p, q, today="2026-12-08").status == SH.GREEN
    assert SH.check_surveillance(p, q, today="2026-12-14").status == SH.AMBER            # stale lists and bands
    q.write_text(json.dumps({"refused": [], "missing": [{"check": "band_list", "date": "2026-12-08"}]}), encoding="utf-8")
    assert SH.check_surveillance(p, q, today="2026-12-08").status == SH.AMBER            # failed open
    assert SH.check_surveillance(tmp_path / "none.json", q, today="2026-12-08").status == SH.AMBER
