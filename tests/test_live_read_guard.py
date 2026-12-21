"""The guard that keeps tests off bot-written files must itself work (owner, 2026-12-21).

`tests/live_read_guard.py` and the autouse fixture in `tests/conftest.py` fail any test that opens a file a
scheduled workflow commits. If the hook silently stopped firing (a refactor of the parser, a lost PYTHONPATH
entry for child processes), every test would still pass and the protection would be gone. These tests open a
canary path that a bot would write and check that the guard saw it, then clear it so they do not fail
themselves. The canary file does not exist: the audit event fires before the open is attempted, so nothing
live is read.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import live_read_guard as G

ROOT = Path(__file__).resolve().parents[1]
CANARY = ROOT / "results" / "archive" / "__live_read_guard_canary__.json"


def _try_open(path: Path) -> None:
    try:
        open(path, encoding="utf-8").close()
    except FileNotFoundError:
        pass


def test_the_bot_written_set_covers_the_files_that_broke_main():
    for rel in ("results/issued_calls.json", "results/archive"):
        assert G.is_bot_path(ROOT / rel), f"{rel} is written by a scheduled workflow but the guard does not know it"


def test_frozen_copies_and_ordinary_files_are_not_flagged():
    assert not G.is_bot_path(ROOT / "tests" / "fixtures" / "frozen_2026-12-21" / "results" / "issued_calls.json")
    assert not G.is_bot_path(ROOT / "README.md")


def test_an_in_process_read_is_caught(request):
    _try_open(CANARY)
    seen = G._state["reads"].pop(request.node.nodeid, set())
    assert any("__live_read_guard_canary__" in p for p in seen), "the audit hook did not record a bot-path open"


def test_a_child_python_read_is_caught():
    log = Path(os.environ["NQ_LIVE_READ_LOG"])
    log.write_text("", encoding="utf-8")
    code = f"try:\n    open({str(CANARY)!r})\nexcept FileNotFoundError:\n    pass\n"
    subprocess.run([sys.executable, "-c", code], check=True, cwd=ROOT)
    logged = log.read_text(encoding="utf-8")
    log.write_text("", encoding="utf-8")                 # cleared, so the guard does not fail this test
    assert "__live_read_guard_canary__" in logged, "a child Python process read a bot path and was not seen"
