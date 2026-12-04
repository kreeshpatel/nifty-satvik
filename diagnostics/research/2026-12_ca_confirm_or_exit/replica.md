# Blind replica (rule 3): confirm-or-exit row

A blind-replica agent recomputed the row from `METHOD.md` and the same input files. It did not read `nq/data/ca_confirm.py`,
the measurement script, the tests or any result file. One instruction was corrected while it ran: the previous close
is the previous session's close, not the bhavcopy `prev_close` column (README, artifact check 1).

| metric | engine | replica | relative difference |
|---|---|---|---|
| restate / exit pending / normal | 860 / 3,498 / 1,186 | 865 / 3,463 / 1,216 | 0.6% / 1.0% / 2.5% |
| truth events | 2,021 | 1,983 | 1.9% |
| restated correctly | 821 | 827 | 0.7% |
| unnecessary exits | 1,193 | 1,156 | 3.1% |
| crashes correctly exited | 3,484 | 3,523 | 1.1% |
| **crashes held past one weekly close** | **39 (11 in the Nifty 500)** | **38 (11)** | 2.6% |
| crashes held, by confirming source | An only | An only | — |

Every difference is within 5%, so no reconciliation was needed.

## Replica sensitivity
This was the replica's own interpretive choice, not part of the pre-stated method. It required the An text to also say
"approv", "record date" or "board". Crashes held then fall to 24 (4 in the Nifty 500). The pass mark still fails. It is
the cheapest-test direction the README names (An confirms only with corroboration).

## Interpretive differences the replica flagged
- 7 holds no longer show a 15% gap on the previous-session close (ITC 2025-01-06, RELIANCE 2023-07-20, among others).
  The replica kept them as restate; the engine marks them untriggered (normal). The crash counts are unaffected.
- The library's `STD_TOL` is 3%; the spec and the engine use 2% (`ca_confirm.GAP_TOL`).
- Truth+ and the 208 known events were not replicated (inputs withheld).
