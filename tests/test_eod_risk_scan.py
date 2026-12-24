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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import redirect as _frozen_redirect  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _frozen_inputs():
    """Bot-written inputs are read from the dated frozen copy (tests/frozen.py), never the live file."""
    with pytest.MonkeyPatch.context() as mp:
        _frozen_redirect(mp, S)
        yield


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
    monkeypatch.setattr(S, "fetch_calendars", lambda a, b, **k: ({}, {}, {"results_calendar": "x",
                                                                            "corporate_actions": "x"}))
    monkeypatch.setattr(S, "fetch_pr_feeds", lambda d, **k: ([], [], [], "0/0"))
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


# ------------------------------------------------------------------------------------------------ archive PR zips
def _pr_zip(day: str) -> bytes:
    import io
    import zipfile
    d = pd.Timestamp(day)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(f"bm{d:%d%m%Y}.txt", "\n".join([
            "COMPANY NAME    SYMBOL     : BM DATE    : BM PURPOSE",
            "Alpha Limited ALPHA : 08-DEC-2026 : Financial Results To consider the results",
            "Beta Limited BETA : 07-DEC-2026 : Fund Raising/Other business matters", ""]))
        z.writestr(f"bc{d:%d%m%Y}.csv", "\n".join([
            "SERIES,SYMBOL,SECURITY,RECORD_DT,BC_STRT_DT,BC_END_DT,EX_DT,ND_STRT_DT,ND_END_DT,PURPOSE",
            "EQ,GAMMA,Gamma Ltd,2026-12-09,,,2026-12-09,,,BONUS 1:1",
            "EQ,DELTA,Delta Ltd,2026-12-10,,,2026-12-10,,,ANNUAL GENERAL MEETING",
            "N1,NCD1,Some NCD,2026-12-10,,,2026-12-10,,,INTEREST PAYMENT", ""]))
    return buf.getvalue()


class _ArcSession:
    def __init__(self, codes=None):
        self.urls, self.codes = [], codes or {}

    def get(self, url, headers=None, timeout=None):
        self.urls.append(url)

        class R:
            pass
        r = R()
        name = url.rsplit("/", 1)[-1]
        r.status_code = self.codes.get(name, 200)
        r.content = _pr_zip(f"20{name[6:8]}-{name[4:6]}-{name[2:4]}") if r.status_code == 200 else b""
        return r


def test_archive_pr_zips_give_the_results_calendar_and_ca_events_with_source(monkeypatch):
    import nq.data.bhavcopy as BC
    monkeypatch.setattr(BC, "MIN_INTERVAL_S", 0.0)
    sess = _ArcSession()
    bm, bc, note = S.fetch_pr_feeds("2026-12-03", lookback_days=3, session=sess)
    assert all("nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR" in u for u in sess.urls)
    assert len(sess.urls) == len(set(sess.urls)) and note.startswith(f"{len(sess.urls)}/")
    rc = S.results_from_bm(bm, "2026-12-03", "2026-12-17")
    assert rc == {"ALPHA": [{"date": "2026-12-08", "source": "nse_archive_pr_bm"}]}
    ca = S.ca_from_rows(bc, "2026-12-03", "2026-12-17", "nse_archive_pr_bc")
    assert ca == {"GAMMA": [{"ex_date": "2026-12-09", "kind": "BONUS", "source": "nse_archive_pr_bc"}]}


def test_archive_first_and_the_www_api_only_for_a_feed_it_could_not_give():
    api_calls = []
    pr_ok = lambda today: ([{"symbol": "A", "bm_date": "05-DEC-2026", "purpose": "Financial Results"}], [], "1/1")
    rc, ca, src = S.fetch_calendars("2026-12-03", "2026-12-17", pr=pr_ok,
                                    api_results=lambda a, b: api_calls.append("r"), api_ca=lambda a, b: api_calls.append("c"))
    assert api_calls == [] and src["results_calendar"] == "nse_archive_pr_bm" and ca == {}
    rc, ca, src = S.fetch_calendars("2026-12-03", "2026-12-17", pr=lambda today: (None, None, "0/22"),
                                    api_results=lambda a, b: None, api_ca=lambda a, b: {"X": []})
    assert rc is None and src["results_calendar"] is None and src["corporate_actions"] == "nse_api_corporate_actions"


def test_a_results_row_names_its_source():
    entry = S.scan("2026-12-03", [_pos(t="A", entry=100.0, stop=90.0)], {"as_of": "2026-12-03", "equity": 1e6},
                   prices={"A": _px(100.0)}, tri=TRI, surveillance=SURV,
                   results_cal={"A": [{"date": "2026-12-04", "source": "nse_archive_pr_bm"}]}, ca_events={},
                   calendar=CAL, marks=_marks({"A": _px(100.0)}))
    row = entry["positions"][0]
    assert row["next_results"] == "2026-12-04" and row["next_results_source"] == "nse_archive_pr_bm"
    assert any("results on 2026-12-04" in x for x in row["flags"]["amber"])


