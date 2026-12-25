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


def test_the_job_writes_no_file_and_its_only_write_permission_is_issues():
    wf = WF.read_text(encoding="utf-8")
    perms = re.search(r"^permissions:\n((?:  .*\n)+)", wf, re.M).group(1)
    got = {ln.split("#")[0].strip() for ln in perms.splitlines() if ln.split("#")[0].strip()}
    assert got == {"contents: read", "issues: write"}
    for bad in ("git commit", "git push", "git add", "contents: write", "continue-on-error: false"):
        assert bad not in wf
    src = (ROOT / "scripts" / "record_audit.py").read_text(encoding="utf-8")
    assert "write_text(" not in src and "open(step" in src            # only the job summary is written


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
    assert re.search(r"timeout-minutes: (\d+)\n(?:\s+env:\n(?:\s{10}.*\n)+)?\s+run: python scripts/record_audit.py", wf)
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
    """The script may exit 1 (a crash), but only inside a continue-on-error step, so the job never fails."""
    src = (ROOT / "scripts" / "record_audit.py").read_text(encoding="utf-8")
    assert src.rstrip().endswith("sys.exit(entry(sys.argv[1:]))")
    wf = WF.read_text(encoding="utf-8")
    run_steps = [st for st in re.split(r"\n      - ", wf.split("steps:", 1)[1]) if "record_audit.py" in st]
    assert run_steps and all("continue-on-error: true" in st for st in run_steps)


class _Api:
    """A fake GitHub REST API holding issues in memory."""
    def __init__(self, issues=()):
        self.issues = {i["number"]: dict(i) for i in issues}
        self.calls = []

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method == "GET":
            return [i for i in self.issues.values() if i.get("state", "open") == "open"]
        if method == "POST" and path.endswith("/issues"):
            n = max(self.issues, default=0) + 1
            self.issues[n] = {"number": n, "state": "open", **payload}
            return {"number": n}
        if method == "PATCH":
            self.issues[int(path.rsplit("/", 1)[1])].update(payload)
        return {}


def test_a_failing_check_opens_one_issue_then_updates_it():
    api = _Api([{"number": 7, "title": "Unrelated", "body": "", "state": "open"},
                {"number": 8, "title": "x", "pull_request": {}, "state": "open"}])
    assert A.sync_issue("fail", ["tests/test_a.py::t1"], "2026-12-25", api=api) == "opened #9"
    assert api.issues[9]["title"] == "Record audit failures 2026-12-25" and "`tests/test_a.py::t1`" in api.issues[9]["body"]
    assert A.sync_issue("fail", ["tests/test_a.py::t1", "tests/test_b.py::t2"], "2026-12-26", api=api) == "updated #9"
    assert api.issues[9]["title"] == "Record audit failures 2026-12-26"
    assert len([i for i in api.issues.values() if i["title"].startswith(A.ISSUE_PREFIX)]) == 1
    assert A.open_failure_issues(api)[0]["n_failed"] == 2


def test_a_passing_audit_closes_it_and_a_run_that_did_not_finish_leaves_it():
    api = _Api([{"number": 3, "title": "Record audit failures 2026-12-24", "body": "- `t`", "state": "open"}])
    assert A.sync_issue("not_run", [], "2026-12-25", api=api).startswith("left as is") and api.calls == []
    assert A.sync_issue("pass", [], "2026-12-25", api=api) == "closed 1"
    assert api.issues[3]["state"] == "closed" and A.open_failure_issues(api) == []
    assert A.sync_issue("pass", [], "2026-12-26", api=api) == "none open"


def test_the_outcome_follows_the_pytest_result():
    ok = "\n3 passed in 1.0s\n"
    assert A.outcome(ok, 0, "") == ("pass", [])
    assert A.outcome("FAILED tests/test_a.py::t - AssertionError: 12 shares\nERROR tests/test_b.py\n1 failed, 1 error"
                     , 1, "") == ("fail", ["tests/test_a.py::t", "tests/test_b.py"])
    assert A.outcome(ok, 0, " M x")[0] == "fail"
    assert A.outcome("", 4, "")[0] == "not_run" and A.outcome("", -1, "")[0] == "not_run"


def test_the_issue_carries_test_ids_only_never_assertion_text():
    st, failed = A.outcome("FAILED tests/test_a.py::t - AssertionError: 1234 shares of ACME\n1 failed in 1s\n", 1, "")
    body = A.issue_body("2026-12-25", failed, None)
    assert "1234" not in body and "ACME" not in body and "`tests/test_a.py::t`" in body


def test_a_run_without_a_pytest_summary_did_not_finish():
    assert A.outcome("/usr/bin/python: No module named pytest\n", 1, "") == ("not_run", [])


def test_an_unfinished_audit_opens_one_issue_and_a_finished_one_closes_it():
    api = _Api([{"number": 4, "title": "Record audit failures 2026-12-24", "body": "- `t`", "state": "open"}])
    assert A.sync_unfinished("not_run", "2026-12-25", "pytest exit code 4", api=api) == "opened #5"
    assert api.issues[5]["title"] == "Record audit could not finish 2026-12-25"
    assert A.sync_unfinished("not_run", "2026-12-26", "x", api=api) == "updated #5"
    assert A.sync_unfinished("fail", "2026-12-27", api=api) == "closed 1"       # a run that FINISHED, even failing
    assert api.issues[5]["state"] == "closed" and api.issues[4]["state"] == "open"   # the failures issue untouched
    assert A.sync_unfinished("pass", "2026-12-28", api=api) == "none open"


def test_the_workflow_marks_an_audit_step_that_did_not_succeed():
    wf = WF.read_text(encoding="utf-8")
    assert "id: audit" in wf and "if: always() && steps.audit.outcome != 'success'" in wf
    assert "--mark-unfinished" in wf and A.UNFINISHED_PREFIX in wf
    import scheduler_health as SH
    assert any(j.get("unfinished_issue") == A.UNFINISHED_PREFIX for j in SH.JOBS)


def test_a_crash_in_main_fails_the_step_so_the_last_step_marks_it(monkeypatch, capsys):
    """If main() raises before it syncs the issue, the exit code is 1: the step (continue-on-error) reads
    "failure", so the workflow's last step opens the "could not finish" issue instead of the run reading healthy."""
    def boom():
        raise RuntimeError("x")
    monkeypatch.setattr(A, "main", boom)
    assert A.entry([]) == 1 and "could not run" in capsys.readouterr().out
    monkeypatch.setattr(A, "main", lambda: 0)
    assert A.entry([]) == 0
    m = re.search(r"timeout-minutes: (\d+)", WF.read_text(encoding="utf-8").split("jobs:", 1)[1])
    assert int(m.group(1)) >= 8 + 15 + 3
