"""results/lifecycle_notes.jsonl (owner 2026-11-29): append-only, never rewritten; displayed beside the status;
never changes how results/lifecycle_status.json is computed."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from frozen import FROZEN  # noqa: E402  dated copies of bot-written files
sys.path.insert(0, str(ROOT / "pipelines" / "lifecycle"))

import notes as N  # noqa: E402

from frozen import redirect as _frozen_redirect  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _frozen_inputs():
    """Bot-written inputs are read from the dated frozen copy (tests/frozen.py), never the live file."""
    with pytest.MonkeyPatch.context() as mp:
        _frozen_redirect(mp, N)
        yield



def test_append_only_and_never_rewrites(tmp_path):
    f = tmp_path / "n.jsonl"
    a = {"date": "2026-11-29", "strategy": "live_swing", "kind": "trigger", "text": "x"}
    assert N.append_note(a, f) is True
    before = f.read_text(encoding="utf-8")
    assert N.append_note(a, f) is False                       # identical note: no-op
    assert N.append_note({**a, "text": "y"}, f) is True
    after = f.read_text(encoding="utf-8")
    assert after.startswith(before) and after.count("\n") == 2
    with pytest.raises(ValueError):
        N.append_note({**a, "kind": "rewrite"}, f)
    with pytest.raises(ValueError):
        N.append_note({"strategy": "s", "kind": "trigger", "text": "t"}, f)


def test_committed_file_is_valid_and_carries_the_corrected_nav_trigger():
    ns = N.read_notes()
    t = [n for n in ns if n["strategy"] == "live_swing" and n["kind"] == "trigger"]
    assert t and t[0]["corrected"]["techm_corrected"]["cum_return_pct"] == -8.64
    assert t[0]["corrected"]["ex_graphite"]["cum_return_pct"] == -8.75 and t[0]["official_status_unchanged"] is True


def test_committed_notes_are_never_rewritten_against_git_head():
    """The frozen copy must extend the notes as committed at the commit it was taken from.

    This used to compare the LIVE file with `git show HEAD:...`, which a bot append could turn red with no code
    change (`git` is not Python, so the read guard cannot see it). Whether the live notes stay append-only is a
    property of the record, checked by the non-blocking record audit if the owner approves one (#319)."""
    import subprocess
    from frozen import FROZEN_FROM_COMMIT
    try:
        base = subprocess.run(["git", "show", f"{FROZEN_FROM_COMMIT}:results/lifecycle_notes.jsonl"], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout
    except Exception:  # noqa: BLE001 - a shallow clone without that commit
        pytest.skip(f"commit {FROZEN_FROM_COMMIT} not in this clone")
    now = (FROZEN / "results" / "lifecycle_notes.jsonl").read_text(encoding="utf-8")
    assert now.startswith(base), "a committed lifecycle note was rewritten or removed"


def test_status_display_merges_notes_without_touching_the_status_file():
    src = (ROOT / "pipelines" / "lifecycle" / "weekly_status.py").read_text(encoding="utf-8")
    out_write = src.index("OUT.write_text(")
    assert src.index("LN.notes_text()") > out_write                # after the status file is written
    assert "notes" not in src[out_write:src.index("\\n", out_write + 200)]


def test_workflow_commits_the_notes():
    wf = (ROOT / ".github" / "workflows" / "cron-bhanushali-scanner.yml").read_text(encoding="utf-8")
    assert "opt results/lifecycle_notes.jsonl" in wf
