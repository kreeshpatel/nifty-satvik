"""prod-fix 2026-12-03: no fill at or below the card's stop (`no_fill_at_or_below_stop`).

The engine fills on any open strictly inside (band_low, band_high), but the card's stop is
max(band_low, card_entry x 0.90), so the band low can sit BELOW the printed stop (J&K Bank 2026: band low
145.25 < stop 149.75). An open between them is a position that starts already stopped out. The guard refuses
it; the order stays live for the rest of the window.

Hermetic: the synthetic golden fixture, no network, no live cache. The real-data diff (the 4 uncapped fills
counted by diagnostics/research/2026-12_fill_vs_stop) is checked only when the corrected universe is present.
"""
from __future__ import annotations

import copy
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import issued_calls as IC  # noqa: E402
import run_bhanushali_cron as C  # noqa: E402
import run_bhanushali_weekly_rank as R94  # noqa: E402

LIVE = {**C.LIVE_DISCIPLINE, **C.LIVE_EXIT, **C.LIVE_STALENESS}


def _all_members(ohlcv):
    return {t: [(date(2000, 1, 1), date(2100, 1, 1))] for t in ohlcv}


@pytest.fixture(scope="module")
def universe():
    from build_r94_golden_fixture import synth_universe
    ohlcv, _ = synth_universe()
    return ohlcv


@pytest.fixture(scope="module")
def P(universe):
    return R94.prep_weekly_rank(universe, **C.LIVE_PREP)


def _run(P, mem, *, uncapped=False, **extra):
    led: list = []
    out = R94.backtest(P, mem, ledger=led, uncapped=uncapped, a_grade=R94.grade_a_entries(P), **{**LIVE, **extra})
    return out, pd.DataFrame(led)


def _card_stop(s, i, lo, hi):
    c = float(s["c"][i - 1])
    entry = c if lo < c < hi else (lo + hi) / 2.0
    return max(lo, entry * (1.0 - C.LIVE_DISCIPLINE["max_risk_pct"]))


# --------------------------------------------------------------------------- off == byte-identical
def test_off_is_byte_identical(P, universe):
    mem = _all_members(universe)
    for uc in (False, True):
        o1, l1 = _run(P, mem, uncapped=uc)
        o2, l2 = _run(P, mem, uncapped=uc, no_fill_at_or_below_stop=False)
        assert len(l1) > 0
        pd.testing.assert_frame_equal(l1, l2)
        pd.testing.assert_series_equal(o1["curve"], o2["curve"])


# --------------------------------------------------------------------------- the J&K Bank case
def _jk_bank_like(P, led):
    """Doctor ONE fill of the synthetic book into the J&K Bank geometry: band low 3% under the card stop, and the
    fill session opening between them (above the band low, at or below the card stop)."""
    P2 = copy.deepcopy(P)
    for r in led.itertuples():
        s = P2[r.tkr]
        i = int(pd.DatetimeIndex(s["dates"]).normalize().searchsorted(pd.Timestamp(r.entry_date).normalize()))
        if i not in s["entry_win"]:
            continue                                      # want a fill on the window's first session
        days, lo, hi, rk, sma, org = s["entry_win"][i]
        c = float(s["c"][i - 1])
        if not lo < c < hi:
            continue
        card_stop = c * 0.90
        new_lo = card_stop * 0.97                         # J&K Bank: 145.25 vs 149.75, the low ~3% under the stop
        s["entry_win"][i] = (days, new_lo, hi, rk, sma, org)
        opn = (new_lo + card_stop) / 2.0                  # strictly inside the band, below the card stop
        s["o"] = s["o"].copy() if hasattr(s["o"], "copy") else list(s["o"])
        s["o"][i] = opn
        return P2, r.tkr, i, opn, card_stop, new_lo
    pytest.skip("no first-session fill to doctor in the synthetic fixture")


def test_a_jk_bank_like_card_is_not_filled_at_or_below_its_stop(P, universe):
    mem = _all_members(universe)
    _, led = _run(P, mem, uncapped=True)
    P2, t, i, opn, card_stop, lo = _jk_bank_like(P, led)
    assert lo < opn <= card_stop
    day = pd.Timestamp(P2[t]["dates"][i]).normalize()
    assert _card_stop(P2[t], i, lo, P2[t]["entry_win"][i][2]) == pytest.approx(card_stop)

    _, off = _run(P2, mem, uncapped=True)
    hit = off[(off.tkr == t) & (pd.to_datetime(off.entry_date).dt.normalize() == day)]
    assert len(hit) == 1, "guard OFF: the engine fills the open below the card stop (the defect)"
    assert float(hit.stop0.iloc[0]) < float(hit.entry.iloc[0]) <= card_stop + 1e-6, (
        "guard OFF: the engine re-derives a LOWER stop from the fill instead of the card's")

    _, on = _run(P2, mem, uncapped=True, no_fill_at_or_below_stop=True)
    assert on[(on.tkr == t) & (pd.to_datetime(on.entry_date).dt.normalize() == day)].empty, (
        "guard ON: Not filled: open at or below stop")
    # nothing else in the uncapped book moves except this window's own (possible) later fill
    k = lambda d: set(zip(d.tkr, pd.to_datetime(d.entry_date).dt.normalize()))
    diff = (k(off) ^ k(on))
    assert all(tt == t for tt, _ in diff)


