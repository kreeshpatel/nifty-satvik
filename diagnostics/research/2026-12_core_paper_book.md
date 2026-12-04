# Core allocator paper book: design D1, PROVISIONAL (Build track item 3)

**Status:** paper only. This is not a trial: no pre-registration, no counter increment, and no verdict. The weights
(20 / 20 / 60) are **provisional until the January pre-registration (RP-20 / RP-26)**. Every output carries that
label: the JSON's `label` and `provisional` fields, and the owner page's Core book tab.

**Mission line.** Under the mission, core capital goes into the index fund if no strategy meets the goal. This book
gives that fall-back its forward after-tax record, measured on the same dates as the comparators, before January
decides its weights.

## Method (stated before any result)

| item | definition | code |
|---|---|---|
| funds | MOM50 = AMFI 150738 (Tata Nifty Midcap150 Momentum 50 Index, Direct Growth: the ST-01 fund). MID150 = AMFI 147622 (Motilal Oswal Nifty Midcap 150 Index, Direct Growth). ARB = AMFI 119771 (Kotak Arbitrage, Direct Growth) | `scripts/core_paper_book.py:55` |
| MID150 choice | the lowest absolute tracking difference among the Midcap 150 funds in #247 `alt_leg_td` (−0.279% a year) [measured, `diagnostics/research/2026-12_rp02b_weekly/rp02b.json`] | — |
| NAV source | api.mfapi.in, the AMFI mirror the ST-01 60/40 record already uses; fetched in memory, nothing raw committed | `fetch_navs`, `:368` |
| NAV cross-check | AMFI's NAV history report (portal.amfiindia.com) is fetched for [start_after − 10 days, run date] and checks mfapi on every date. If they differ by > 0.01%, AMFI's NAV is used and the curve row is flagged. An AMFI-only NAV is a flagged fallback; an mfapi-only NAV is flagged unchecked. Live check 2026-09-01..12-03: 186 NAVs compared, **0 mismatches**, and AMFI had 12-03 before mfapi [measured, laptop run 2026-12-03] | `reconcile_navs`, `fetch_amfi` |
| start | the first date on which all three funds have a NAV, strictly after `start_after`. `start_after` is fixed by the book's first run (after merge) and persisted in the output | `run`, `:231`; `main`, `:409` |
| long term | the sell date is after the buy date plus 12 calendar months (`DateOffset`), never "> 365 days" (the RP-04 bug class) | `is_long_term`, `:78` |
| financial year | April–March; a date in April or later belongs to FY year+1 | `fy_of`, `:75` |
| tax | STCG 20%; LTCG 12.5% above ₹1.25L per FY; 4% cess; same-year set-off (an ST loss offsets LT gains, an LT loss offsets LT gains only); no carry-forward [assumed] | `tax_on`, `:83`; `Book.fy_tax`, `:157` |
| arbitrage fund | base branch "equity" (CA Q6). The "debt" branch is shown beside it: slab 30% plus cess, any holding period [assumed] | `Book.fy_tax` |
| tax payment | an FY's tax is paid from cash on its first NAV date after 31 March [assumed] | `Book.settle_before`, `:165` |
| rebalance | on the anniversary (the first NAV date on or after start + 12k months), or when equity share < 35% or > 45%; back to 20/20/60; sells are FIFO | `drift_breach`, `:227`; `run` |
| costs | stamp 0.005% on purchases; STT 0.001% on equity-fund redemptions (`config/tax_india_fy2627.yaml`) | constants |
| after-tax value | value minus the tax owed if every lot were sold today, with this FY's realised gains already counted | `_mark`, `:308` |
| comparators | after-tax 60/40 (ST-01 ledger `after_tax_nav`) and the Nifty Midcap150 Momentum 50 TRI, each rebased to 100 at its first date on or before the book's start | `_comparators`, `:345` |
| fail-open | a fund with no NAV within 3 calendar days of the run date makes the book AMBER "data missing", and no trade is instructed | `run`, `:235` |

**Samples.** There is one path, it is daily, and there is no overlap. The book makes no statistical claim until it
has a 26-week forward record; even then it is one path.

## Artifact check (before any number is read)

1. **NAV staleness or holiday gaps.** NAVs are forward-filled across days with no NAV for a fund. A fund more than
   3 days stale fails open: AMBER, no trade. Ruled out for silent use (`test_a_missing_nav_fails_open_amber...`).
2. **The 12-month boundary on 29 February or a weekend 31 March.** This miscounts STCG/LTCG or the FY.
   `DateOffset`, not 365 days, plus tests at 2024-02-29, 2023-03-01→2024-03-01 and a Saturday 31 March 2029. Ruled
   out by tests.
3. **The exemption applied per sale rather than per FY.** This would understate tax. The exemption is applied once to
   each FY's net LT gain, and the test sets two years each exactly at ₹1.25L. Ruled out by tests.
4. **Comparator start misaligned.** This flatters or penalises the book. Every comparator is rebased at its own last
   value on or before the book's start. Ruled out (test). Not ruled out: the 60/40 ledger is weekly (Fridays) and
   started 2026-11-27, so between Fridays it lags the daily book by up to 4 days.
5. **A re-run changes history.** The run is a deterministic full replay from start; a byte-identical re-run is tested.
   Ruled out.
6. **Assumptions that bind after-tax numbers.** Cess, no loss carry-forward, tax paid from cash, the debt-branch slab
   rate. These are NOT ruled out: they are labelled [assumed] everywhere they appear.

## Dry runs (laptop, mfapi reachable; not committed state)

- First line on start 2026-12-02 (start_after 2026-12-01) [measured, laptop dry run]: MOM50 10,686.7088 units at
  18.7139 = ₹1,99,990; MID150 4,844.9068 at 41.2784 = ₹1,99,990; ARB 13,676.9302 at 43.8673 = ₹5,99,970. Value
  ₹9,99,950, which is ₹10L less 0.005% stamp. The real book starts at the first NAV after its first Actions run.
- 2023 replay (mechanics check only, not evidence) [measured, laptop dry run]: 6 rebalances, FY2024 tax ₹4,783.95.
  This is a back-run on realised NAVs and is not a performance claim.

## Anchor

No published number exists for this book. The mechanics anchor is the start line: value = ₹10,00,000 × (1 − 0.00005)
at 20/20/60, to 1e-4 (`test_the_book_waits_for_the_first_nav...`).
