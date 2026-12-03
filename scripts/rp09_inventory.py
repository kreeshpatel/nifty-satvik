"""RP-09 repo clean-up, stage 1: REPORT ONLY. Classify every tracked Python file as live / library / test / reproduction /
archive, with the evidence for each. Moves nothing, deletes nothing.

Classes (first that applies):
  test          under tests/ or named test_*.py / *_test.py
  live          run by a GitHub workflow, part of the deployed backend (dashboard/backend), or imported, transitively,
                by either of those
  library       under nq/ or imported by another tracked file (but not reached from a live entry point)
  reproduction  cited by a research finding, pre-registration, diagnostics report or forward doc (by file name)
  archive       none of the above: an orphan candidate for the owner's review

    python scripts/rp09_inventory.py                 # writes forward/drafts/rp09_inventory.{md,csv}
    python scripts/rp09_inventory.py --orphans-only  # print orphans; always exits 0 (report-only CI)
"""
from __future__ import annotations

import ast
import csv
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_MD = ROOT / "forward" / "drafts" / "rp09_inventory.md"
OUT_CSV = ROOT / "forward" / "drafts" / "rp09_inventory.csv"
DOC_GLOBS = ["research/findings/*.md", "diagnostics/research/**/*.md", "diagnostics/research/preregistry/*.md",
             "forward/**/*.md", "docs/**/*.md", "skills/**/*.md", "research/**/*.md"]


def tracked_py() -> list[str]:
    out = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return sorted(p for p in out.splitlines() if not p.startswith((".agents/", ".claude/")))


def module_names(path: str) -> set[str]:
    """Names this file can be imported by: its dotted path, and its bare stem (scripts/ and pipelines/* sit on
    sys.path in this repo)."""
    p = Path(path)
    parts = list(p.with_suffix("").parts)
    names = {".".join(parts), p.stem}
    if parts[-1] == "__init__":
        names = {".".join(parts[:-1])}
    if parts[0] == "dashboard" and len(parts) > 2:              # dashboard/backend is run from its own dir
        names.add(".".join(parts[2:]))
    return names


def imports_of(path: str) -> set[str]:
    try:
        tree = ast.parse((ROOT / path).read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return set()
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                out.add(a.name)
                out.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module)
            for a in n.names:
                out.add(f"{n.module}.{a.name}")
        elif isinstance(n, ast.Call) and getattr(n.func, "attr", "") in ("import_module",) and n.args \
                and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            out.add(n.args[0].value)
    return out


