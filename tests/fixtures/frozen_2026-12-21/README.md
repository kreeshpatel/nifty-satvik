# Frozen copies of bot-written files, taken 2026-12-21

Every file in this folder is a byte-for-byte copy of the same path on `main` at commit `fd8220fb`, taken on
2026-12-21 with `git show fd8220fb:<path>` (one file, the Midcap150 Momentum 50 TRI, was added in the same PR from
the same commit). The sealed judge log was never copied.

**Why it exists.** Scheduled workflows commit new results to `main` without running CI. Until 2026-12-21 some tests
read those live files, so a bot commit could turn `main` red with no code change (it did on 2026-12-21: a test pinned
one call's state and the bot moved the call on; fixed by #317). Tests now read these dated copies, and
`tests/live_read_guard.py` fails any test that opens a bot-written path, in the test process or in a child Python.

**What reads it.**
- Tests, through `tests/frozen.py` (`FROZEN`, `frozen_path`, `redirect`).
- `scripts/gen_wiring_map.py`, which builds `docs/PRODUCT_WIRING.md` from the newest `tests/fixtures/frozen_*`
  folder, so the committed map moves only when the code or this snapshot moves.

**What this costs.** Tests that checked "the committed record is consistent" now check this snapshot, not the newest
record. A field a bot starts publishing reaches the wiring map at the next refresh, not on the day it appears.

**Rules.**
- Never edit a file here. A test that writes here fails the run (`frozen_copies_are_never_written` in conftest).
- To refresh: copy from a named commit into a NEW folder `frozen_<date>`, set `FROZEN_TAKEN` and
  `FROZEN_FROM_COMMIT` in `tests/frozen.py`, regenerate the wiring map, run the full suite, and delete the old folder,
  all in one reviewed PR.
- These are copies of files that are already public in this repository; nothing here is new data.
