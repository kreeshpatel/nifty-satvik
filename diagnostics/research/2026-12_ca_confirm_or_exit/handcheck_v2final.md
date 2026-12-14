# v2-final hand-check (live-switch condition 2), 2026-12-08

**Method** (`METHOD_v2final.md`, fixed before any result): 40 restated events drawn at random (seed 20261207, from the v2-final
`restate` rows of `decisions_confirm_or_exit.csv.gz`), plus every own-book event since 2025-01-01 (10 events). Each is read by
hand against the exchange bc file's EX_DT and PURPOSE, from the NSE archives host. The ex-date must lie within ±1 session of
the gap, and the PURPOSE ratio must give the factor the rule used. For an event the rule did not restate, agreement means
the exchange shows no corporate action within ±1 session. Sheet: [`handcheck_v2final.csv`](handcheck_v2final.csv).

**Result** [measured]: **47 of 50 agree (94.0%)**. Random sample: 37/40. Own-book: 10/10.

| # | event | rule | disagreement |
|---|---|---|---|
| 1 | HDFCNIF100 2023-10-20 | restate (vendor split 10:1) | The ex-date agrees. The exchange PURPOSE is truncated in the bc file ("FV SPLT FRM RS 177.27 TO"), so the ratio cannot be read from exchange text. |
| 2 | GFLLIMITED 2019-08-06 | restate (demerger register, factor 1/8.72) | The ex-date agrees. The PURPOSE reads "DEMERGER" with no ratio. The register factor is a measured price ratio, not exchange text. |
| 3 | KPIT 2019-01-24 | restate (demerger register, composite scheme) | The ex-date agrees. The PURPOSE reads "SCHEME OF ARRANGEMENT" with no ratio. |

- All three are corporate actions that really happened on those ex-dates [inferred from the exchange records].
- In each case the rule restated on a ratio that the exchange's own text does not state.
- The pass mark is 100%, so **condition 2 fails**, and v2-final stays SHADOW.

Also seen in passing: the bc parser (`nq.data.ca_engine.parse_announcement`) does not read "FV SPLT FRM RS 10 TO 2"
(MGEL 2022-08-18), because the text has no "RS" before the 2. The rule used the vendor's factor, which is the same, so
this row agrees. The parser gap is a fault-register item.
