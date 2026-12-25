"""No test may read a file that a scheduled bot rewrites (owner, 2026-12-21).

Why: on 2026-12-21 main's tests went red with no code change. A test pinned J&KBANK's state in the live
`results/issued_calls.json`, and the Saturday bot moved the call on. A bot commit must never be able to
turn main red, so tests read frozen copies under `tests/fixtures/` (each dated), never the live file.

How: a Python audit hook sees every `open()` in the test process. When a test opens a path that a
workflow commits (the `git add` / need / opt lists parsed by `test_workflow_output_paths.declared_add_paths`),
the test fails at teardown and names the path. Reads during collection are charged to the module.

Child Python processes are covered too: conftest puts tests/_subprocess_guard first on PYTHONPATH, whose
sitecustomize installs the same check in the child and logs to NQ_LIVE_READ_LOG; the parent charges those reads to
the running test. Limit, stated rather than hidden: a child started with a replaced environment (env=... without
PYTHONPATH) or a non-Python child is not seen.

Report mode: `NQ_LIVE_READ_REPORT=<file>` appends one JSON line per offending read instead of failing.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow_output_paths as W  # noqa: E402


def bot_written_paths() -> tuple[str, ...]:
    """Absolute paths (files or directories) that a scheduled workflow commits."""
    out = set()
    for paths in W.declared_add_paths().values():
        for p in paths:
            p = p.strip().rstrip("/")
            if "/" in p:                                    # a bare token ("fi") is a parse artifact, not a path
                out.add(os.path.normpath(str(ROOT / p)))
    return tuple(sorted(out))


BOT = () if os.environ.get("NQ_RECORD_AUDIT") else bot_written_paths()     # the record audit reads live files on purpose
_ROOT_S = str(ROOT) + os.sep
_FIXTURES = str(ROOT / "tests" / "fixtures") + os.sep
_state = {"test": "collection", "reads": {}}


def is_bot_path(path) -> bool:
    if isinstance(path, int):
        return False
    try:
        s = os.fsdecode(path)
    except TypeError:
        return False
    s = os.path.normpath(os.path.abspath(s))
    if not s.startswith(_ROOT_S) or s.startswith(_FIXTURES):
        return False
    return any(s == b or s.startswith(b + os.sep) for b in BOT)


def _hook(event, args):
    if event == "open" and args and is_bot_path(args[0]):
        mode = args[1] if len(args) > 1 else "r"
        if mode is None or "r" in str(mode) or str(mode) == "":
            rel = os.path.relpath(os.path.abspath(os.fsdecode(args[0])), ROOT)
            if os.environ.get("NQ_LIVE_READ_REPORT"):           # report mode: name the repo line that opened it
                f = sys._getframe(1)
                while f and not (f.f_code.co_filename.startswith(_ROOT_S)
                                 and not f.f_code.co_filename.endswith("live_read_guard.py")):
                    f = f.f_back
                if f:
                    rel += f"  <- {os.path.relpath(f.f_code.co_filename, ROOT)}:{f.f_lineno}"
            _state["reads"].setdefault(_state["test"], set()).add(rel)


if not os.environ.get("NQ_LIVE_READ_CHILD"):
    sys.addaudithook(_hook)


# The sealed judge log is never opened by a test, in either mode: the open is refused BEFORE it happens (a failed test,
# not a read). Its path comes from the guard's own constant, so no test file spells it.
def _sealed_path() -> str:
    sys.path.insert(0, str(ROOT / "scripts"))
    import guard_protected_paths as GP
    return os.path.normpath(str(ROOT / GP.JUDGE_LOG))


_SEALED = _sealed_path()


def _seal_hook(event, args):
    if event == "open" and args and not isinstance(args[0], int):
        try:
            p = os.path.normpath(os.path.abspath(os.fsdecode(args[0])))
        except TypeError:
            return
        if p == _SEALED:
            raise PermissionError("the sealed judge log is never opened by a test (tests/live_read_guard.py)")


sys.addaudithook(_seal_hook)          # parent and child alike


def report_or_fail(nodeid: str) -> list[str]:
    """Paths this test read from the bot-written set; in report mode they are logged instead."""
    paths = sorted(_state["reads"].pop(nodeid, set()))
    if paths and os.environ.get("NQ_LIVE_READ_REPORT"):
        with open(os.environ["NQ_LIVE_READ_REPORT"], "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"test": nodeid, "paths": paths}) + "\n")
        return []
    return paths
