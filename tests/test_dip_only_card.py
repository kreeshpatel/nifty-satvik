"""C1 (owner 2026-12-13): a card whose entry is above the no-chase price warns and prints the record's own fill bounds.

Warn only: no call is removed and no fill changes. The bounds are checked against the ENGINE, not against a copy of its
formula: a one-signal panel is replayed through `backtest` with the window's open set to each paisa around both ends.
"""
from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import run_bhanushali_cron as C  # noqa: E402
import run_bhanushali_weekly_rank as R94  # noqa: E402
import weekly_owner_brief as WB  # noqa: E402

# (ticker, entry, card stop, signal-week low, high, 44-week SMA) as issued; the SMA is recovered from ext_pct
CARDS = {
    "FINCABLES": (1309.0, 1178.1, 1076.0, 1309.2, 1309.0 / 1.2494),
    "KALYANKJIL": (592.0, 532.8, 494.3, 603.35, 592.0 / 1.2709),
    "BALRAMCHIN": (669.25, 602.33, 580.7, 691.4, 669.25 / 1.2035),
    "J&KBANK": (166.39, 149.75, 145.25, 168.0, 166.39 / 1.2002),
}
LIVE = {**C.LIVE_DISCIPLINE, **C.LIVE_EXIT, **C.LIVE_STALENESS, **C.LIVE_FILL_GUARD}


@pytest.fixture(scope="module")
def panel():
    from build_r94_golden_fixture import synth_universe
    ohlcv, _ = synth_universe()
    return R94.prep_weekly_rank(ohlcv, **C.LIVE_PREP), {t: [(date(2000, 1, 1), date(2100, 1, 1))] for t in ohlcv}


def _engine_fills(panel, opn, lo, hi, sma, card_close) -> bool:
    """Does the live engine fill a window whose every open is `opn`? One name, one signal, real `backtest`."""
    P, mem = panel
    t, s0 = next((t, s) for t, s in P.items() if s["entry_win"] and max(s["entry_win"]) > 60)
    s = copy.deepcopy(s0)
    i = max(k for k in s["entry_win"])
    days, _, _, rk, _, org = s["entry_win"][i]
    s["entry_win"] = {i: (days, lo, hi, rk, sma, org)}
    s["c"] = np.array(s["c"], dtype=float); s["o"] = np.array(s["o"], dtype=float)
    s["c"][i - 1] = card_close
    for j in days:
        s["o"][j] = opn
    led: list = []
    out = R94.backtest({t: s}, mem, ledger=led, uncapped=True, return_state=True, a_grade={(t, i)}, **LIVE)
    return bool(led or out["open_positions"])


@pytest.mark.parametrize("name", list(CARDS))
def test_the_printed_bounds_are_the_engines_fill_bounds_to_the_paisa(panel, name):
    entry, _, lo, hi, sma = CARDS[name]
    stop = C._record_stop(entry, lo)
    g = C._dip_only_guidance(entry, round(stop, 2), lo, hi, sma)
    a, b = g["buy_zone_low"], g["buy_zone_high"]
    for px, want in ((a, True), (b, True), ((a + b) / 2, True), (a - 0.01, False), (b + 0.01, False), (entry, False)):
        assert _engine_fills(panel, round(px, 2), lo, hi, sma, entry) is want, (name, px, g)


def test_the_note_is_the_owners_wording():
    e, st, lo, hi, sma = CARDS["FINCABLES"]
    g = C._dip_only_guidance(e, st, lo, hi, sma)
    assert g["buy_note"] == ("Not buyable at current price. Buy only if it opens between 1178.11 and 1257.24 during the "
                             "buy window; stop 1178.10.")
    assert g["no_chase_above"] == 1257.24


def test_a_card_at_or_below_the_no_chase_price_is_untouched():
    """MCX, TECHM and ACE: the zone TOP passed the no-chase price but the entry did not. No note."""
    for entry, ext in ((2961.0, 16.75), (895.0, 19.67), (1160.6, 18.64)):
        assert C._dip_only_guidance(entry, entry * 0.9, entry * 0.85, entry * 1.03, entry / (1 + ext / 100)) == {}
    assert C._dip_only_guidance(120.0, 108.0, 100.0, 125.0, 100.0) == {}            # exactly at the cap
    assert C._dip_only_guidance(120.0, 108.0, 100.0, 125.0, float("nan")) == {}


def test_a_stop_above_the_no_chase_price_prints_no_range():
    g = C._dip_only_guidance(150.0, 135.0, 100.0, 151.0, 100.0)
    assert g["buy_zone_low"] is None and "No open in the buy window can be filled" in g["buy_note"]


def test_no_call_is_removed_and_the_record_is_byte_identical(panel, monkeypatch):
    """Same scan with the C1 guidance on and off: same calls in the same order, and the ledger and state untouched."""
    P, mem = panel
    P = copy.deepcopy(P)
    live = [t for t, s in P.items() if s.get("last_signal")]
    if not live:                                            # the fixture's last week may be quiet: give it one signal
        t = next(iter(P)); s = P[t]
        P[t]["last_signal"] = {"fri_idx": len(s["c"]) - 1, "lo": float(s["c"][-1]) * .9, "hi": float(s["c"][-1]) * 1.05, "rank": .1}
        live = [t]
    for t in live:                                          # push each live card above its no-chase price
        wa = P[t]["wsma_at"]; k = [k for k, v in wa.items() if v == v][-1]
        wa[k] = float(P[t]["c"][-1]) / 1.25
    gen = str(max(pd.Timestamp(s["dates"][-1]) for s in P.values()).date())

    def scan():
        led: list = []
        kw = dict(return_state=True, a_grade=R94.grade_a_entries(P), **LIVE)
        out = R94.backtest(P, mem, ledger=led, uncapped=True, **kw)
        pap = R94.backtest(P, mem, ledger=[], **kw)
        before = json.dumps([led, out["open_positions"]], default=str, sort_keys=True)
        env = C.build_envelopes(P, out, led, pap, gen, None)
        env = env[0] if isinstance(env, tuple) else env
        assert json.dumps([led, out["open_positions"]], default=str, sort_keys=True) == before
        return before, [s for s in env["signals"] if s.get("status") == "FRESH"]

    rec_on, on = scan()
    monkeypatch.setattr(C, "_dip_only_guidance", lambda *a: {})
    monkeypatch.setattr(C, "_min_zone_guidance", lambda *a: {})                     # C2, same guarantee
    rec_off, off = scan()
    assert rec_on == rec_off
    assert on and [s["ticker"] for s in on] == [s["ticker"] for s in off]
    assert any(s.get("buy_only_if_dips") for s in on), "vacuous: no card was above its no-chase price"
    drop = {"buy_zone_low", "buy_zone_high", "no_chase_above", "buy_only_if_dips", "buy_note"}
    strip = lambda cs: [{k: v for k, v in c.items() if k not in drop} for c in cs]  # noqa: E731
    assert strip(on) == strip(off)


def test_the_owner_brief_prints_the_note_not_a_zone(tmp_path):
    e, st, lo, hi, sma = CARDS["KALYANKJIL"]
    card = {"ticker": "KALYANKJIL", "status": "FRESH", "stop": st, "buy_window_until": "2026-11-13",
            **C._dip_only_guidance(e, st, lo, hi, sma)}
    (tmp_path / "signals_today_weekly.json").write_text(json.dumps({"signals": [card]}))
    text = str(WB.calls_section(tmp_path))
    assert "Not buyable at current price" in text and "KALYANKJIL: buy " not in text
