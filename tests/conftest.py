"""Suite-wide invariant: running the tests must not modify `results/`.

`results/` holds committed cron output — the published envelope, the paper book, the hash-chained
forward wall, the sealed judge log. A test that writes there leaves the working tree dirty, and a
dirty tree is one `git add -A` away from committing a test artifact as if it were Saturday's cron
run. That is not hypothetical: `test_swing_grading_gate` ran the real
`scripts/bhanushali_review_scorecard.py` as a subprocess with `cwd=ROOT`, regenerating the committed
`results/weekly_review_scorecard.json` on every single suite run.

Tests that need the scorecard, the book, or the wall should point `RESULTS_DIR` at `tmp_path` — the
pattern already used by the `results_dir` fixture in `tests/test_swing_grading_gate.py`.

METADATA ONLY, deliberately. This stats size and mtime; it never opens a file. `results/judge_log.jsonl`
is SEALED until the first review read (`scripts/guard_protected_paths.py`), so a content hash here
would itself break the law this suite exists to protect. Size and mtime detect a write without
reading a verdict.

Consequence of the metadata choice, stated rather than hidden: a rewrite that preserves both size and
mtime is invisible to this check. Nothing in this repo does that, and the alternative reads a sealed
file, so the trade is taken knowingly.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

# Directories under results/ that legitimately churn are still watched — nothing in the suite should
# touch any of it. Listed here only so a future exemption has an obvious home and must be argued.
EXEMPT: set[str] = set()


def _snapshot() -> dict[str, tuple[int, int]]:
    """{relative path -> (size, mtime_ns)} for every file under results/. Never opens a file."""
    if not RESULTS.is_dir():
        return {}
    out: dict[str, tuple[int, int]] = {}
    for p in RESULTS.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(RESULTS).as_posix()
        if any(rel.startswith(e) for e in EXEMPT):
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        out[rel] = (st.st_size, st.st_mtime_ns)
    return out


@pytest.fixture(scope="session", autouse=True)
def results_dir_is_read_only():
    before = _snapshot()
    yield
    after = _snapshot()

    changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
    created = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    if not (changed or created or removed):
        return

    lines = ["the test suite modified results/, which holds committed cron output:"]
    for label, items in (("modified", changed), ("created", created), ("deleted", removed)):
        if items:
            lines.append(f"  {label}: " + ", ".join(items[:12])
                         + (f" (+{len(items) - 12} more)" if len(items) > 12 else ""))
    lines.append("Point the code under test at tmp_path instead — see the `results_dir` fixture in "
                 "tests/test_swing_grading_gate.py. Restore the tree with `git checkout -- results/`.")
    pytest.fail("\n".join(lines), pytrace=False)


# ---- No test reads a file a scheduled bot rewrites (owner, 2026-12-21) -------------------------------------------
# See tests/live_read_guard.py. A bot commit must never be able to turn main red: tests read dated frozen copies
# under tests/fixtures/, never the live file.
import sys as _sys  # noqa: E402

_sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_read_guard as _LRG  # noqa: E402


import os as _os  # noqa: E402
import tempfile as _tempfile  # noqa: E402

_CHILD_LOG = Path(_tempfile.mkstemp(prefix="nq_live_reads_", suffix=".log")[1])
_os.environ["NQ_LIVE_READ_LOG"] = str(_CHILD_LOG)
_os.environ["PYTHONPATH"] = _os.pathsep.join(
    [str(Path(__file__).resolve().parent / "_subprocess_guard"), *filter(None, [_os.environ.get("PYTHONPATH")])])


def _child_reads() -> set[str]:
    try:
        lines = _CHILD_LOG.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()
    _CHILD_LOG.write_text("", encoding="utf-8")
    return {ln if _os.environ.get("NQ_LIVE_READ_REPORT") else ln.split("  <- ")[0] for ln in lines if ln.strip()}


@pytest.fixture(autouse=True)
def no_live_bot_file_reads(request):
    _child_reads()                                        # drop anything logged between tests
    _LRG._state["test"] = request.node.nodeid
    yield
    _LRG._state["test"] = "between tests"
    kids = _child_reads()
    if kids:
        _LRG._state["reads"].setdefault(request.node.nodeid, set()).update(kids)
    paths = _LRG.report_or_fail(request.node.nodeid)
    if paths:
        pytest.fail("this test read file(s) a scheduled bot rewrites: " + ", ".join(paths)
                    + ". Read a dated copy under tests/fixtures/ instead (tests/live_read_guard.py).", pytrace=False)


@pytest.fixture(scope="session", autouse=True)
def frozen_copies_are_never_written():
    """The dated frozen copies under tests/fixtures are evidence for the tests: a test that writes there fails the run."""
    from frozen import FROZEN, RECORD_AUDIT
    if RECORD_AUDIT:                      # FROZEN is the live tree here; the runner is read-only and throwaway
        yield
        return

    def snap():
        return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in FROZEN.rglob("*") if p.is_file()}
    before = snap()
    yield
    after = snap()
    changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
    assert not changed, f"tests wrote into the frozen copies: {changed[:5]}"


def pytest_sessionfinish(session, exitstatus):
    for where in ("collection", "between tests"):
        paths = _LRG.report_or_fail(where)
        if paths:
            print(f"\nlive_read_guard: reads at {where} of bot-written file(s): {', '.join(paths)}")
            session.exitstatus = 1
