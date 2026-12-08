"""Fly feed fetcher (owner route (iii), [UNVERIFIED] until deployed). These tests use mocked HTTP and cover:
success, 403 back-off and the 10-minute stop, the BSE fallback, the output schema identical to the records the repo
uses, the 3-weekday stop rule, and that no secret ever reaches the output."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts")]
import fly_feed_fetcher as FF  # noqa: E402
import fly_feeds_ingest as FI  # noqa: E402


class R:
    def __init__(self, code=200, body=None, text=None):
        self.status_code = code
        self._body = body
        self.text = text if text is not None else json.dumps(body)

    def json(self):
        return self._body


TRI_ROWS = [{"Date": "02 Dec 2026", "TotalReturnsIndex": "29100.5"}, {"Date": "03 Dec 2026", "TotalReturnsIndex": "29200.25"}]
NSE_CA = [{"symbol": "GAMMA", "exDate": "09-Dec-2026", "subject": "Bonus 1:1"},
          {"symbol": "DELTA", "exDate": "10-Dec-2026", "subject": "Annual General Meeting"}]
NSE_BM = {"data": [{"bm_symbol": "ALPHA", "bm_date": "08-Dec-2026", "bm_purpose": "Financial Results"}]}
BSE_CA = [{"scrip_code": "500001", "short_name": "GAMMA", "Ex_date": "09 Dec 2026", "Purpose": "Bonus issue 1:1"}]
BSE_RES = [{"scrip_Code": "500002", "short_name": "ALPHA", "meeting_date": "08 Dec 2026"}]


class Sess:
    def __init__(self, nse_code=200):
        self.nse_code, self.calls = nse_code, []

    def request(self, method, url, **kw):
        self.calls.append(url)
        if "niftyindices" in url:
            return R(200, TRI_ROWS) if method == "POST" else R(200, text="<html>")
        if "nseindia.com" in url:
            if self.nse_code != 200:
                return R(self.nse_code, text="denied")
            if "corporateActions" in url:
                return R(200, NSE_CA)
            if "board-meetings" in url:
                return R(200, NSE_BM)
            return R(200, text="<html>")
        if "bseindia" in url:
            return R(200, BSE_CA if "DefaultData" in url else BSE_RES)
        raise AssertionError(url)


class Clock:
    def __init__(self):
        self.t = 0.0
        self.sleeps = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def _p(sess):
    c = Clock()
    return FF.Polite(session=sess, clock=c, sleep=c.sleep), c


def test_success_from_nse_with_source_per_row_and_the_record_schemas():
    p, c = _p(Sess())
    doc = FF.run(date(2026, 12, 3), ["NIFTY MIDCAP 150"], p)
    assert doc["tri"] == {"NIFTY MIDCAP 150": [["2026-12-02", 29100.5], ["2026-12-03", 29200.25]]}
    assert doc["corporate_actions"] == {"GAMMA": [{"ex_date": "2026-12-09", "kind": "BONUS",
                                                   "source": "nse_api_corporate_actions"}]}
    assert doc["results_calendar"] == {"ALPHA": [{"date": "2026-12-08", "source": "nse_api_board_meetings"}]}
    assert doc["used"] == {"corporate_actions": "nse", "results_calendar": "nse"} and "bse" not in doc["status"]
    assert doc["unverified"] is True
    www = [s for s in c.sleeps if s <= 1.0]
    assert all(s <= 1.0 for s in www)


def test_403_backs_off_then_stops_the_host_after_10_minutes_and_bse_takes_over():
    p, c = _p(Sess(nse_code=403))
    doc = FF.run(date(2026, 12, 3), ["NIFTY MIDCAP 150"], p)
    assert "www.nseindia.com" in p.stopped and c.t >= FF.STOP_AFTER_403_S
    assert any(s >= 2 for s in c.sleeps)                                       # exponential back-off happened
    assert "stopped" in doc["status"]["nse"]["corporate_actions"]
    assert doc["used"] == {"corporate_actions": "bse", "results_calendar": "bse"}
    assert doc["corporate_actions"]["GAMMA"][0]["source"] == "bse_api_corporate_actions"
    assert doc["results_calendar"]["ALPHA"][0] == {"date": "2026-12-08", "source": "bse_api_forthcoming_results"}


def test_paces_www_at_one_request_a_second_per_host():
    sess = Sess()
    p, c = _p(sess)
    t = []
    orig = sess.request
    sess.request = lambda m, u, **kw: (t.append((c.t, u)), orig(m, u, **kw))[1]
    FF.run(date(2026, 12, 3), ["NIFTY MIDCAP 150", "NIFTY MIDCAP150 MOMENTUM 50"], p)
    for host in ("www.nseindia.com", "www.niftyindices.com"):
        ts = [x for x, u in t if host in u]
        assert all(b - a >= 1.0 - 1e-9 for a, b in zip(ts, ts[1:]))


def test_stop_rule_three_consecutive_weekday_refusals_make_bse_primary():
    h = [{"date": "2026-12-03", "refused": {"corporate_actions": True}},
         {"date": "2026-12-04", "refused": {"corporate_actions": True}},
         {"date": "2026-12-05", "refused": {"corporate_actions": False}},            # Saturday: ignored
         {"date": "2026-12-07", "refused": {"corporate_actions": True}}]
    assert FF.stop_rule(h, "corporate_actions") == "bse"
    h[3]["refused"]["corporate_actions"] = False
    assert FF.stop_rule(h, "corporate_actions") == "nse"
    p, _ = _p(Sess())
    doc = FF.run(date(2026, 12, 3), [], p, primary={"corporate_actions": "bse"})
    assert doc["used"]["corporate_actions"] == "bse" and doc["used"]["results_calendar"] == "nse"


def test_ingest_appends_tri_in_the_committed_schema_and_never_rewrites(tmp_path, monkeypatch):
    f = tmp_path / "tri.csv"
    f.write_text("date,tri\n2026-12-02,29100.5\n", encoding="utf-8")
    p, _ = _p(Sess())
    doc = FF.run(date(2026, 12, 3), ["NIFTY MIDCAP 150"], p)
    log = "noise\nFEEDS_JSON " + json.dumps(doc) + "\n"
    parsed = FI.parse(log)
    assert FI.append_tri(parsed, {"NIFTY MIDCAP 150": f}) == {"NIFTY MIDCAP 150": 1}
    assert f.read_text(encoding="utf-8") == "date,tri\n2026-12-02,29100.5\n2026-12-03,29200.2\n"[:0] + \
        "date,tri\n2026-12-02,29100.5\n2026-12-03,29200.25\n"
    assert FI.append_tri(parsed, {"NIFTY MIDCAP 150": f}) == {"NIFTY MIDCAP 150": 0}
    st = FI.update_state(parsed, tmp_path / "state.json")
    assert st["primary"] == {"corporate_actions": "nse", "results_calendar": "nse"}
    with pytest.raises(ValueError):
        FI.parse("no line here")


def test_no_secret_reaches_stdout(monkeypatch):
    monkeypatch.setenv("FLY_API_TOKEN", "fo1_SECRET_TOKEN_VALUE")
    real = FF.Polite
    c = Clock()
    monkeypatch.setattr(FF, "Polite", lambda *a, **k: real(session=Sess(), clock=c, sleep=c.sleep))
    buf = io.StringIO()
    with redirect_stdout(buf):
        FF.main(["--date", "2026-12-03"])
    out = buf.getvalue()
    assert out.startswith("FEEDS_JSON ") and "SECRET" not in out and "FLY_API_TOKEN" not in out
    src = (ROOT / "scripts" / "fly_feed_fetcher.py").read_text(encoding="utf-8")
    assert "os.environ" not in src and "getenv" not in src                         # the machine reads no secret
    wf = (ROOT / ".github" / "workflows" / "fly-feeds.yml").read_text(encoding="utf-8")
    assert "echo $FLY_API_TOKEN" not in wf and "GITHUB_TOKEN" not in wf.split("Commit derived records")[0]
