"""Loaded by every child Python started during the test run (conftest puts this folder first on PYTHONPATH).

It installs the same read check as tests/live_read_guard.py in the child, and appends each read of a bot-written
file to the log named by NQ_LIVE_READ_LOG, so the parent test can fail on it. Only reads are logged; nothing else
changes in the child. When NQ_LIVE_READ_LOG is unset (any run outside the test suite) it does nothing.
"""
import os
import sys

_log = os.environ.get("NQ_LIVE_READ_LOG")
if _log:
    try:
        os.environ["NQ_LIVE_READ_CHILD"] = "1"
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import live_read_guard as _G       # installs only the sealed-log refusal here; its path test is used below

        def _hook(event, args, _G=_G, _log=_log):
            if event == "open" and args and _G.is_bot_path(args[0]):
                mode = args[1] if len(args) > 1 else "r"
                if mode is None or "r" in str(mode):
                    with open(_log, "a", encoding="utf-8") as fh:   # the log itself is outside the bot paths
                        fh.write(os.path.relpath(os.path.abspath(os.fsdecode(args[0])), _G.ROOT)
                                 + "  <- subprocess " + " ".join(sys.argv[:2])[:120] + "\n")
        sys.addaudithook(_hook)
    except Exception:                     # noqa: BLE001 - never break a child process over the check
        pass
