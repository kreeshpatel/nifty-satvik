"""Daily end-of-day risk scan (Build track item 2, IDEA-28): every pre-stated RED and AMBER rule fires on a
synthetic position built to hit it; a missing source is AMBER "data missing", never a silent GREEN; a same-day
re-run is idempotent; the scan writes nothing but results/daily_risk_scan.json and the one GitHub issue."""
from __future__ import annotations

import builtins
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import eod_risk_scan as S  # noqa: E402
from nq.data import trading_calendar as TC  # noqa: E402

TODAY = "2026-12-03"
CAL = lambda a, b: TC.sessions_between(a, b)  # noqa: E731


def _px(last=100.0, n=300, locked=False, drop=0.0):
    d = pd.bdate_range(end=TODAY, periods=n)
    c = np.full(n, 100.0)
    c[-1] = last
    df = pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1e6}, index=d)
    if locked:
        df.iloc[-1] = [last, last, last, last, 1e3]
    return df


def _pos(t="A", entry=100.0, stop=90.0, shares=100.0, book="call", entry_date="2026-10-01", **kw):
    return dict({"book": book, "id": f"{t}:{entry_date}", "ticker": t, "entry_date": entry_date, "entry": entry,
                 "stop": stop, "shares": shares, "sector": "X"}, **kw)


SURV = {"lists": {"2026-11-23": {"gsm": {}, "asm_lt": {}}, "2026-12-03": {"gsm": {}, "asm_lt": {}}},
        "bands": {"2026-12-02": {"b": {"A": 20.0}}, "2026-12-03": {"b": {"A": 20.0}}}}
TRI = [("2026-09-30", 100.0), (TODAY, 105.0)]


def _marks(prices):
    """The exchange bhavcopy rows a scan date would carry: each name's own bar ON the scan date only."""
    out = {}
    for t, df in prices.items():
        if len(df) and str(df.index[-1].date()) == TODAY:
            out[t] = {"date": TODAY, "close": df["Close"].iloc[-1], "prev_close": df["Close"].iloc[-2],
                      "high": df["High"].iloc[-1], "low": df["Low"].iloc[-1]}
    return out


def _run(positions, prices, *, surv=None, results=None, ca=None, meta=None, tri=TRI, marks="auto"):
    return S.scan(TODAY, positions, meta or {"as_of": "2026-11-27", "equity": 1_000_000.0}, prices=prices, tri=tri,
                  surveillance=surv if surv is not None else SURV, results_cal={} if results is None else results,
                  ca_events={} if ca is None else ca, calendar=CAL,
                  marks=_marks(prices) if marks == "auto" else marks)


def _one(e, t="A"):
    return next(r for r in e["positions"] if r["ticker"] == t)


def test_a_clean_position_is_green_and_carries_every_field():
    e = _run([_pos()], {"A": _px(104.0)})
    r = _one(e)
    assert r["level"] == "GREEN", r["flags"]
    for k in ("last_close", "pnl_inr", "pnl_pct", "open_r", "excess_pct", "stop_dist_pct", "stop_dist_atr", "unit"):
        assert r.get(k) is not None, k
    assert r["pnl_inr"] == pytest.approx(400.0) and r["excess_pct"] == pytest.approx(4.0 - 5.0)
    assert "pledge: no feed" in r["flags"]["info"]
    assert r["mark_source"] == "bhavcopy" and r["data_missing"] == []
    assert e["level"] == "GREEN"


# ------------------------------------------------------------------------------------------------ RED rules
def test_red_lower_circuit_locked_today():
    df = _px(100.0)
    df.iloc[-1] = [80.0, 80.0, 80.0, 80.0, 1e3]                      # one-price bar at -20%
    r = _one(_run([_pos(stop=70.0)], {"A": df}))
    assert r["level"] == "RED" and any("lower circuit locked" in f for f in r["flags"]["red"])


def test_red_surveillance_stage_increased_since_entry():
    surv = json.loads(json.dumps(SURV))
    surv["lists"]["2026-12-03"]["asm_lt"] = {"A": 2}
    r = _one(_run([_pos()], {"A": _px(101.0)}, surv=surv))
    assert r["level"] == "RED" and any("surveillance stage up" in f for f in r["flags"]["red"])


