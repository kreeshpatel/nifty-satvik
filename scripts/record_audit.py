"""Record audit: run the record-consistency tests against the LIVE files, and report only (owner, 2026-12-24).

Since #319 the main test job reads dated frozen copies of the files the scheduled bots rewrite, so a bot commit can
no longer turn main red. The cost was that nothing checked the live record any more. This puts that check back
without the power to turn anything red:

- It runs every test file that reads the frozen copy (`from frozen import ...`), plus the wiring-map test, with
  NQ_RECORD_AUDIT=1. That makes `tests/frozen.py` point at the live tree and stands the bot-read guard aside. The
  sealed judge log stays refused in this mode too.
- It writes a report to the job summary and to stdout. It writes no file in the repository, checks that with
  `git status`, and says so if something did change.
- It always exits 0. The workflow runs it with read-only repository permissions and has no commit step.

    python scripts/record_audit.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRA = ("tests/test_wiring_map.py",)
PYTEST_TIMEOUT_S = 840          # under the step's 15-minute limit: a hang is reported, never a red run
sys.path.insert(0, str(ROOT / "scripts"))
import guard_protected_paths as GP  # noqa: E402
SEALED = ROOT / GP.JUDGE_LOG


def audit_files(root: Path = ROOT) -> list[str]:
    """Every test file that reads the frozen copy, plus the wiring-map test, as repo-relative paths, sorted."""
    out = set(EXTRA)
    for f in (root / "tests").glob("test_*.py"):
        if re.search(r"^\s*from frozen import|^\s*import frozen\b", f.read_text(encoding="utf-8"), re.M):
            out.add(f.relative_to(root).as_posix())
    return sorted(out)


def summarise(stdout: str, rc: int, dirty: str, files: list[str]) -> str:
    failed = re.findall(r"^FAILED (\S+)", stdout, re.M)
    errors = re.findall(r"^ERROR (\S+)", stdout, re.M)
    tail = next((ln for ln in reversed(stdout.splitlines()) if re.search(r"\d+ (passed|failed)", ln)), "no summary line")
    if rc == 0 and not dirty:
        head = "GREEN: the live record passes every consistency check"
    elif rc in (0, 1):
        head = "AMBER: the live record fails some consistency checks (report only; main is not affected)"
    elif rc == -1:
        head = f"COULD NOT RUN: the tests did not finish in {PYTEST_TIMEOUT_S} s (report only; main is not affected)"
    else:
        head = f"COULD NOT RUN: pytest exit code {rc} (report only; main is not affected)"
    lines = [f"## Record audit: {head}", "", f"- test files run: {len(files)}", f"- result: `{tail.strip()}`"]
    if failed or errors:
        lines += ["", "Failing checks (each one is a live-record question, not a broken build):"]
        lines += [f"- `{t}`" for t in failed + errors]
    if dirty:
        lines += ["", "**The audit changed files in the checkout. It must not. Report this:**", "```", dirty, "```"]
    return "\n".join(lines) + "\n"


def _status() -> set[str]:
    """`git status --porcelain` lines, with each file's content hash, so a change to an already-dirty file counts."""
    out = set()
    for ln in subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.splitlines():
        f = ROOT / ln[3:]
        if f == SEALED:                               # never read, not even to hash it
            out.add(ln)
            continue
        h = subprocess.run(["git", "hash-object", str(f)], capture_output=True, text=True).stdout.strip() if f.is_file() else ""
        out.add(f"{ln} {h}")
    return out


def main() -> int:
    files = audit_files()
    env = {**os.environ, "NQ_RECORD_AUDIT": "1", "PYTHONDONTWRITEBYTECODE": "1"}   # no stray .pyc in the checkout
    before = _status()
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", *files], cwd=ROOT,
                           env=env, capture_output=True, text=True, timeout=PYTEST_TIMEOUT_S)
        out, rc = p.stdout, p.returncode
    except subprocess.TimeoutExpired as exc:
        out, rc = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""), -1
    after = _status()
    dirty = "\n".join(sorted(after - before | before - after))       # what the audit itself changed
    report = summarise(out, rc, dirty, files)
    print(report)
    print(out[-20000:])
    step = os.environ.get("GITHUB_STEP_SUMMARY")
    if step:
        with open(step, "a", encoding="utf-8") as fh:
            fh.write(report)
    return 0


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - report only: the audit never fails its job
        print(f"::warning::record audit could not run ({type(exc).__name__})")
    sys.exit(0)
