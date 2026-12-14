# Blind replica (rule 3): confirm-or-exit v2 row

A blind-replica agent recomputed v2 from `METHOD.md` and `METHOD_v2.md` and the same input files. It did not read
`nq/data/ca_confirm.py`, the measurement script, the tests or any result file, and it did not see the engine's numbers.

| metric | engine | replica | relative difference |
|---|---|---|---|
| restate / exit pending / normal | 481 / 3,721 / 1,342 | 486 / 3,685 / 1,373 | 1.0% / 1.0% / 2.3% |
| truth events | 2,021 | 1,983 | 1.9% |
| restated correctly | 481 | 486 | 1.0% |
| unnecessary exits | 1,416 | 1,378 | 2.7% |
| unnecessary exits per year | 189.4 | 184.2 | 2.7% |
| own-book unnecessary exits per year | 2.41 (18) | 2.41 (18) | 0% |
| real corporate actions sent to normal stops | 124 | 119 | 4.0% |
| crashes held past the weekly close (all / Nifty 500 / own book) | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| AMBER "CA expected" | 644 | 649 | 0.8% |

Every difference is under the 5% reconcile line. The truth-set gap (2,021 against 1,983) is the same one reported
for v1 in `replica.md`.

## Two findings from the replica

1. **Under the v1 truth set, the v2 pass mark cannot fail.** Every source that can confirm under v2 is a subset of a
   truth source. Every bc row with a parseable factor also matches the share-count list (0 exceptions, checked). The
   ±1-session window sits inside the ±5 truth window. Vendor and register rows are truth sources by definition. So a
   restate always lands on a truth event, and "0 crashes held" holds by construction. A crash on the ex-date of a
   real split, matching its ratio within tolerance, cannot be told apart from the split by any rule built on these
   sources. **The 0 shows that v2 removed the An-only route that held v1's 39 crashes. It is not independent evidence
   that v2 holds no crash.** Only an independent truth set could make it fail.
2. **The ATR tolerance is wide.** ATR20% has a median of 10.4%, an upper quartile of 22% and a maximum of 129%. 5,063
   of the 5,544 gaps get a tolerance above 2%, and 442 of the 486 replica restates rely on it. With a fixed 2%
   tolerance, restates fall to 372 and real corporate actions sent to normal stops rise to 182. The likely cause
   [inferred] is that unadjusted prices put an earlier corporate-action cliff or crash inside the 20-session window,
   which inflates the true range.

## Choices the replica made where the specification is silent

- A bc row qualifies if either its ex-date or its record date falls within ±1 session.
- "Either matches" lets different sources match the close ratio and the open ratio.
- ATR20% uses the true range with the previous close, and the tolerance falls back to 2% with fewer than 10 sessions.
  408 gaps have no ATR value.
- Aliases follow v1. With no aliases, or with aliases for every source, the counts move by at most 2.

Replica script and rows: session scratchpad `cx/replica_v2/blind_v2.py` and `v2_rows.csv` (not committed).