def test_red_corporate_action_ex_date_within_two_sessions():
    r = _one(_run([_pos()], {"A": _px(101.0)}, ca={"A": [{"ex_date": "2026-12-07", "kind": "BONUS"}]}))
    assert r["level"] == "RED" and any("BONUS ex-date" in f for f in r["flags"]["red"])
    r = _one(_run([_pos()], {"A": _px(101.0)}, ca={"A": [{"ex_date": "2026-12-14", "kind": "BONUS"}]}))
    assert r["level"] == "GREEN" and any("BONUS ex-date" in f for f in r["flags"]["info"])


def test_red_open_loss_beyond_one_and_a_half_hybrid_r():
    r = _one(_run([_pos(entry=100.0, stop=95.0)], {"A": _px(92.0)}))      # unit = max(5, ATR~2) = 5 -> -1.6R
    assert r["open_r"] <= -1.5 and r["level"] == "RED"
    r = _one(_run([_pos(entry=100.0, stop=95.0)], {"A": _px(94.0)}))      # -1.2R
    assert r["level"] == "GREEN"


def test_red_book_heat_above_eight_percent():
    pos = [_pos(t=f"B{i}", book="10L", shares=1000.0, sector=f"S{i}") for i in range(9)]   # 9 x Rs 10,000 = 9%
    e = _run(pos, {f"B{i}": _px(101.0) for i in range(9)})
    assert e["book"]["heat_pct"] == pytest.approx(9.0) and e["book"]["level"] == "RED" and e["level"] == "RED"
    assert e["book"]["largest_name"]["risk_pct"] == pytest.approx(1.0)
    assert e["book"]["largest_cluster"]["risk_pct"] == pytest.approx(1.0)


# ------------------------------------------------------------------------------------------------ AMBER rules
def test_amber_results_within_five_sessions():
    r = _one(_run([_pos()], {"A": _px(101.0)}, results={"A": ["2026-12-09"]}))
    assert r["level"] == "AMBER" and any("results on 2026-12-09" in f for f in r["flags"]["amber"])
    r = _one(_run([_pos()], {"A": _px(101.0)}, results={"A": ["2026-12-21"]}))
    assert r["level"] == "GREEN"


def test_amber_price_band_cut():
    surv = json.loads(json.dumps(SURV))
    surv["bands"]["2026-12-03"]["b"]["A"] = 10.0
    r = _one(_run([_pos()], {"A": _px(101.0)}, surv=surv))
    assert r["level"] == "AMBER" and any("price band cut" in f for f in r["flags"]["amber"])


def test_amber_stale_price_bar():
    r = _one(_run([_pos()], {"A": _px(101.0).iloc[:-2]}))
    assert r["level"] == "AMBER" and "marks stale" in r["data_missing"]


def test_the_exchange_bhavcopy_is_the_primary_mark():
    marks = {"A": {"date": TODAY, "close": 103.0, "prev_close": 100.0, "high": 104.0, "low": 99.0}}
    r = _one(_run([_pos()], {"A": _px(150.0)}, marks=marks))                       # vendor disagrees: ignored
    assert r["mark_source"] == "bhavcopy" and r["last_close"] == 103.0 and r["level"] == "GREEN"


def test_vendor_is_a_flagged_fallback_when_the_bhavcopy_has_no_row():
    r = _one(_run([_pos()], {"A": _px(101.0)}, marks={}))
    assert r["mark_source"] == "vendor" and r["last_close"] == 101.0
    assert any("mark: vendor fallback" in f for f in r["flags"]["info"])
    assert r["level"] == "AMBER" and "bhavcopy row for the name" in r["data_missing"]
    e = _run([_pos()], {"A": _px(101.0)}, marks=None)                            # bhavcopy unreachable
    assert _one(e)["mark_source"] == "vendor" and e["book"]["data_missing"] == {"bhavcopy": 1}