def main() -> int:
    orphans_only = "--orphans-only" in sys.argv
    files = tracked_py()
    by_name = defaultdict(set)
    for f in files:
        for n in module_names(f):
            by_name[n].add(f)
    imported_by = defaultdict(set)
    for f in files:
        for imp in imports_of(f):
            for target in by_name.get(imp, ()):
                if target != f:
                    imported_by[target].add(f)
    # workflow entry points (any tracked .py path named in a workflow)
    wf_text = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / ".github" / "workflows").glob("*.y*ml")}
    run_by = defaultdict(set)
    for f in files:
        for wn, t in wf_text.items():
            if f in t or (f.startswith("scripts/") and re.search(rf"\b{re.escape(Path(f).name)}\b", t)):
                run_by[f].add(wn)
    # transitive closure from live entry points (workflows + deployed backend)
    deps = defaultdict(set)                                         # f -> files it imports
    for tgt, srcs in imported_by.items():
        for s in srcs:
            deps[s].add(tgt)
    live_roots = {f for f in files if run_by[f]} | {f for f in files if f.startswith("dashboard/backend/") and "tests" not in f}
    live, stack = set(), list(live_roots)
    while stack:
        f = stack.pop()
        if f in live:
            continue
        live.add(f)
        stack.extend(deps[f] - live)
    # citations in docs (by file name)
    docs = []
    for g in DOC_GLOBS:
        docs += list(ROOT.glob(g))
    doc_text = {}
    for d in set(docs):
        if d.resolve() in (OUT_MD.resolve(), OUT_CSV.resolve()):
            continue                                                # never let the report cite its own orphans
        try:
            doc_text[str(d.relative_to(ROOT)).replace("\\", "/")] = d.read_text(encoding="utf-8", errors="replace")
        except OSError:
            pass
    cited = defaultdict(set)
    for f in files:
        nm = Path(f).name
        if nm in ("__init__.py", "config.py"):
            continue
        for dp, t in doc_text.items():
            if nm in t:
                cited[f].add(dp)
    rows = []
    for f in files:
        p = Path(f)
        if f.startswith("tests/") or "/tests/" in f or p.name.startswith("test_") or p.name.endswith("_test.py"):
            cls = "test"
        elif f in live:
            cls = "live"
        elif f.startswith("nq/") or imported_by[f] or p.name == "__init__.py":    # package markers are library
            cls = "library"
        elif cited[f]:
            cls = "reproduction"
        else:
            cls = "archive"
        rows.append({"path": f, "class": cls, "run_by_workflow": ";".join(sorted(run_by[f])),
                     "live_root": f in live_roots, "imported_by_n": len(imported_by[f]),
                     "imported_by_sample": ";".join(sorted(imported_by[f])[:3]), "cited_by_n": len(cited[f]),
                     "cited_by_sample": ";".join(sorted(cited[f])[:2])})
    orphans = [r["path"] for r in rows if r["class"] == "archive"]
    if orphans_only:
        print(f"RP-09 report-only: {len(orphans)} orphan candidate(s) (not run, not imported, not cited, not a test):")
        for o in orphans:
            print("  ", o)
        return 0
    counts = defaultdict(int)
    for r in rows:
        counts[r["class"]] += 1
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    top = defaultdict(lambda: defaultdict(int))
    for r in rows:
        top[r["path"].split("/")[0]][r["class"]] += 1
    lines = ["# RP-09 repo inventory — stage 1, REPORT ONLY", "",
             "Generated by `scripts/rp09_inventory.py`. **Nothing is moved or deleted.** The moves come later, after owner",
             "review. The full per-file table with evidence is in `forward/drafts/rp09_inventory.csv`.", "",
             f"Tracked Python files: **{len(rows)}** (vendored `.agents/` and session worktrees `.claude/` excluded).", "",
             "| class | files | rule |", "|---|---|---|",
             f"| test | {counts['test']} | under tests/, or named test_*.py |",
             f"| live | {counts['live']} | run by a workflow, part of the deployed backend, or imported by those (transitively) |",
             f"| library | {counts['library']} | nq/, or imported by another tracked file, but not reached from a live entry point |",
             f"| reproduction | {counts['reproduction']} | cited by name in a finding, pre-registration, diagnostics report or forward doc |",
             f"| archive (orphan candidates) | {counts['archive']} | none of the above |", "",
             "## By top-level folder", "", "| folder | live | library | test | reproduction | archive |", "|---|---|---|---|---|---|"]
    for k in sorted(top):
        c = top[k]
        lines.append(f"| {k} | {c['live']} | {c['library']} | {c['test']} | {c['reproduction']} | {c['archive']} |")
    lines += ["", "## Orphan candidates (archive class)", "",
              "Not run by a workflow, not part of the backend, not imported by any tracked file, not cited by any doc,",
              "and not a test. **Owner review before any move.** An orphan can still be run by hand. Check before archiving.", ""]
    lines += [f"- `{o}`" for o in orphans]
    lines += ["", "## Limits of the evidence", "",
              "- An import found by AST only: a file loaded with exec, a string path or subprocess (e.g. `python scripts/x.py` inside",
              "  another script) is not seen unless a workflow or doc names it.",
              "- A citation is a file-name match in a doc, so a common name can over-match.",
              "- Live = reachable from a workflow file reference or the deployed backend. A script run only by hand is not live.", ""]
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(dict(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