def test_tri_comes_from_the_backpage_endpoint_and_parses_in_memory():
    import json as _json

    class Sess:
        def __init__(self):
            self.posts = []

        def get(self, url, **kw):
            return None

        def post(self, url, **kw):
            self.posts.append(url)

            class R:
                text = _json.dumps([{"Date": "03 Dec 2026", "TotalReturnsIndex": "29200.25"}])
            return R()
    s = Sess()
    assert S.fetch_tri_live("NIFTY MIDCAP 150", "2026-11-01", "2026-12-03", session=s) == [("2026-12-03", 29200.25)]
    assert s.posts == ["https://www.niftyindices.com/BackPage/getTotalReturnIndexString"]


# ---- exit stage (swing desk step 2, display only) ----------------------------------------------------------------------
def _card(target=False, pattern=False, pending=None, frac=1.0, entry=100.0, stop=95.0):
    return {"ticker": "AAA", "bought_date": "2026-11-30", "entry": entry, "stop": stop,
            "exit_plan": {"tranches": [{"type": "target", "level": 110.0}, {"type": "pattern", "arm": 112.5},
                                       {"type": "runner", "level": 98.0}]},
            "exit_stage": {"target_booked": target, "pattern_booked": pattern, "fraction_remaining": frac,
                           "pending_exit": pending}}


def _call_row(last=105.0, entry=100.0):
    return {"book": "call", "id": "AAA:2026-11-27", "ticker": "AAA", "entry_date": "2026-11-30", "entry": entry,
            "last_close": last, "level": "GREEN", "flags": {"red": [], "amber": [], "info": []}}


def test_exit_stage_reads_the_card_and_places_the_mark_in_designed_r():
    x = S.exit_stage_for(_call_row(), _card(), None)
    assert x["stage"].startswith("1 of 3") and x["next_level"] == 110.0 and x["r_to_level"] == 1.0
    x = S.exit_stage_for(_call_row(last=113.0), _card(target=True, frac=0.6), None)
    assert x["stage"].startswith("2 of 3") and "ARMED" in x["next"] and x["r_to_level"] == -0.1
    x = S.exit_stage_for(_call_row(last=120.0), _card(target=True, pattern=True, frac=0.2), None)
    assert x["stage"].startswith("3 of 3") and x["r_to_level"] == -4.4         # cushion above the 44-week SMA
    x = S.exit_stage_for(_call_row(), _card(pending={"kind": "full", "reason": "stop", "fills": "next open"}), None)
    assert x["stage"] == "exit pending" and x["r_to_level"] is None


def test_exit_stage_cross_checks_the_tranche_record():
    tr = {"sh0": 100.0, "remaining_shares": 60.0, "tranches": [{"fraction_of_original": 0.4}]}
    assert S.exit_stage_for(_call_row(), _card(target=True, frac=0.6), tr)["checks"] == []
    assert "tranche record holds 0.60" in S.exit_stage_for(_call_row(), _card(frac=1.0), tr)["checks"][0]
    over = {"sh0": 100.0, "remaining_shares": 0.0, "tranches": [{"fraction_of_original": 0.6}] * 2}
    assert any("above 1" in c for c in S.exit_stage_for(_call_row(), _card(frac=0.0), over)["checks"])


def test_exit_stage_without_a_card_or_on_another_basis_shows_no_distance():
    assert S.exit_stage_for(_call_row(), None, None)["stage"].startswith("n/a")
    x = S.exit_stage_for(_call_row(entry=50.0), _card(), None)                 # e.g. a 1:2 split since the card
    assert x["r_to_level"] is None and "price basis" in x["checks"][0]


def test_attach_exit_stages_is_display_only():
    entry = {"level": "GREEN", "counts": {"RED": 0, "AMBER": 0, "GREEN": 2},
             "positions": [_call_row(), {**_call_row(), "book": "10L"}]}
    before = json.dumps({k: entry[k] for k in ("level", "counts")}) + json.dumps(
        [(r["level"], r["flags"]) for r in entry["positions"]])
    S.attach_exit_stages(entry, {"signals": [_card()], "generated_at": "2026-12-11"},
                         {"trades": [{"trade_id": "AAA:2026-11-30", "sh0": 1.0, "remaining_shares": 1.0}]})
    after = json.dumps({k: entry[k] for k in ("level", "counts")}) + json.dumps(
        [(r["level"], r["flags"]) for r in entry["positions"]])
    assert before == after
    assert "exit_stage" in entry["positions"][0] and "exit_stage" not in entry["positions"][1]
    assert entry["exit_stage_meta"]["calls"] == 1 and entry["exit_stage_meta"]["display_only"]


def test_exit_stage_notes_a_target_reached_since_the_card():
    x = S.exit_stage_for(_call_row(last=111.0), _card(), None)
    assert "likely filled" in x["next"] and x["r_to_level"] == -0.2
    x = S.exit_stage_for(_call_row(), _card(pending={"kind": "full", "reason": "stop", "fills": "next open"}), None)
    assert "record updates Saturday" in x["next"]


def test_a_broken_card_file_never_stops_the_scan_save(monkeypatch):
    import inspect
    src = inspect.getsource(S.main)
    i = src.index("attach_exit_stages(entry")
    assert "try:" in src[max(0, i - 200):i] and src.index("write(entry)") > i
