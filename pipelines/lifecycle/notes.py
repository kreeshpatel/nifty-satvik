"""results/lifecycle_notes.jsonl — append-only notes beside the strategy lifecycle record (owner 2026-11-29).

A note never changes how results/lifecycle_status.json is computed: weekly_status.py rewrites that file each scan
from the records and bands, and it only DISPLAYS the notes next to the status. The owner page reads the same file.
A line is never rewritten; a later note that supersedes one says so in `supersedes`.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTES = ROOT / "results" / "lifecycle_notes.jsonl"
KINDS = ("trigger", "correction", "observation")


def read_notes(path: Path = NOTES, strategy: str | None = None) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    out = [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return [n for n in out if strategy is None or n.get("strategy") == strategy]


def append_note(note: dict, path: Path = NOTES) -> bool:
    """Append one note. Needs date, strategy, kind, text. An identical (date, strategy, kind, text) is a no-op."""
    for k in ("date", "strategy", "kind", "text"):
        if not note.get(k):
            raise ValueError(f"note needs {k!r}")
    if note["kind"] not in KINDS:
        raise ValueError(f"unknown kind {note['kind']!r}")
    key = (note["date"], note["strategy"], note["kind"], note["text"])
    if any((n.get("date"), n.get("strategy"), n.get("kind"), n.get("text")) == key for n in read_notes(path)):
        return False
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(note, sort_keys=True, ensure_ascii=False) + "\n")
    return True


def notes_text(path: Path = NOTES) -> str:
    """Markdown block for the weekly status display."""
    ns = read_notes(path)
    if not ns:
        return ""
    lines = ["**Lifecycle notes** (results/lifecycle_notes.jsonl; they do not change the computed status):"]
    lines += [f"- {n['date']} · {n['strategy']} · {n['kind']}: {n['text']}" for n in ns[-10:]]
    return "\n".join(lines) + "\n"
