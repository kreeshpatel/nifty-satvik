# Blind replica: card stop vs engine stop, 2019-24 (METHOD section 5)

This was built from `2026-12_card_stop_backtest_METHOD.md` only. The study script and its outputs were not read.
The engine was called directly, so nothing was written to the lab cache or the run ledger and no counter moved.
Lab cut universe, last bar 2024-06-28 (asserted <= 2024-06-30). Code: `replica.py`. Numbers: `replica_results.json`.

| run (2019-01-01 to cut) | trades | closed | open at cut | mean R | mean hybrid R | pre-tax CAGR | after-tax CAGR A (closed only, METHOD text) | after-tax CAGR B (all rows) | weekly p95 b8 |
|---|---|---|---|---|---|---|---|---|---|
| anchor: engine, guard off | 77 | 67 | 10 | 1.289 | 1.013 | 20.47% | **17.70%** | **18.28%** | 45.56 |
| engine, guard_v1 | 80 | 69 | 11 | 1.208 | 1.107 | 23.02% | 19.78% | 20.09% | 44.91 |
| card, guard_v1 | 87 | 77 | 10 | 4.046 | 0.901 | 20.23% | 17.33% | 18.02% | 42.09 |

The weekly p95 is the same under A and B, because the only difference is the terminal FY, whose tax is paid after
the series ends.

**Anchor.** Read literally ("closed trades' net P&L", section 4.4), the METHOD gives 17.70%. That misses 18.28% by
0.59pp, so the anchor fails. Passing every ledger row instead (the open-at-cut rows exit at the last bar and are
classed ST or LT by their holding days) gives 18.281%, with an average hold of 184 days and an ST share of 37%. All
three match RP-04's D4 table. So the RP-04 anchor was produced under convention B, while the METHOD text describes A.

**Card mean R** is driven by ALKYLAMINE (2020-03-24): entry 441.44, card stop 438.19, which is a unit of 0.74%, and
R = 272.3. Without that trade the mean is 0.927. Hybrid R caps the effect.
