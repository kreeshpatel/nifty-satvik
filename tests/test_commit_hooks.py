"""The commit hooks must actually run, and a skipped one must still be caught.

Until 2026-12-17 the two files in `.githooks/` were stored mode 100644 and a fresh clone left
`core.hooksPath` unset, so every cloud-session commit skipped both the commit-msg guard and the
pre-commit map regeneration with nothing but a git hint. Three controls close that, and each is
asserted here:

1. the hooks are executable in the git index (read from the index, not the disk, so a checkout
   with core.fileMode=false cannot fake a pass or a failure);
2. the SessionStart brief sets `core.hooksPath` when it is unset, leaves a deliberate setting
   alone, and never fails;
3. `scripts/check_hooks_ci.py` refuses what the commit-msg hook refuses.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
BRIEF = ROOT / "scripts" / "session_brief.py"
HOOKS = (".githooks/pre-commit", ".githooks/commit-msg")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          check=True).stdout


@pytest.mark.parametrize("hook", HOOKS)
def test_hook_is_executable_in_the_index(hook: str):
    mode = _git(ROOT, "ls-files", "-s", "--", hook).split()[0]
    assert mode == "100755", (
        f"{hook} is stored as {mode}; git silently skips a non-executable hook. Fix with\n"
        f"    git update-index --chmod=+x {hook}")


def _brief_in(repo: Path) -> str:
    (repo / "scripts").mkdir()
    shutil.copy(BRIEF, repo / "scripts" / "session_brief.py")
    proc = subprocess.run([sys.executable, str(repo / "scripts" / "session_brief.py")],
                          input="{}", capture_output=True, text=True, timeout=60, check=False)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]


def _hooks_path(repo: Path) -> str:
    return subprocess.run(["git", "config", "--get", "core.hooksPath"], cwd=repo,
                          capture_output=True, text=True, check=False).stdout.strip()


def test_brief_sets_hooks_path_in_a_fresh_clone(tmp_path: Path):
    _git(tmp_path, "init", "-q")
    (tmp_path / ".githooks").mkdir()
    ctx = _brief_in(tmp_path)
    assert _hooks_path(tmp_path) == ".githooks"
    assert "core.hooksPath set to .githooks" in ctx


def test_brief_leaves_a_deliberate_setting_alone(tmp_path: Path):
    _git(tmp_path, "init", "-q")
    (tmp_path / ".githooks").mkdir()
    _git(tmp_path, "config", "core.hooksPath", "my-hooks")
    ctx = _brief_in(tmp_path)
    assert _hooks_path(tmp_path) == "my-hooks"
    assert "already set (my-hooks)" in ctx


def test_brief_survives_a_directory_that_is_not_a_repo(tmp_path: Path):
    (tmp_path / ".githooks").mkdir()
    ctx = _brief_in(tmp_path)  # asserts exit 0 and valid JSON
    assert "Commit hooks:" in ctx


def _commit(repo: Path, path: str, message: str) -> str:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(message, encoding="utf-8")
    _git(repo, "add", "--", path)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
         "core.hooksPath=/dev/null", "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD").strip()


def test_ci_mirror_refuses_what_the_commit_msg_hook_refuses(tmp_path: Path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_hooks_ci as C

    _git(tmp_path, "init", "-q")
    base = _commit(tmp_path, "README.md", "init")
    _commit(tmp_path, "docs/note.md", "docs: harmless")
    bad = _commit(tmp_path, "models/bhanushali_weekly/config.json", "tweak the live config")
    _commit(tmp_path, "models/bhanushali_weekly/x.json", "prod-fix(card): declared fix")
    _commit(tmp_path, "models/bhanushali_weekly/y.json", "chore: stated override\n\nNQ_GOVERNANCE_OVERRIDE=1")
    quoted = _commit(tmp_path, "models/bhanushali_weekly/z.json", "chore: never use NQ_GOVERNANCE_OVERRIDE=1 here")
    head = _git(tmp_path, "rev-parse", "HEAD").strip()

    monkeypatch.setattr(C, "ROOT", tmp_path)
    failures = C.commit_msg_failures(base, head)
    assert [f[7:17] for f in failures] == [bad[:10], quoted[:10]], failures


def test_ci_mirror_checks_conflict_resolutions_in_merges(tmp_path: Path, monkeypatch):
    """Merging main into a branch must not re-check main, but an edit made IN the merge must be."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_hooks_ci as C

    _git(tmp_path, "init", "-q", "-b", "main")
    base = _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: base")
    _git(tmp_path, "checkout", "-q", "-b", "side")
    _commit(tmp_path, "docs/a.md", "docs: side")
    _git(tmp_path, "checkout", "-q", "main")
    _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: main change")
    _git(tmp_path, "checkout", "-q", "side")
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    _git(tmp_path, *ident, "merge", "-q", "--no-edit", "main")
    clean = _git(tmp_path, "rev-parse", "HEAD").strip()
    monkeypatch.setattr(C, "ROOT", tmp_path)
    assert C.commit_msg_failures(base, clean) == []  # main's prod-fix commit is out of range for the merge

    _git(tmp_path, "checkout", "-q", "main")
    _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: main again")
    _git(tmp_path, "checkout", "-q", "side")
    _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: side edit")
    subprocess.run(["git", *ident, "merge", "-q", "main"], cwd=tmp_path, capture_output=True, check=False)
    (tmp_path / "models/bhanushali_weekly/config.json").write_text("resolved by hand", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, *ident, "commit", "-q", "-m", "Merge main")
    merge = _git(tmp_path, "rev-parse", "HEAD").strip()
    failures = C.commit_msg_failures(clean, merge)
    assert [f[7:17] for f in failures] == [merge[:10]], failures


