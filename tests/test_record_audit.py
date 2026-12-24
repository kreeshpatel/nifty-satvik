"""The record audit (owner, 2026-12-24) reports on the live record and can never change a file or turn main red."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import live_read_guard as G  # noqa: E402
import record_audit as A  # noqa: E402

WF = ROOT / ".github" / "workflows" / "record-audit.yml"


def test_the_job_is_read_only_and_has_no_commit_or_push():
    wf = WF.read_text(encoding="utf-8")
    perms = re.search(r"^permissions:\n((?:  .*\n)+)", wf, re.M).group(1)
    assert perms.strip() == "contents: read"
    for bad in ("git commit", "git push", "git add", "contents: write", "issues: write", "continue-on-error: false"):
        assert bad not in wf


def test_it_follows_every_workflow_that_commits_to_main():
    listed = set(re.findall(r'"([^"]+)"', re.search(r"workflows: \[(.*?)\]", WF.read_text(), re.S).group(1)))
    committing = set()
    for f in (ROOT / ".github" / "workflows").glob("*.yml"):
        text = f.read_text(encoding="utf-8")
        # pushes to main: `git push origin main`, `... HEAD:main`, or a bare `git push` from the main checkout. A push
        # to a named branch (research-scout, ca-confirm-event) is not a commit to main.
        if "git commit -m" in text and re.search(r"git push(?: origin (?:HEAD:)?main)?(?=\s*(?:&&|\n|$))", text):
            committing.add(re.search(r"^name:\s*(\S+)", text, re.M).group(1))
    assert committing - listed == set(), f"bot workflows the audit does not follow: {committing - listed}"
    names = {re.search(r"^name:\s*(\S+)", f.read_text(encoding="utf-8"), re.M).group(1)
             for f in (ROOT / ".github" / "workflows").glob("*.yml")}
    assert listed <= names, f"the audit follows workflows that do not exist: {listed - names}"


def test_it_runs_every_test_that_reads_the_frozen_copy():
    files = A.audit_files()
    for f in ("tests/test_issued_calls.py", "tests/test_buy_band_display.py", "tests/test_wiring_map.py"):
        assert f in files
    assert "tests/test_record_audit.py" not in files


def test_the_summary_is_green_only_when_everything_passed_and_nothing_changed():
    ok = A.summarise("10 passed in 1s\n", 0, "", ["a"])
    bad = A.summarise("FAILED tests/test_x.py::t - x\n1 failed, 9 passed in 1s\n", 1, "", ["a"])
    dirty = A.summarise("10 passed in 1s\n", 0, " M results/x.json", ["a"])
    assert "GREEN" in ok and "AMBER" in bad and "`tests/test_x.py::t`" in bad and "must not" in dirty
    assert "COULD NOT RUN" in A.summarise("", 4, "", ["a"]) and "COULD NOT RUN" in A.summarise("", -1, "", ["a"])


def test_every_step_is_continue_on_error_and_the_audit_has_a_time_limit():
    wf = WF.read_text(encoding="utf-8")
    steps = re.split(r"\n      - ", wf.split("steps:", 1)[1])[1:]
    assert steps and all("continue-on-error: true" in st for st in steps)
    assert re.search(r"timeout-minutes: (\d+)\n\s+run: python scripts/record_audit.py", wf)
    assert A.PYTEST_TIMEOUT_S < 15 * 60


def test_audit_mode_points_the_frozen_copy_at_the_live_tree():
    code = ("import sys; sys.path.insert(0, 'tests'); import frozen, live_read_guard as G; "
            "print(frozen.FROZEN == frozen.ROOT, frozen.RECORD_AUDIT, len(G.BOT))")
    env = {**os.environ, "NQ_RECORD_AUDIT": "1"}
    env.pop("NQ_LIVE_READ_LOG", None)
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    assert out.stdout.split() == ["True", "True", "0"]


def test_the_sealed_log_is_refused_before_any_open_in_both_modes():
    """Checks the refusal by calling the hook with the path, so the test itself never opens the file."""
    import guard_protected_paths as GP
    assert G._SEALED == os.path.normpath(str(ROOT / GP.JUDGE_LOG))
    with pytest.raises(PermissionError):
        G._seal_hook("open", (G._SEALED, "r", 0))
    G._seal_hook("open", (str(ROOT / "README.md"), "r", 0))          # anything else is untouched


def test_the_audit_never_fails_its_job():
    src = (ROOT / "scripts" / "record_audit.py").read_text(encoding="utf-8")
    assert src.rstrip().endswith("sys.exit(0)") and "return 0" in src
