"""Frozen copies of bot-written files, for tests (owner, 2026-12-21).

Tests never read a file that a scheduled bot rewrites (tests/live_read_guard.py). They read the dated copy here,
taken from main at fd8220fb on 2026-12-21. The sealed judge log is never copied.

To refresh: re-copy the files a test needs from a named commit, into a NEW dated folder, and point FROZEN at it in
the same PR. Never edit a frozen file in place.
"""
import os
from pathlib import Path

FROZEN_TAKEN = "2026-12-21"
FROZEN_FROM_COMMIT = "fd8220fb"
FROZEN = Path(__file__).resolve().parent / "fixtures" / f"frozen_{FROZEN_TAKEN}"

# Record audit (owner, 2026-12-24): with NQ_RECORD_AUDIT=1 the same tests read the LIVE files instead of the dated copy,
# so `.github/workflows/record-audit.yml` can report whether the live record is still consistent. It reports only: it
# runs with read-only permissions, commits nothing, and its job never fails.
RECORD_AUDIT = bool(os.environ.get("NQ_RECORD_AUDIT"))
if RECORD_AUDIT:
    FROZEN = Path(__file__).resolve().parents[1]


# ---- point a module's path constants at the frozen copy (explicit, per test file) ---------------------------------
import inspect  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def frozen_path(p):
    """The frozen equivalent of a repo path that is, or contains, a bot-written path; else None."""
    import live_read_guard as G
    if not isinstance(p, Path):
        return None
    s = os.path.normpath(os.path.abspath(str(p)))
    if not s.startswith(str(ROOT) + os.sep) or s.startswith(str(FROZEN)):
        return None
    if G.is_bot_path(s) or any(b.startswith(s + os.sep) for b in G.BOT):
        return FROZEN / os.path.relpath(s, ROOT)
    return None


def redirect(mp, *modules):
    """For each module: every module-level Path constant, and every Path default argument of its functions, that
    names a bot-written file (or a folder holding one) is pointed at the frozen copy, through `mp` (a MonkeyPatch),
    so it is undone after the test or module."""
    for m in modules:
        for name, v in list(vars(m).items()):
            fp = frozen_path(v)
            if fp is not None:
                mp.setattr(m, name, fp)
            elif inspect.isfunction(v) and v.__module__ == m.__name__ and v.__defaults__:
                d = tuple(frozen_path(x) or x for x in v.__defaults__)
                if d != v.__defaults__:
                    mp.setattr(v, "__defaults__", d)