def test_ci_runs_the_mirror_on_pull_requests():
    wf = (ROOT / ".github" / "workflows" / "commit-hooks.yml").read_text(encoding="utf-8")
    assert "scripts/check_hooks_ci.py" in wf and "pull_request:" in wf
    assert "paths-ignore" not in wf and "paths:" not in wf, "the mirror must run on results-only PRs too"


@pytest.mark.parametrize("op", ["delete", "rename_out", "rename_in"])
def test_deletes_and_renames_on_live_paths_are_refused(tmp_path: Path, monkeypatch, op: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    import check_hooks_ci as C

    _git(tmp_path, "init", "-q")
    _commit(tmp_path, "docs/elsewhere.md", "x" * 200)
    base = _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: seed " + "y" * 200)
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "core.hooksPath=/dev/null"]
    live, outside = "models/bhanushali_weekly/config.json", "archive/config.json"
    if op == "delete":
        _git(tmp_path, "rm", "-q", live)
    elif op == "rename_out":
        (tmp_path / "archive").mkdir()
        _git(tmp_path, "mv", live, outside)
    else:
        _git(tmp_path, "mv", "docs/elsewhere.md", "models/bhanushali_weekly/elsewhere.md")
    _git(tmp_path, *ident, "commit", "-q", "-m", f"chore: {op}")
    head = _git(tmp_path, "rev-parse", "HEAD").strip()
    monkeypatch.setattr(C, "ROOT", tmp_path)
    assert len(C.commit_msg_failures(base, head)) == 1


def test_local_hook_sees_staged_deletions(tmp_path: Path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import guard_production_commit as G

    _git(tmp_path, "init", "-q")
    _commit(tmp_path, "models/bhanushali_weekly/config.json", "prod-fix: seed")
    _git(tmp_path, "rm", "-q", "models/bhanushali_weekly/config.json")
    monkeypatch.chdir(tmp_path)
    assert G.staged_files() == ["models/bhanushali_weekly/config.json"]
    assert G.check("chore: tidy", G.staged_files()) is not None