def test_data_missing_is_reported_once_per_source_at_book_level_not_per_row():
    pos = [_pos(t=f"N{i}") for i in range(5)]
    e = _run(pos, {f"N{i}": _px(101.0) for i in range(5)}, results=None)
    e = S.scan(TODAY, pos, {"as_of": "2026-11-27", "equity": 1e6}, prices={f"N{i}": _px(101.0) for i in range(5)},
               marks=_marks({f"N{i}": _px(101.0) for i in range(5)}), tri=TRI, surveillance=SURV, results_cal=None,
               ca_events={}, calendar=CAL)
    assert e["book"]["data_missing"] == {"results calendar": 5}
    assert e["book"]["flags"]["amber"] == ["data missing: results calendar (5 of 5 rows)"]
    for r in e["positions"]:
        assert not any("data missing" in f for f in r["flags"]["amber"])       # no per-row flood
        assert r["level"] == "AMBER" and r["data_missing"] == ["results calendar"]   # still never a silent GREEN


@pytest.mark.parametrize("missing", ["prices", "marks", "results", "ca", "surv"])
def test_fail_open_any_missing_source_is_amber_never_green(missing):
    px = {"A": _px(101.0)}
    e = S.scan(TODAY, [_pos()], {"as_of": "2026-11-27", "equity": 1e6},
               prices=None if missing == "prices" else px, marks=None if missing == "marks" else _marks(px), tri=TRI,
               surveillance=None if missing == "surv" else SURV,
               results_cal=None if missing == "results" else {}, ca_events=None if missing == "ca" else {},
               calendar=CAL)
    r = _one(e)
    assert r["level"] == "AMBER" and r["data_missing"], r
    assert e["book"]["flags"]["amber"] and e["level"] != "GREEN"


def test_stale_surveillance_record_and_stale_book_log_are_amber():
    surv = {"lists": {"2026-11-20": {"gsm": {}, "asm_lt": {}}}, "bands": {}}
    r = _one(_run([_pos()], {"A": _px(101.0)}, surv=surv))
    assert any("surveillance record stale" in m for m in r["data_missing"]) and r["level"] == "AMBER"
    e = _run([_pos(book="10L")], {"A": _px(101.0)}, meta={"as_of": "2026-11-13", "equity": 1e6})
    assert any("holdings log stale" in m for m in _one(e)["data_missing"])


def test_a_bonus_since_entry_is_restated_not_read_as_a_loss():
    df = _px(50.5)
    df.loc[:, ["Open", "High", "Low", "Close"]] = df[["Open", "High", "Low", "Close"]] * 0.5   # vendor-adjusted
    df.iloc[-1, df.columns.get_loc("Close")] = 50.5
    r = _one(_run([_pos(entry=100.0, stop=90.0, shares=100.0)], {"A": df}))
    assert r["basis_factor"] == pytest.approx(0.5) and r["entry"] == pytest.approx(50.0) and r["shares"] == 200
    assert r["open_r"] > 0 and not r["flags"]["red"]
    assert any("corporate action since entry" in f for f in r["flags"]["amber"])


# ------------------------------------------------------------------------------------------------ output
def test_idempotent_rerun_on_the_same_day(tmp_path):
    out = tmp_path / "daily_risk_scan.json"
    e = _run([_pos()], {"A": _px(101.0)})
    S.write(dict(e, date="2026-12-02"), out)
    S.write(e, out)
    first = out.read_bytes()
    S.write(e, out)
    assert out.read_bytes() == first
    doc = json.loads(first)
    assert list(doc["scans"]) == ["2026-12-02", TODAY]


