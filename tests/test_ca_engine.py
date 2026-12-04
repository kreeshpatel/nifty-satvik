"""Corporate-action engine (nq/data/ca_engine.py): classification, resolution, applying, audit. Shadow by default."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from nq.data import ca_engine as E
from nq.data import data_quarantine as Q


def _bhav(sym, closes, prev_closes=None, start="2026-11-16"):
    d = pd.bdate_range(start, periods=len(closes))
    pc = prev_closes or [np.nan] + list(closes[:-1])
    return pd.DataFrame({"date": d, "symbol": sym, "series": "EQ", "prev_close": pc, "open": closes, "high": closes,
                         "low": closes, "close": closes, "volume": 1e5})


def _ann(sym, ex, subject):
    return E.announcements_frame([{"symbol": sym, "exDate": pd.Timestamp(ex).strftime("%d-%b-%Y"), "subject": subject}])


def test_parse_exchange_bc_file_purposes():
    assert E.parse_announcement("BONUS 1:1")["factor"] == 0.5
    assert E.parse_announcement("FVSPLT FRM RS 10 TO RS 2")["factor"] == pytest.approx(0.2)
    assert E.parse_announcement("FV SPLT FRM RS 5 TO RS 2")["factor"] == pytest.approx(0.4)


def test_parse_announcements():
    assert E.parse_announcement("Bonus 1:1")["factor"] == 0.5
    assert E.parse_announcement(" Bonus 1:2")["factor"] == pytest.approx(2 / 3)
    sp = E.parse_announcement("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Re 1/- Per Share")
    assert sp["kind"] == "SPLIT" and sp["factor"] == pytest.approx(0.1)
    assert E.parse_announcement("Interim Dividend - Rs  15 Per Share")["cash"] == 15.0
    assert E.parse_announcement("Demerger")["kind"] == "DEMERGER"
    assert E.parse_announcement("Rights 1:7 @ Premium Rs 95 Per Share")["kind"] == "RIGHTS"


def test_bonus_with_agreeing_announcement_is_auto_apply():
    # 1:1 bonus ex on day 3: exchange prev_close halves the previous close
    # raw exchange prices: prev_close is NOT adjusted (as on NSE's files); the open halves on the ex-date
    b = _bhav("X", [100, 102, 51, 52])
    ds = E.decide(["X"], b, _ann("X", b.date[2], "Bonus 1:1"), ann_reachable=True)
    assert [(d.classification, d.rule, round(d.factor, 4)) for d in ds] == [("BONUS", "AUTO_APPLY", 0.5)]


def test_bonus_mid_hold_keeps_R_and_pnl_and_does_not_stop():
    pos = {"shares": 100.0, "entry": 1000.0, "stop": 900.0, "target": 1200.0, "current_price": 1100.0}
    after = E.apply_split_or_bonus(pos, 0.5)
    assert after["shares"] == 200 and after["entry"] == 500 and after["stop"] == 450 and after["target"] == 600
    r_before = (pos["current_price"] - pos["entry"]) / (pos["entry"] - pos["stop"])
    r_after = (after["current_price"] - after["entry"]) / (after["entry"] - after["stop"])
    assert r_before == pytest.approx(r_after)
    assert pos["shares"] * (pos["current_price"] - pos["entry"]) == pytest.approx(after["shares"] * (after["current_price"] - after["entry"]))
    assert not E.stop_triggered(after, low_on_ex_date=540.0)      # the halved price is above the halved stop
    assert E.stop_triggered(after, low_on_ex_date=449.0)


def test_split_one_to_five():
    b = _bhav("Y", [500, 505, 101, 102], prev_closes=[np.nan, 500, 101, 101])
    ann = _ann("Y", b.date[2], "Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share")
    (d,) = E.decide(["Y"], b, ann, ann_reachable=True)
    assert d.classification == "SPLIT" and d.rule == "AUTO_APPLY" and d.factor == pytest.approx(0.2)
    lots = E.split_lots([{"units": 10, "cost_per_unit": 400.0, "acquired": "2026-01-05"}], d.factor)
    assert lots[0]["units"] == pytest.approx(50) and lots[0]["cost_per_unit"] == pytest.approx(80)
    assert lots[0]["acquired"] == "2026-01-05"
    bl = E.bonus_lots([{"units": 10, "cost_per_unit": 400.0, "acquired": "2026-01-05"}], 1, 1, "2026-11-30")
    assert bl[-1] == {"units": 10.0, "cost_per_unit": 0.0, "acquired": "2026-11-30",
                      "note": "bonus lot; allotment date assumed ex-date + 1 session - CONFIRM WITH CA"}


def test_dividend_is_credited_not_price_adjusted():
    b = _bhav("Z", [200, 201, 196, 197], prev_closes=[np.nan, 200, 196.0, 196])   # Rs 5 dividend: 201 -> 196
    (d,) = E.decide(["Z"], b, _ann("Z", b.date[2], "Dividend - Rs 5 Per Share"), ann_reachable=True)
    assert d.classification == "DIVIDEND" and d.rule == "DIVIDEND" and d.cash == 5.0
    after = E.credit_dividend({"shares": 10.0, "entry": 190.0}, d.cash)
    assert after["dividends_received"] == 50.0 and after["entry"] == 190.0


def test_vendor_error_quarantine_and_release():
    b = _bhav("T", [1750, 1723, 1746, 1777])
    vendor = pd.Series([875, 861.5, 873, 888.5], index=b.date)
    ds = E.decide(["T"], b, None, ann_reachable=True, vendor={"T": vendor})
    (d,) = ds
    assert d.rule == "VENDOR_ERROR" and len(d.sources["sessions"]) == 3
    rec = Q.vendor_exchange_record(ds)
    assert rec[0]["ticker"] == "T" and rec[0]["action"] == "priced_from_exchange_bhavcopy"
    vdf = pd.DataFrame({"Open": vendor, "High": vendor, "Low": vendor, "Close": vendor, "Volume": 1.0})
    fixed = Q.price_from_exchange(vdf, b, d.sources["sessions"])
    assert list(fixed["Close"].iloc[1:]) == [1723, 1746, 1777]
    ex = b.set_index("date")["close"]
    assert not E.vendor_release(vendor, ex, b.date[0])
    agree = pd.Series(ex.values * 1.002, index=ex.index)
    longer = pd.concat([ex, pd.Series([1780.0], index=[ex.index[-1] + pd.Timedelta(days=1)])])
    assert E.vendor_release(pd.concat([agree, pd.Series([1781.0], index=[longer.index[-1]])]), longer, b.date[0])


def test_genuine_crash_is_released_as_genuine_move_not_a_vendor_error():
    """APLAPOLLO 2026-11-23: vendor and exchange both fell 21%, no share-count event -> GENUINE_MOVE, hold released."""
    b = _bhav("A", [2147.9, 2121.6, 1670.0, 1476.0])
    vendor = b.set_index("date")["close"]
    ds = E.decide(["A"], b, None, ann_reachable=True, vendor={"A": vendor})
    assert [(d.date, d.rule) for d in ds] == [(str(b.date[2].date()), "GENUINE_MOVE")]
    assert all(d.rule != "VENDOR_ERROR" for d in ds)


def test_genuine_move_is_not_released_near_a_share_count_event():
    b = _bhav("A", [2147.9, 2121.6, 1670.0, 1476.0, 1480.0, 1490.0])
    vendor = b.set_index("date")["close"]
    ann = _ann("A", b.date[5], "Rights 1:7 @ Premium Rs 95 Per Share")      # 3 sessions after the fall
    ds = E.decide(["A"], b, ann, ann_reachable=True, vendor={"A": vendor})
    assert all(d.rule != "GENUINE_MOVE" for d in ds)
    assert any(d.rule == "HOLD" and d.classification == "RIGHTS" for d in ds)
    assert all(d.rule != "GENUINE_MOVE" for d in E.decide(["A"], b, None, ann_reachable=False, vendor={"A": vendor}))


def test_hold_filter_meetings_buybacks_and_interest_never_create_an_event():
    for subj in ("Annual General Meeting", "Extra Ordinary General Meeting", "Buy Back", "Interest Payment",
                 "Redemption Of NCD"):
        assert E.parse_announcement(subj)["kind"] == "NONE", subj
        b = _bhav("M", [100, 102, 95, 96])
        assert E.decide(["M"], b, _ann("M", b.date[2], subj), ann_reachable=True) == [], subj
    assert E.parse_announcement("Capital Reduction")["kind"] == "CAPITAL_REDUCTION"
    assert E.parse_announcement("Consolidation Of Shares")["kind"] == "CONSOLIDATION"
    assert E.parse_announcement("Annual General Meeting/Dividend - Rs 3 Per Share")["kind"] == "DIVIDEND"


def test_provisional_apply_then_revert():
    b = _bhav("P", [300, 306, 153, 154], prev_closes=[np.nan, 300, 153, 153])
    # record-date guard (2026-12-04): a bc-file entry of the same kind within 5 sessions is required. Here the bc
    # file read earlier carries the bonus one session late; no source answered today.
    ds = E.decide(["P"], b, None, ann_reachable=False, ann2=_ann("P", b.date[3], "BONUS 1:1"))
    (d,) = [x for x in ds if x.date == str(b.date[2].date())]
    assert d.rule == "PROVISIONAL" and d.classification == "BONUS" and d.ratio == "1:1"
    ev = [{"symbol": "P", "date": d.date, "rule": "PROVISIONAL", "classification": "BONUS", "factor": d.factor, "ratio": "1:1"}]
    (r,) = E.provisional_reverts(ev, _ann("P", b.date[2], "Demerger"), ann_reachable=True)
    assert r.rule == "REVERT"
    (c,) = E.provisional_reverts(ev, _ann("P", b.date[2], "Bonus 1:1"), ann_reachable=True)
    assert c.rule == "CONFIRMED"
    assert E.provisional_reverts(ev, None, ann_reachable=False) == []


def test_record_date_guard_gap_alone_creates_no_factor():
    b = _bhav("P", [300, 306, 153, 154], prev_closes=[np.nan, 300, 153, 153])
    (d,) = E.decide(["P"], b, None, ann_reachable=False, provisional=True)
    assert d.rule == "HOLD" and "record-date guard" in d.note
    # an entry of a different kind (a dividend) does not satisfy the guard
    (d2,) = E.decide(["P"], b, None, ann_reachable=False, ann2=_ann("P", b.date[2], "DIVIDEND - RS 2 PER SHARE"))
    assert d2.rule != "PROVISIONAL"


def test_crash_day_creates_no_factors():
    """2020-03-23: BRIGADE, HAL and ONGC opened ~16% down and matched a 1:5 bonus (E2 data audit). No record date."""
    frames = [_bhav(s, [c0, c0, c0 * g, c0 * g], prev_closes=[np.nan, c0, c0, c0 * g], start="2020-03-18")
              for s, c0, g in (("BRIGADE", 200.0, 0.843), ("HAL", 700.0, 0.8316), ("ONGC", 80.0, 0.8383))]
    b = pd.concat(frames, ignore_index=True)
    ds = E.decide(["BRIGADE", "HAL", "ONGC"], b, None, ann_reachable=False, provisional=True)
    assert len(ds) == 3 and all(d.rule == "HOLD" for d in ds)
    assert not any(d.rule in ("PROVISIONAL", "AUTO_APPLY") for d in ds)


def test_demerger_goes_to_hold_with_an_owner_question():
    b = _bhav("D", [728.25, 730.0, 272.2, 275], prev_closes=[np.nan, 728.25, 271.0, 272.2])
    (d,) = E.decide(["D"], b, _ann("D", b.date[2], "Demerger"), ann_reachable=True)
    assert d.classification == "DEMERGER" and d.rule == "HOLD" and d.owner_question


def test_unexplained_gap_is_held_only_when_no_source_answers():
    b = _bhav("U", [100, 101, 70.0, 71])                  # gap 0.693: >15%, no standard ratio within 3%
    (d,) = E.decide(["U"], b, None, ann_reachable=False)
    assert d.rule == "HOLD" and "no standard ratio" in d.owner_question
    assert E.decide(["U"], b, None, ann_reachable=True) == []   # reachable and nothing announced: a genuine move


def test_two_announcement_sources_that_disagree_hold():
    b = _bhav("X", [100, 102, 51, 52])
    d2 = _ann("X", b.date[2], "Bonus 1:2")
    (d,) = E.decide(["X"], b, _ann("X", b.date[2], "Bonus 1:1"), ann2=d2, ann_reachable=True)
    assert d.rule == "HOLD" and "disagree" in d.note


def test_announced_ratio_inconsistent_with_the_exchange_gap_holds():
    b = _bhav("X", [100, 102, 98, 99])                     # announced 1:1 but the price did not halve
    (d,) = E.decide(["X"], b, _ann("X", b.date[2], "Bonus 1:1"), ann_reachable=True)
    assert d.rule == "HOLD" and "inconsistent" in d.note


def test_events_are_append_only_and_tamper_evident(tmp_path):
    p = tmp_path / "ca_events.jsonl"
    b = _bhav("X", [100, 102, 51, 52], prev_closes=[np.nan, 100, 51, 51])
    ds = E.decide(["X"], b, _ann("X", b.date[2], "Bonus 1:1"), ann_reachable=True)
    pos = {"X": {"shares": 10.0, "entry": 90.0, "stop": 80.0, "target": 110.0}}
    assert E.append_events(ds, mode="shadow", scan_as_of="2026-11-20", positions=pos, path=p) == 1
    first = p.read_bytes()
    assert E.append_events(ds, mode="shadow", scan_as_of="2026-11-20", positions=pos, path=p) == 0   # idempotent
    assert E.append_events(ds, mode="shadow", scan_as_of="2026-11-27", positions=pos, path=p) == 1
    assert p.read_bytes().startswith(first)                                                          # never rewritten
    rows = E.read_events(p)
    assert rows[0]["applied"] is False and rows[0]["position_after"]["shares"] == 20.0
    assert E.verify_events(p)
    p.write_text(p.read_text().replace('"shares": 20.0', '"shares": 21.0', 1))
    assert not E.verify_events(p)


def test_config_defaults_to_shadow_and_rejects_bad_modes(tmp_path):
    assert E.load_config()["mode"] == "shadow"
    bad = tmp_path / "c.json"
    bad.write_text(json.dumps({"mode": "live"}))
    with pytest.raises(ValueError):
        E.load_config(bad)


def test_summary_line():
    ds = [E.Decision("A", "2026-11-30", "BONUS", "AUTO_APPLY"), E.Decision("T", "2026-11-19", "VENDOR_ERROR", "VENDOR_ERROR")]
    assert E.summary_line(ds, "shadow") == ("corporate actions (shadow): 1 would be auto-applied, 0 would be provisional, "
                                             "0 held (owner), 1 vendor errors would be quarantined, 0 dividends, "
                                             "0 announced and pending, 0 genuine moves released")


# ---------------------------------------------------------------------------------------- scan wiring
def _scripts():
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    return root


def test_run_scan_in_shadow_logs_and_applies_nothing(tmp_path, monkeypatch):
    from nq.data import bhavcopy as BC
    b = _bhav("TECHM", [1750, 1723, 1746, 1777], start="2026-11-17")
    monkeypatch.setattr(BC, "load", lambda path=None: b)
    vendor = {"TECHM": pd.DataFrame({"Close": [875, 861.5, 873, 888.5]}, index=b.date)}
    pos = {"TECHM": {"shares": 10.0, "entry": 1700.0, "stop": 1600.0, "target": 1900.0}}
    before = json.dumps(pos, sort_keys=True)
    res = E.run_scan(names=["TECHM"], vendor_ohlcv=vendor, positions=pos, scan_as_of="2026-11-20",
                     results_dir=tmp_path, cfg={"mode": "shadow"}, bhav_fetch=lambda a, b: {"blocked": None},
                     ann_fetch=lambda a, b: ([{"symbol": "TECHM", "exDate": "30-Nov-2026", "subject": "Bonus 1:1"}], True, "1 rows"),
                     bc_fetch=lambda a, b: ([{"symbol": "TECHM", "exDate": "2026-11-30", "subject": "BONUS 1:1"}], True, "1 rows"))
    assert json.dumps(pos, sort_keys=True) == before                      # shadow never touches positions
    rules = sorted(d["rule"] for d in res["decisions"])
    assert rules == ["PENDING", "VENDOR_ERROR"]                             # the 11-30 bonus awaits exchange prices
    rows = E.read_events(tmp_path / "ca_events.jsonl")
    assert rows and all(r["applied"] is False for r in rows)
    assert (tmp_path / "ca_shadow.json").exists() and res["summary"].startswith("corporate actions (shadow)")


def test_run_scan_never_raises(tmp_path):
    def boom(a, b):
        raise RuntimeError("network down")
    res = E.run_scan(names=["X"], vendor_ohlcv={}, positions={}, scan_as_of="2026-11-20", results_dir=tmp_path,
                     cfg={"mode": "shadow"}, bhav_fetch=boom, ann_fetch=lambda a, b: ([], False, "HTTP 403"), bc_fetch=boom)
    assert "failed" in res["reachability"]["bhavcopy"] and res["reachability"]["nse_announcements"].startswith("unreachable")


def test_cron_pass_never_aborts_and_runs_after_the_paper_book(monkeypatch, tmp_path):
    root = _scripts()
    import run_bhanushali_cron as CR
    monkeypatch.setattr(E, "run_scan", lambda **kw: (_ for _ in ()).throw(RuntimeError("boom")))
    assert CR.run_ca_engine_pass(tmp_path, {}, {"signals": []}, {"positions": {}}, "2026-12-04") is None
    src = (root / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")
    main_src = src[src.index("def main("):]
    assert main_src.index('hist_df.to_csv(sd / "portfolio_history_weekly.csv"') < main_src.index("run_ca_engine_pass(")


def test_alert_levels_red_only_for_held_hold_or_held_vendor_error(tmp_path):
    _scripts()
    import scan_health as H
    p = tmp_path / "ca_shadow.json"

    def level(decisions):
        p.write_text(json.dumps({"mode": "shadow", "summary": "s", "reachability": {}, "decisions": decisions}))
        return H.check_ca_engine(p)
    unheld = [{"symbol": "T", "date": "2026-11-17", "rule": "VENDOR_ERROR", "note": "x", "sources": {"held": False}},
              {"symbol": "D", "date": "2026-11-20", "rule": "HOLD", "owner_question": "D: demerger?", "sources": {"held": False}}]
    assert level(unheld).status == H.AMBER
    r = level([dict(unheld[1], sources={"held": True})])
    assert r.status == H.RED and any("demerger" in f.message for f in r.findings)
    assert level([dict(unheld[0], sources={"held": True})]).status == H.RED
    assert level([{"symbol": "A", "date": "2026-11-23", "rule": "GENUINE_MOVE", "sources": {"held": True}}]).status == H.GREEN
    assert H.check_ca_engine(tmp_path / "absent.json").status == H.AMBER


def test_ca_outputs_are_whitelisted_and_committed():
    _scripts()
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import test_workflow_output_paths as W
    adds = W.declared_add_paths()["cron-bhanushali-scanner.yml"]
    for f in ("results/ca_events.jsonl", "results/ca_shadow.json"):
        assert f in adds and not W._is_ignored(f)


def test_bhavcopy_does_not_remember_a_missing_file_for_a_recent_day(tmp_path, monkeypatch):
    from nq.data import bhavcopy as BC
    monkeypatch.setattr(BC, "STORE", tmp_path / "b.parquet")
    monkeypatch.setattr(BC, "DAYS", tmp_path / "days.json")
    monkeypatch.setattr(BC, "fetch_day", lambda p, d: ("no_file", None))
    today = pd.Timestamp.today().normalize()
    BC.backfill(str((today - pd.Timedelta(days=20)).date()), str(today.date()))
    days = json.loads((tmp_path / "days.json").read_text())
    assert all(pd.Timestamp(k) < today - pd.Timedelta(days=3) for k in days)
    assert days                                           # older weekdays are still remembered
