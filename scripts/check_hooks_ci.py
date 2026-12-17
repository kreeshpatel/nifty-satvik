"""CI mirror of the two local commit hooks, so a skipped hook is still caught before merge.

A fresh clone has `core.hooksPath` unset, and until 2026-12-17 the files in `.githooks/` were stored
non-executable (mode 100644), so git skipped both hooks with only a hint. Every cloud-session commit
went in unchecked. `scripts/session_brief.py` now sets the hooks path at session start, and the
files are executable, but a local hook can always be skipped (another machine, a GUI client, a
missing interpreter). This script runs the same two checks on a pull request:

1. commit-msg: every commit in the range is passed to `guard_production_commit.check()` with that
   commit's own message and files, deletions and renames out of a live path included. For an
   ordinary commit the files are its own changes; for a merge they are only the files the merge
   itself edited (`git diff-tree --cc`, i.e. conflict resolutions), so merging main into a branch
   does not re-check main's own commits. A commit whose message has a line that is exactly
   `NQ_GOVERNANCE_OVERRIDE=1` is accepted, matching the hook's documented override ("say so in the
   commit message"); merely quoting the variable is not.
2. pre-commit: the two generated maps are regenerated and must be byte-identical to the committed
   copies (`docs/DEPENDENCY_MAP.md`, `docs/PRODUCT_WIRING.md`).

    python scripts/check_hooks_ci.py <base-sha> <head-sha>

Exit 0 when both pass, 1 otherwise. Pull requests only: the scheduled jobs commit their results
straight to main and never pass through a pull request, so they are out of scope by design.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from guard_production_commit import check  # noqa: E402

OVERRIDE = re.compile(r"^\s*NQ_GOVERNANCE_OVERRIDE=1\s*$", re.M)
MAPS = (
    ("scripts/gen_depgraph.py", "docs/DEPENDENCY_MAP.md"),
    ("scripts/gen_wiring_map.py", "docs/PRODUCT_WIRING.md"),
)


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                          check=True).stdout


def commit_msg_failures(base: str, head: str) -> list[str]:
    """One error string per commit in base..head that the commit-msg hook would have refused."""
    failures = []
    for sha in _git("rev-list", "--reverse", f"{base}..{head}").split():
        message = _git("log", "-1", "--format=%B", sha)
        if OVERRIDE.search(message):
            continue
        parents = _git("rev-list", "--parents", "-n", "1", sha).split()[1:]
        if len(parents) > 1:  # merge: only what the merge itself changed (conflict resolutions)
            files = _git("diff-tree", "--cc", "--no-commit-id", "--name-only", sha).split()
        else:
            files = _git("diff-tree", "--no-commit-id", "--name-only", "-r", "--no-renames",
                         "--diff-filter=ACMRD", sha).split()
        err = check(message, files)
        if err:
            failures.append(f"commit {sha[:10]}:{err}")
    return failures


def stale_maps() -> list[str]:
    """Regenerate each map; return the paths whose committed copy differs."""
    stale = []
    for gen, out in MAPS:
        subprocess.run([sys.executable, gen], cwd=ROOT, check=True, capture_output=True)
        if subprocess.run(["git", "diff", "--quiet", "--", out], cwd=ROOT).returncode != 0:
            stale.append(f"{out} is stale: run `python {gen}` and commit the result")
    return stale


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: check_hooks_ci.py <base-sha> <head-sha>", file=sys.stderr)
        return 2
    problems = commit_msg_failures(argv[1], argv[2]) + stale_maps()
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        print("\nThe local commit hooks would have refused this. Enable them once per clone with\n"
              "    git config core.hooksPath .githooks", file=sys.stderr)
        return 1
    print("commit hooks (CI mirror): commit-msg and pre-commit checks pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
