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
- When a check fails it opens, or updates, ONE GitHub issue "Record audit failures <date>" listing the failed checks
  by test id only (the repository is public: no assertion text, so no record value reaches the issue). A later audit
  that passes closes it. A run that could not finish leaves the issue as it is. Same pattern as the RED risk issue
  (scripts/eod_risk_scan.py sync_issue). The weekly owner brief and the Desk page read the open issue from GitHub.

    python scripts/record_audit.py
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRA = ("tests/test_wiring_map.py",)
ISSUE_PREFIX = "Record audit failures"
UNFINISHED_PREFIX = "Record audit could not finish"   # read by scripts/scheduler_health.py: job reads UNFINISHED
REPO = os.environ.get("GITHUB_REPOSITORY") or "kreeshpatel/nifty-satvik"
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


def outcome(stdout: str, rc: int, dirty: str) -> tuple[str, list[str]]:
    """("pass" | "fail" | "not_run", failed check ids). Only a run that finished can open or close the issue."""
    failed = re.findall(r"^(?:FAILED|ERROR) (\S+)", stdout, re.M)
    if not re.search(r"\d+ (passed|failed|error)", stdout):
        return "not_run", []                      # no pytest summary: it never ran (e.g. pytest not installed)
    if rc == 0 and not dirty:
        return "pass", []
    if rc in (0, 1):
        return "fail", failed + (["the audit changed files in the checkout"] if dirty else [])
    return "not_run", []


def issue_body(day: str, failed: list[str], run_url: str | None) -> str:
    lines = [f"The record audit of {day} found live-record checks that fail. Report only: main is not affected, no",
             "trade or file is changed, and this issue closes itself when a later audit passes.", "",
             f"Failed checks ({len(failed)}):"]
    lines += [f"- `{t}`" for t in failed]
    lines += ["", "Each one is a question about the live record (a file the scheduled jobs write), not a broken build."]
    if run_url:
        lines += ["", f"Run: {run_url}"]
    return "\n".join(lines) + "\n"


def _api(method: str, path: str, payload: dict | None = None, token: str | None = None):
    """GitHub REST with the job's token. Raises on any failure; the caller treats the issue as best-effort."""
    token = token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("no token")
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=json.dumps(payload).encode() if payload is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read()
    return json.loads(body) if body else None


def open_failure_issues(api=_api, repo: str = REPO, prefix: str = ISSUE_PREFIX) -> list[dict]:
    """The open issues whose title starts with `prefix` (pull requests excluded), as
    {number, title, html_url, n_failed}."""
    rows = api("GET", f"/repos/{repo}/issues?state=open&per_page=100") or []
    out = []
    for i in rows:
        if "pull_request" in i or not str(i.get("title", "")).startswith(prefix):
            continue
        n = len(re.findall(r"^- `", i.get("body") or "", re.M))
        out.append({"number": i["number"], "title": i["title"], "html_url": i.get("html_url"), "n_failed": n})
    return out


def sync_issue(state: str, failed: list[str], day: str, run_url: str | None = None, api=_api,
               repo: str = REPO) -> str:
    """Opens or updates ONE issue on "fail"; closes every open one on "pass"; does nothing on "not_run"."""
    if state == "not_run":
        return "left as is (the audit did not finish)"
    found = open_failure_issues(api, repo)
    if state == "fail":
        title, body = f"{ISSUE_PREFIX} {day}", issue_body(day, failed, run_url)
        if found:
            api("PATCH", f"/repos/{repo}/issues/{found[0]['number']}", {"title": title, "body": body})
            return f"updated #{found[0]['number']}"
        made = api("POST", f"/repos/{repo}/issues", {"title": title, "body": body})
        return f"opened #{(made or {}).get('number')}"
    for i in found:
        api("POST", f"/repos/{repo}/issues/{i['number']}/comments",
            {"body": f"Closed by the {day} record audit: every live-record check passes."})
        api("PATCH", f"/repos/{repo}/issues/{i['number']}", {"state": "closed", "state_reason": "completed"})
    return f"closed {len(found)}" if found else "none open"


