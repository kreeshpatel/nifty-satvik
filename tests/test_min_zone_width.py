"""C2 (owner 2026-12-08): the printed buy zone is at least 0.5 x weekly ATR13 wide, widened downward. Display only (the
record's byte-identity with the guidance on and off is tested in test_dip_only_card.py)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
import run_bhanushali_cron as C  # noqa: E402


def _g(lo, hi, nc=None):
    return {"buy_zone_low": lo, "buy_zone_high": hi, "no_chase_above": nc or round(lo * 1.03, 2)}


def test_iifl_thin_zone_is_widened_downward_to_half_an_atr():
    g = C._min_zone_guidance(_g(629.75, 631.45), 629.75, 566.77, 539.28, 58.505)
    assert g["buy_zone_low"] == pytest.approx(631.45 - 0.5 * 58.505, abs=0.01)
    assert "buy_zone_high" not in g, "never widened upward"


def test_a_zone_already_wide_enough_is_untouched():
    assert C._min_zone_guidance(_g(100.0, 103.0), 100.0, 90.0, 95.0, 5.0) == {}


def test_the_zone_never_reaches_the_stop():
    assert C._min_zone_guidance(_g(100.0, 101.0), 100.0, 98.0, 95.0, 20.0)["buy_zone_low"] == 98.01


def test_the_zone_and_the_chase_line_never_pass_the_no_chase_price():
    """MCX 2026-08-14: zone top 3,023.70 against a no-chase price of 2,992.55."""
    g = C._min_zone_guidance(_g(2961.0, 3023.7, 3049.83), 2961.0, 2664.9, 2992.55 / 1.2, 221.3959)
    assert (g["buy_zone_high"], g["no_chase_above"]) == (pytest.approx(2992.55, abs=0.01),) * 2
    assert g["buy_zone_low"] == pytest.approx(2992.55 - 0.5 * 221.3959, abs=0.02)


def test_no_atr_or_a_card_c1_handles_changes_nothing():
    assert C._min_zone_guidance(_g(100.0, 100.5), 100.0, 90.0, 95.0, None) == {}
    assert C._min_zone_guidance(_g(1309.0, 1309.2), 1309.0, 1178.1, 1047.7, 110.0) == {}