def test_only_the_scan_file_and_the_issue_are_written(tmp_path, monkeypatch):
    out = tmp_path / "results" / "daily_risk_scan.json"
    out.parent.mkdir()
    monkeypatch.setattr(S, "OUT", out)
    monkeypatch.setattr(S.write, "__defaults__", (out,))
    written, gh_calls = [], []
    real_open, real_wt = builtins.open, Path.write_text

    def spy_open(f, mode="r", *a, **k):
        if any(c in mode for c in "wax+"):
            written.append(str(Path(f).resolve()))
        return real_open(f, mode, *a, **k)

    def spy_wt(self, *a, **k):
        written.append(str(self.resolve()))
        return real_wt(self, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(Path, "write_text", spy_wt)
    import nq.data.ohlcv as OH
    import nq.data.surveillance as SV
    pos = [_pos(t="A", entry=100.0, stop=95.0)]
    monkeypatch.setattr(OH, "download_ohlcv", lambda *a, **k: {"A": _px(90.0)})
    monkeypatch.setattr(SV, "load_record", lambda *a, **k: SURV)
    monkeypatch.setattr(S, "book_positions", lambda log, sec: ([], {"as_of": "2026-11-27", "equity": 1e6}))
    monkeypatch.setattr(S, "call_positions", lambda rows, sec: pos)
    monkeypatch.setattr(S, "fetch_results_calendar", lambda a, b: {})
    monkeypatch.setattr(S, "fetch_ca_events", lambda a, b: {})
    monkeypatch.setattr(S, "fetch_tri", lambda d: TRI)
    monkeypatch.setattr(S, "fetch_marks", lambda d, t: _marks({"A": _px(90.0)}))

    def fake_gh(args):
        gh_calls.append(args[:2])
        return "[]" if args[:2] == ["issue", "list"] else ""

    real_sync = S.sync_issue
    monkeypatch.setattr(S, "sync_issue", lambda e, gh=None: real_sync(e, gh=fake_gh))
    assert S.main(["--date", TODAY]) == 0
    assert set(written) == {str(out.resolve())}, written
    assert gh_calls == [["issue", "list"], ["issue", "create"]]                   # RED: -2R on A
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["scans"][TODAY]["red_names"] == ["A"]


def test_issue_opens_updates_and_closes():
    calls = []

    def gh(existing):
        def run(args):
            calls.append(args)
            return json.dumps(existing) if args[:2] == ["issue", "list"] else ""
        return run

    red = {"date": TODAY, "level": "RED", "positions": [{"ticker": "A", "book": "call", "id": "A:x", "level": "RED",
                                                          "flags": {"red": ["open loss -2.00R"]}}],
           "book": {"flags": {"red": []}}}
    assert S.sync_issue(red, gh([])) == "opened"
    assert calls[-1][:2] == ["issue", "create"] and calls[-1][3] == f"RED risk flags {TODAY}"
    assert S.sync_issue(red, gh([{"number": 7, "title": "RED risk flags 2026-12-02"}])) == "updated #7"
    assert calls[-1][:3] == ["issue", "edit", "7"]
    green = dict(red, level="AMBER")
    assert S.sync_issue(green, gh([{"number": 7, "title": "RED risk flags 2026-12-02"}])) == "closed 1"
    assert calls[-1][:3] == ["issue", "close", "7"]
    assert S.sync_issue(green, gh([])) == "none"


def test_fetch_marks_reads_the_bhavcopy_in_memory_and_writes_nothing(monkeypatch):
    body = ("SYMBOL, SERIES, DATE1, PREV_CLOSE, OPEN_PRICE, HIGH_PRICE, LOW_PRICE, LAST_PRICE, CLOSE_PRICE, AVG_PRICE, "
            "TTL_TRD_QNTY, TURNOVER_LACS, NO_OF_TRADES, DELIV_QTY, DELIV_PER\n"
            "A, EQ, 03-Dec-2026, 100.00, 100.00, 104.00, 99.00, 103.00, 103.00, 101.0, 1000, 1.0, 10, 500, 50.00\n"
            "A, BL, 03-Dec-2026, 100.00, 100.00, 104.00, 99.00, 90.00, 90.00, 101.0, 1000, 1.0, 10, 500, 50.00\n"
            "Z, EQ, 03-Dec-2026, 10.00, 10.00, 10.00, 10.00, 10.00, 10.00, 10.0, 1000, 1.0, 10, 500, 50.00\n").encode()

    class R:
        status_code, content = 200, body

    class Sess:
        def get(self, *a, **k):
            return R()

    written = []
    real = Path.write_bytes
    monkeypatch.setattr(Path, "write_bytes", lambda self, *a: written.append(self) or real(self, *a))
    m = S.fetch_marks(TODAY, ["A"], session=Sess())
    assert m == {"A": {"date": TODAY, "close": 103.0, "prev_close": 100.0, "high": 104.0, "low": 99.0,
                       "series": "EQ"}}
    assert written == []

    class Stale:
        status_code, content = 200, body.replace(b"03-Dec-2026", b"02-Dec-2026")

    assert S.fetch_marks(TODAY, ["A"], session=type("S2", (), {"get": lambda self, *a, **k: Stale()})()) is None