def test_an_open_just_above_the_card_stop_still_fills(P, universe):
    mem = _all_members(universe)
    _, led = _run(P, mem, uncapped=True)
    P2, t, i, _, card_stop, _ = _jk_bank_like(P, led)
    P2[t]["o"][i] = card_stop * 1.001
    day = pd.Timestamp(P2[t]["dates"][i]).normalize()
    _, on = _run(P2, mem, uncapped=True, no_fill_at_or_below_stop=True)
    assert len(on[(on.tkr == t) & (pd.to_datetime(on.entry_date).dt.normalize() == day)]) == 1


# --------------------------------------------------------------------------- the record's reason
def test_the_record_names_the_refusal():
    card = {"entry_low": 145.25, "entry_high": 175.0, "entry": 166.39, "stop": 149.75, "ext_pct_over_sma44": 5.0}
    opens = [("2026-12-07", 147.0), ("2026-12-08", 149.75)]
    r = IC.classify_not_filled(card, opens, "2026-12-07", "2026-12-11")
    assert r == "open_at_or_below_stop"
    assert IC._detail(r, card, [], "2026-12-07") == "Not filled: open at or below stop"
    # an in-band open above the stop that still did not fill is not blamed on this guard
    assert IC.classify_not_filled(card, [("2026-12-07", 150.5)], "2026-12-07", "2026-12-11") == "guard_refused"


def test_every_historical_live_fill_is_above_its_card_stop():
    """The committed live record: no fill has ever been at or below its card stop (measured 0 of 39 on
    2026-11-27, diagnostics/research/2026-12_fill_vs_stop). So the guard refuses none of them, and the rebuilt
    record is unchanged."""
    rows = json.loads((FROZEN / "results" / "issued_calls.json").read_text(encoding="utf-8"))["rows"]
    filled = [r for r in rows if r["state"] in ("FILLED", "EXITED")]
    assert filled
    bad = [r["id"] for r in filled if r.get("stop") is not None and float(r["fill_price"]) <= float(r["stop"])]
    assert bad == []


def test_the_cron_runs_every_book_with_the_guard():
    assert C.LIVE_FILL_GUARD == {"no_fill_at_or_below_stop": True}
    src = (ROOT / "scripts" / "run_bhanushali_cron.py").read_text(encoding="utf-8")
    n_calls = src.count("R94.backtest(")
    assert n_calls >= 5 and src.count("**LIVE_FILL_GUARD") == n_calls


# --------------------------------------------------------------------------- real data (local only)
def test_real_uncapped_diff_is_the_refused_fills_only():
    """The live-config uncapped book, 2019-01-01..2024-06-28 (cut universe): the guard removes exactly the fills
    counted at or below the stop by the fill-vs-stop measurement, and adds only later fills of those same windows."""
    try:
        from nq.lab import runs as L
        from nq.data.membership import load_membership
        R94_, live, load_dem, corrected = L._engine()
        cut = L.cut_universe(corrected())
    except Exception as exc:  # noqa: BLE001 - no local data (CI)
        pytest.skip(f"corrected universe not available: {exc!r}")
    exp = ROOT / "diagnostics" / "research" / "2026-12_fill_vs_stop" / "uncapped_g1_diff.json"
    if not exp.exists():
        pytest.skip("measurement artifact not on this branch")
    want = json.loads(exp.read_text(encoding="utf-8"))["2019_24"]
    Pr = R94_.prep_weekly_rank(cut, **live["LIVE_PREP"])
    as_of = max(pd.Timestamp(s["dates"][-1]) for s in Pr.values())
    ev = R94_.build_demerger_events(cut, load_dem(), **{**live["LIVE_PREP"], "as_of": as_of})
    kw = {**L.engine_kwargs({}), "start": "2019-01-01", "uncapped": True}
    kw.pop("no_fill_at_or_below_stop", None)
    mem = load_membership()
    a = R94_.grade_a_entries(Pr)
    l0, l1 = [], []
    R94_.backtest(Pr, mem, ledger=l0, a_grade=a, demerger_events=ev, **kw)
    R94_.backtest(Pr, mem, ledger=l1, a_grade=a, demerger_events=ev, **kw, no_fill_at_or_below_stop=True)
    k = lambda L_: {f"{r['tkr']}:{pd.Timestamp(r['entry_date']).date()}" for r in L_}
    assert sorted(k(l0) - k(l1)) == sorted(x["trade"] for x in want["removed"])
    assert sorted(k(l1) - k(l0)) == sorted(x["trade"] for x in want["added_later_in_window"])
