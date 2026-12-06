"""Circuit-lock setting (IDEA-33, owner 2026-12-06): OFF by default for existing engines, ON-able for new ones."""
import inspect
import sys
from pathlib import Path

import pandas as pd

from nq.engine import circuit_lock as CL
from nq.engine import rebalance_book as RB

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


def test_lock_definition():
    assert CL.lock_kind(80, 80, 80, 100) == "lower"
    assert CL.lock_kind(105, 105, 105, 100) == "upper"
    assert CL.lock_kind(80, 79, 80, 100) is None          # traded a range: not locked
    assert CL.lock_kind(93, 93, 93, 100) is None          # flat at -7%: no band


def test_existing_engines_default_off():
    assert RB.RebalanceConfig().lock is None
    import run_bhanushali_weekly_rank as R94
    assert inspect.signature(R94.backtest).parameters["lock_exit"].default is None


def test_hooks():
    d = pd.Timestamp("2020-03-23")
    locks = {("ABC", d, "lower"), ("XYZ", d, "upper")}
    assert CL.ExitDefer(locks)("ABC", d, "full", "stop") and not CL.ExitDefer(locks)("ABC", d + pd.Timedelta(days=1))
    assert CL.EntryRefusal(locks).reason("XYZ", d) == "upper lock" and CL.EntryRefusal(locks).reason("ABC", d) is None
    rl = CL.RebalanceLock(locks)
    assert rl("ABC", d, -10) and not rl("ABC", d, +10) and rl("XYZ", d, +5)


def test_lock_table_from_bhavcopy():
    b = pd.DataFrame({"symbol": ["A", "B"], "date": ["2020-03-23"] * 2, "high": [90, 50], "low": [90, 48],
                      "close": [90, 49], "prev_close": [100, 50]})
    assert CL.lock_table(b) == {("A", pd.Timestamp("2020-03-23"), "lower")}
