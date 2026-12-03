"""SHADOW sizing wiring (SYS-04 Build 1): only shadow_* keys are written, every live field is byte-identical, the
51 committed calls are backfilled, heat accumulates over open calls, and missing price data carries the prior."""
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


def test_every_committed_call_is_backfilled():
    rows = _rows()
    assert len(rows) >= 51
    for r in rows:
        for k in SS.SHADOW_FIELDS:
            assert k in r, (r["id"], k)
    sized = [r for r in rows if r["shadow_binding_cap"] is not None]
    assert len(sized) >= 50
    assert all(r["shadow_risk_inr"] <= 10_000 + 0.01 for r in sized)          # 1% of the Rs 10L base


def test_only_shadow_fields_are_written_and_live_fields_stay_byte_identical():
    before = [{k: v for k, v in r.items() if k not in SS.SHADOW_FIELDS} for r in _rows()]
    after = copy.deepcopy(before)
    SS.apply_shadow_sizing(after, _synth_ohlcv({r["ticker"] for r in before}))
    for a, b in zip(before, after):
        assert {k: v for k, v in b.items() if k not in SS.SHADOW_FIELDS} == a, a["id"]
        assert json.dumps({k: v for k, v in b.items() if k not in SS.SHADOW_FIELDS}, sort_keys=True) == \
               json.dumps(a, sort_keys=True)


def test_heat_accumulates_over_open_calls_and_stops_new_size_at_six_percent():
    base = {"state": "FILLED", "exit_date": None, "issued_date": "2026-11-06"}
    rows = [dict(base, id=f"T{i}:x", ticker=f"T{i}", entry_date=f"2026-11-{10 + i:02d}", fill_price=100.0,
                 stop0=90.0) for i in range(8)]
    SS.apply_shadow_sizing(rows, _synth_ohlcv([r["ticker"] for r in rows]))
    risks = [r["shadow_risk_inr"] for r in rows]
    assert sum(risks) <= 60_000 + 0.01                                         # 6% of Rs 10L
    assert rows[-1]["shadow_size_shares"] == 0 and rows[-1]["shadow_binding_cap"] == "heat"
    assert rows[0]["shadow_binding_cap"] in ("risk_budget", "notional", "liquidity")


def test_an_exited_call_frees_its_heat():
    a = {"id": "A:x", "ticker": "A", "state": "EXITED", "issued_date": "2026-10-02", "entry_date": "2026-10-05",
         "exit_date": "2026-10-09", "fill_price": 100.0, "stop0": 90.0}
    rows = [a] + [{"id": f"B{i}:x", "ticker": f"B{i}", "state": "FILLED", "issued_date": "2026-10-09",
                   "entry_date": "2026-10-12", "exit_date": None, "fill_price": 100.0, "stop0": 90.0} for i in range(6)]
    SS.apply_shadow_sizing(rows, _synth_ohlcv([r["ticker"] for r in rows]))
    assert all(r["shadow_size_shares"] > 0 for r in rows[1:6])                 # A's risk is gone after 10-09


def test_missing_price_data_carries_the_prior_shadow_fields():
    prior = [{"id": "Z:x", **{k: v for k, v in zip(SS.SHADOW_FIELDS, (10, 1000.0, 90.0, "risk_budget", 3.0))}}]
    rows = [{"id": "Z:x", "ticker": "Z", "state": "FILLED", "issued_date": "2026-11-20", "entry_date": "2026-11-23",
             "fill_price": 100.0, "stop0": 91.0}]
    SS.apply_shadow_sizing(rows, {}, prior)
    assert rows[0]["shadow_size_shares"] == 10 and rows[0]["shadow_binding_cap"] == "risk_budget"


def test_liquidity_uses_the_20_sessions_before_the_call():
    o = _synth_ohlcv(["L"])["L"]
    v = SS.median_traded_value(o, "2026-11-23")
    m = pd.DatetimeIndex(o.index) < pd.Timestamp("2026-11-23")
    exp = float(np.median((o["Close"] * o["Volume"]).to_numpy()[m][-20:]))
    assert v == exp
    assert SS.median_traded_value(o.iloc[:10], "2026-11-23") is None          # fewer than 20 sessions
