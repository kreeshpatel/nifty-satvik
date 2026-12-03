"""SHADOW sizing wiring (SYS-04 Build 1, owner revision 2026-12-03): two labelled outputs, standalone_size_* (heat
OFF, per call) and book_size_* (heat ON, the Rs 10L book's actual open positions); the stock's own price band from
the surveillance record with a flagged 20% fallback; only those keys are written and every live field stays
byte-identical; missing price data carries the prior."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import shadow_sizing as SS  # noqa: E402


def _rows():
    return json.loads((ROOT / "results" / "issued_calls.json").read_text(encoding="utf-8"))["rows"]


def _synth_ohlcv(tickers, price=100.0, vol=1e6):
    d = pd.bdate_range("2025-06-02", "2026-12-04")
    rng = np.random.default_rng(1)
    out = {}
    for t in tickers:
        c = price * np.exp(np.cumsum(rng.normal(0, 0.01, len(d))))
        out[t] = pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": vol}, index=d)
    return out


def _trade(tid, entry_date, shares, entry=100.0, exit_date=None, stop=90.0):
    t = tid.split(":")[0]
    return {"kind": "trade", "trade_id": tid, "ticker": t, "entry_date": entry_date, "entry": entry,
            "shares": shares, "exit_date": exit_date, "stop_last_seen": stop}


def test_every_committed_call_is_backfilled_with_both_outputs():
    rows = _rows()
    assert len(rows) >= 51
    for r in rows:
        for k in SS.SHADOW_FIELDS:
            assert k in r, (r["id"], k)
        assert not any(k.startswith("shadow_") for k in r), r["id"]                  # the old single output is gone
    sized = [r for r in rows if r["standalone_size_binding_cap"] is not None]
    assert len(sized) >= 50
    assert all(r["standalone_size_risk_inr"] <= 10_000 + 0.01 for r in sized)       # 1% of the Rs 10L base
    assert all(r["standalone_size_binding_cap"] != "heat" for r in sized)           # heat OFF
    assert all(r["standalone_size_band_source"] in ("record", "fallback_20") for r in sized)
    held = [r for r in rows if r.get("book_size_fills")]
    assert held and all(f["band_source"] in ("record", "fallback_20") for r in held for f in r["book_size_fills"])


def test_only_shadow_fields_are_written_and_live_fields_stay_byte_identical():
    before = [{k: v for k, v in r.items() if k not in SS.SHADOW_FIELDS} for r in _rows()]
    after = copy.deepcopy(before)
    trades = {f"{r['ticker']}:{r['entry_date']}": _trade(f"{r['ticker']}:{r['entry_date']}", r["entry_date"], 10)
              for r in before if r.get("entry_date")}
    SS.apply_shadow_sizing(after, _synth_ohlcv({r["ticker"] for r in before}), bands={"bands": {}},
                           book_trades=trades)
    for a, b in zip(before, after):
        live = {k: v for k, v in b.items() if k not in SS.SHADOW_FIELDS}
        assert json.dumps(live, sort_keys=True) == json.dumps(a, sort_keys=True), a["id"]


def test_standalone_ignores_heat_even_with_many_open_calls():
    base = {"state": "FILLED", "exit_date": None, "issued_date": "2026-11-06"}
    rows = [dict(base, id=f"T{i}:x", ticker=f"T{i}", entry_date=f"2026-11-{10 + i:02d}", fill_price=100.0,
                 stop0=90.0) for i in range(12)]
    SS.apply_shadow_sizing(rows, _synth_ohlcv([r["ticker"] for r in rows]))
    assert all(r["standalone_size_shares"] > 0 for r in rows)
    assert {r["standalone_size_binding_cap"] for r in rows} <= {"risk_budget", "notional", "liquidity"}


def test_book_heat_uses_the_books_actual_open_positions_and_caps_at_six_percent():
    # five open positions of 1,300 shares x R unit >= 10 -> >= Rs 65,000 open risk > 6% of Rs 10L
    trades = {f"P{i}:2026-11-0{i + 2}": _trade(f"P{i}:2026-11-0{i + 2}", f"2026-11-0{i + 2}", 1300) for i in range(5)}
    trades["N:2026-11-10"] = _trade("N:2026-11-10", "2026-11-10", 50)
    rows = [{"id": "N:x", "ticker": "N", "state": "FILLED", "issued_date": "2026-11-06", "entry_date": "2026-11-10",
             "fill_price": 100.0, "stop0": 90.0, "stop": 90.0, "book_10l": [{"trade_id": "N:2026-11-10"}]}]
    rep = SS.apply_shadow_sizing(rows, _synth_ohlcv([t["ticker"] for t in trades.values()]), book_trades=trades)
    f = rows[0]["book_size_fills"][0]
    assert f["n_open"] == 5 and f["open_heat_pct"] >= 6.0
    assert f["shares"] == 0 and f["binding_cap"] == "heat"
    assert rows[0]["standalone_size_shares"] > 0                                   # the same card, heat OFF
    assert any(x.get("joined_call") == "N:x" for x in rep["book"])


def test_an_exited_book_position_frees_its_heat():
    trades = {f"P{i}:2026-10-0{i + 1}": _trade(f"P{i}:2026-10-0{i + 1}", f"2026-10-0{i + 1}", 1300,
                                                exit_date="2026-10-09") for i in range(5)}
    trades["N:2026-10-12"] = _trade("N:2026-10-12", "2026-10-12", 50)
    rows = [{"id": "N:x", "ticker": "N", "state": "FILLED", "issued_date": "2026-10-09", "entry_date": "2026-10-12",
             "fill_price": 100.0, "stop0": 90.0, "stop": 90.0, "book_10l": [{"trade_id": "N:2026-10-12"}]}]
    SS.apply_shadow_sizing(rows, _synth_ohlcv([t["ticker"] for t in trades.values()]), book_trades=trades)
    f = rows[0]["book_size_fills"][0]
    assert f["n_open"] == 0 and f["shares"] > 0 and f["binding_cap"] != "heat"


def test_band_comes_from_the_record_on_or_before_the_signal_date_else_flagged_fallback():
    rec = {"bands": {"2026-11-23": {"b": {"A": 5.0}}, "2026-11-30": {"b": {"A": 10.0}}}}
    assert SS.band_at(rec, "A", "2026-11-27") == (0.05, "record")
    assert SS.band_at(rec, "A", "2026-12-01") == (0.10, "record")
    assert SS.band_at(rec, "A", "2026-11-20") == (None, "fallback_20")             # before the record starts
    assert SS.band_at(rec, "FNO", "2026-12-01") == (None, "fallback_20")           # no band on record
    rows = [{"id": "A:x", "ticker": "A", "state": "WINDOW_OPEN", "issued_date": "2026-11-27", "card_entry": 100.0,
             "stop": 90.0}]
    SS.apply_shadow_sizing(rows, _synth_ohlcv(["A"]), bands=rec)
    assert rows[0]["standalone_size_band_pct"] == 5.0 and rows[0]["standalone_size_band_source"] == "record"
    rows[0]["issued_date"] = "2026-11-13"
    SS.apply_shadow_sizing(rows, _synth_ohlcv(["A"]), bands=rec)
    assert rows[0]["standalone_size_band_pct"] == 20.0 and rows[0]["standalone_size_band_source"] == "fallback_20"


def test_missing_price_data_carries_the_prior_fields():
    vals = (10, 1000.0, 90.0, "risk_budget", 3.0, 4.2, 20.0, "fallback_20")
    prior = [{"id": "Z:x", **dict(zip(SS.STANDALONE_FIELDS, vals)), "book_size_fills": [{"trade_id": "Z:1"}]}]
    rows = [{"id": "Z:x", "ticker": "Z", "state": "FILLED", "issued_date": "2026-11-20", "entry_date": "2026-11-23",
             "fill_price": 100.0, "stop0": 91.0, "book_10l": [{"trade_id": "Z:1"}]}]
    SS.apply_shadow_sizing(rows, {}, prior)
    assert rows[0]["standalone_size_shares"] == 10 and rows[0]["standalone_size_binding_cap"] == "risk_budget"
    assert rows[0]["book_size_fills"] == [{"trade_id": "Z:1"}]


def test_liquidity_uses_the_20_sessions_before_the_call():
    o = _synth_ohlcv(["L"])["L"]
    v = SS.median_traded_value(o, "2026-11-23")
    m = pd.DatetimeIndex(o.index) < pd.Timestamp("2026-11-23")
    exp = float(np.median((o["Close"] * o["Volume"]).to_numpy()[m][-20:]))
    assert v == exp
    assert SS.median_traded_value(o.iloc[:10], "2026-11-23") is None          # fewer than 20 sessions
