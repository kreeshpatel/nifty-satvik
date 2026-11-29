"""Every file a cron WRITES and something else READS must be in that cron's commit list and not gitignored.

Why: `results/stop_record_weekly.json` (PR #216) was written every scan and read by the attribution-ledger
collector and the snapshot archiver, but `.gitignore`'s `results/*` caught it and no workflow staged it. A
file the next run, the health report or the website depends on then exists only on the runner and dies with
it. `test_workflow_output_paths.py` checks the paths a workflow DECLARES; this test finds the paths a workflow
should have declared and did not.

Method (static, deterministic):
- writers: every `python scripts/...py` / `python pipelines/...py` a committing workflow runs;
- written names: quoted file names (.json/.jsonl/.csv/.gz) on a write line of that script (write_text, to_csv,
  json.dump, open(..., "w"/"a"), ...), including module constants used on a write line;
- readers: the health report (scripts/scan_health.py), the website (dashboard/backend, frontend/src,
  frontend2), and every OTHER script any workflow runs;
- a written name that some other reader mentions must be committed by the SAME workflow: its basename is in
  that workflow's `git add` / need / opt list, or a tracked file with that basename sits under a directory
  that workflow adds; and `results/<name>` must not be ignored-and-untracked.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_workflow_output_paths as W  # noqa: E402

FN = re.compile(r"""["']([\w.\-/]+\.(?:jsonl|json|csv|gz))["']""")
WRITE = re.compile(r"write_text|to_csv|to_json|to_parquet|json\.dump|open\([^)]*['\"][wa]|append_jsonl|_write|write_")
CONST = re.compile(r"""^(\w+)\s*=.*?["']([\w.\-/]+\.(?:jsonl|json|csv))["']""", re.M)
# A name listed here is written and read but deliberately NOT committed. Each entry needs its reason.
NOT_COMMITTED_BY_DESIGN: dict[str, str] = {}


def _text(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def written_names(script: Path) -> set[str]:
    txt = _text(script)
    consts = {k: Path(v).name for k, v in CONST.findall(txt)}
    out: set[str] = set()
    for line in txt.splitlines():
        if WRITE.search(line):
            out |= {Path(x).name for x in FN.findall(line)}
            out |= {v for k, v in consts.items() if re.search(rf"\b{k}\b", line)}
    return out


def mentioned_names(p: Path) -> set[str]:
    return {Path(x).name for x in FN.findall(_text(p))}


def workflow_writers() -> dict[str, set[str]]:
    declared = W.declared_add_paths()
    out = {}
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        if wf.name in declared:
            out[wf.name] = set(re.findall(r"python\s+((?:scripts|pipelines)/[\w/]+\.py)", wf.read_text(encoding="utf-8")))
    return out


def readers() -> list[Path]:
    rs = [ROOT / "scripts" / "scan_health.py", *(ROOT / "dashboard" / "backend").rglob("*.py")]
    for d in ("frontend/src", "frontend2"):
        rs += [p for p in (ROOT / d).rglob("*") if p.suffix in (".js", ".jsx", ".ts", ".tsx") and "node_modules" not in p.parts]
    return rs


def _tracked_under(dirs: list[str], name: str) -> bool:
    if not dirs:
        return False
    r = subprocess.run(["git", "ls-files", "--", *dirs], cwd=ROOT, capture_output=True, text=True)
    return any(Path(f).name == name for f in r.stdout.splitlines())


def uncommitted() -> list[str]:
    declared = W.declared_add_paths()
    wmap = workflow_writers()
    all_scripts = {s for ss in wmap.values() for s in ss}
    reader_names: dict[str, set[str]] = {}
    for r in readers():
        for n in mentioned_names(r):
            reader_names.setdefault(n, set()).add(r.relative_to(ROOT).as_posix())
    for s in all_scripts:
        for n in mentioned_names(ROOT / s):
            reader_names.setdefault(n, set()).add(s)
    problems = []
    for wf, scripts in wmap.items():
        paths = declared.get(wf, [])
        names = {Path(p).name for p in paths}
        dirs = [p.rstrip("/") for p in paths if p.endswith("/") or (ROOT / p.rstrip("/")).is_dir()]
        for s in sorted(scripts):
            for n in sorted(written_names(ROOT / s)):
                others = reader_names.get(n, set()) - {s}
                if not others or n in NOT_COMMITTED_BY_DESIGN:
                    continue
                if n in names or _tracked_under(dirs, n):
                    if n in names and not W._is_tracked(f"results/{n}") and W._is_ignored(f"results/{n}") \
                            and f"results/{n}" in paths:
                        problems.append(f"{wf}: results/{n} is declared but ignored and untracked (whitelist it)")
                    continue
                problems.append(f"{wf}: {s} writes {n}, read by {sorted(others)[:3]}, but {wf} never commits it")
    return problems


def test_the_scan_finds_writers_and_readers():
    """Guard the guard: a broken parser would make the main test vacuously green."""
    wmap = workflow_writers()
    assert "scripts/run_bhanushali_cron.py" in wmap.get("cron-bhanushali-scanner.yml", set())
    assert "signals_history_weekly.json" in written_names(ROOT / "scripts" / "run_bhanushali_cron.py")
    assert "stop_record_weekly.json" in written_names(ROOT / "scripts" / "run_bhanushali_cron.py")
    assert len(readers()) >= 10


def test_every_written_and_read_file_is_committed_by_its_workflow():
    problems = uncommitted()
    assert not problems, "files written by a cron and read elsewhere but never committed:\n" + "\n".join(problems)


def test_stop_record_is_whitelisted_and_staged():
    """Regression pin for the 2026-11-28 instance."""
    assert not W._is_ignored("results/stop_record_weekly.json")
    assert "results/stop_record_weekly.json" in W.declared_add_paths()["cron-bhanushali-scanner.yml"]
