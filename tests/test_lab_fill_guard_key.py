"""The lab's fill-guard version key (owner 2026-12-03): the guard joins the lab under a NEW config key, and every result
committed before it keeps its old key, so it reproduces and is never overwritten.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import run_bhanushali_cron as C  # noqa: E402
from nq.lab import runs as L  # noqa: E402

# config_hash values measured on main at fd9d61d+03734a4, before this key existed
OLD_DEFAULT = "4009e76e4bc48dd7ce04c012e765a29ebf074ac075c1017e6ea3088393ce8e8a"
OLD_UNCAPPED_2019 = "837c4624503ec8fa04825bfef1052b7c98b9bb3561772359c9574389193ec143"


def test_the_pre_guard_book_keeps_its_old_key():
    assert L.config_hash(L.PRE_GUARD) == OLD_DEFAULT
    assert L.config_hash({**L.PRE_GUARD, "start": "2019-01-01", "uncapped": True}) == OLD_UNCAPPED_2019


def test_the_live_book_is_a_new_key():
    assert L.DEFAULT_CONFIG["fill_guard"] == "guard_v1"
    assert L.config_hash({}) != OLD_DEFAULT
    assert L.config_hash({"fill_guard": "guard_v1"}) == L.config_hash({})


def test_engine_kwargs_carry_the_guard_only_under_guard_v1():
    assert L.engine_kwargs({})["no_fill_at_or_below_stop"] is True
    assert "no_fill_at_or_below_stop" not in L.engine_kwargs(L.PRE_GUARD)
    assert {k: v for k, v in L.engine_kwargs({}).items() if k != "no_fill_at_or_below_stop"} == L.engine_kwargs(L.PRE_GUARD)
    assert C.LIVE_FILL_GUARD == L.FILL_GUARDS["guard_v1"]


def test_an_unknown_guard_version_is_refused():
    with pytest.raises(ValueError):
        L.normalize_config({"fill_guard": "guard_v2"})


def test_replay_never_writes_to_the_old_key(tmp_path, monkeypatch):
    """A guarded replay caches under its own file; a pre-existing pre-guard cache file is read, never rewritten."""
    import pandas as pd
    old = tmp_path / f"{OLD_DEFAULT}.pkl"
    pd.to_pickle({"sharpe": 1.0, "marker": "pre-guard"}, old)
    before = old.read_bytes()
    res = L.replay(L.PRE_GUARD, cache_dir=tmp_path, runs_path=tmp_path / "runs.jsonl")
    assert res["marker"] == "pre-guard" and res["cached"] is True
    assert old.read_bytes() == before
    assert not (tmp_path / f"{L.config_hash({})}.pkl").exists()