def sync_unfinished(state: str, day: str, reason: str = "", run_url: str | None = None, api=_api,
                    repo: str = REPO) -> str:
    """ONE "Record audit could not finish <date>" issue: opened or updated on "not_run", closed by any run that
    finished ("pass" or "fail"). Ops health reads it, so an unfinished audit never shows as a healthy run."""
    found = open_failure_issues(api, repo, UNFINISHED_PREFIX)
    if state == "not_run":
        title = f"{UNFINISHED_PREFIX} {day}"
        body = (f"The record audit of {day} did not finish: {reason or 'no test summary'}. Report only: main is not "
                "affected. Until an audit finishes, ops health shows record-audit as UNFINISHED, and this issue "
                "closes itself when one does." + (f"\n\nRun: {run_url}\n" if run_url else "\n"))
        if found:
            api("PATCH", f"/repos/{repo}/issues/{found[0]['number']}", {"title": title, "body": body})
            return f"updated #{found[0]['number']}"
        made = api("POST", f"/repos/{repo}/issues", {"title": title, "body": body})
        return f"opened #{(made or {}).get('number')}"
    for i in found:
        api("POST", f"/repos/{repo}/issues/{i['number']}/comments",
            {"body": f"Closed by the {day} record audit: it finished."})
        api("PATCH", f"/repos/{repo}/issues/{i['number']}", {"state": "closed", "state_reason": "completed"})
    return f"closed {len(found)}" if found else "none open"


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
    state, failed = outcome(out, rc, dirty)
    run_url = (f"{os.environ['GITHUB_SERVER_URL']}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
               if os.environ.get("GITHUB_RUN_ID") and os.environ.get("GITHUB_SERVER_URL") else None)
    if os.environ.get("GITHUB_ACTIONS"):
        try:
            report += f"\n- issue: {sync_issue(state, failed, datetime.now(timezone.utc).date().isoformat(), run_url)}\n"
        except Exception as exc:  # noqa: BLE001 - the issue is best-effort; the report stands
            report += f"\n- issue: not synced ({type(exc).__name__})\n"
        try:
            reason = (f"pytest stopped at the {PYTEST_TIMEOUT_S} s limit" if rc == -1 else f"pytest exit code {rc}")
            report += (f"- unfinished issue: "
                       f"{sync_unfinished(state, datetime.now(timezone.utc).date().isoformat(), reason, run_url)}\n")
        except Exception as exc:  # noqa: BLE001
            report += f"- unfinished issue: not synced ({type(exc).__name__})\n"
    print(report)
    print(out[-20000:])
    step = os.environ.get("GITHUB_STEP_SUMMARY")
    if step:
        with open(step, "a", encoding="utf-8") as fh:
            fh.write(report)
    return 0


def mark_unfinished(reason: str) -> int:
    """Called by the workflow's last step when the audit step itself did not succeed (crashed, or stopped at its
    time limit), so the script never reached its own issue sync."""
    run_url = (f"{os.environ['GITHUB_SERVER_URL']}/{REPO}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
               if os.environ.get("GITHUB_RUN_ID") and os.environ.get("GITHUB_SERVER_URL") else None)
    print("unfinished issue:", sync_unfinished("not_run", datetime.now(timezone.utc).date().isoformat(), reason, run_url))
    return 0


def entry(argv: list[str]) -> int:
    """The process exit code. 0 for a finished audit. 1 when it crashed before syncing its issue, so the
    continue-on-error step reads "failure" and the workflow's last step opens the "could not finish" issue."""
    if argv[:1] == ["--mark-unfinished"]:
        try:
            return mark_unfinished(" ".join(argv[1:]) or "the audit step did not succeed")
        except Exception as exc:  # noqa: BLE001
            print(f"::warning::unfinished issue not synced ({type(exc).__name__})")
            return 1                       # lets the workflow's gh fallback run; the step is continue-on-error
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - report only: the step is continue-on-error, so the job stays green
        print(f"::warning::record audit could not run ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(entry(sys.argv[1:]))
