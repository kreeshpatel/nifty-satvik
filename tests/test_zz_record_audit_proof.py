"""PROOF BRANCH ONLY (never merged): one deliberately failing live-record check, so the record audit must open its
issue. The next commit on this branch deletes it, so the audit passes and must close the issue."""
from frozen import FROZEN  # noqa: F401  (makes this file part of the audit set)


def test_deliberate_failure_for_the_issue_proof():
    assert False, "deliberate failure: proves the record audit opens its issue"
