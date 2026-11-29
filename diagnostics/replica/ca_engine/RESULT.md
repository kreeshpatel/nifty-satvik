# Blind replica: corporate-action classification, 2023-01-01..2024-12-31

Built from `SPEC.md` alone. I did not read `nq/data/ca_engine.py`, `pipelines/diagnostics/ca_engine_replay.py`,
`tests/test_ca_engine.py` or any 2026-11-29 explore file, and `replica.py` imports nothing from `nq/`.

Run: `python replica.py` (default lookback start 2022-12-01). Output: `replica_decisions.csv`, 3173 rows.
Running with `--full-history` (all bhavcopy history up to 2024-12-31 used to find last_close) gives a
byte-identical CSV, so the lookback choice has no effect.

Data pin: `C:/ns-ca/data/bhavcopy.parquet` was read once (3,358,510 rows at read time) and filtered to dates
<= 2024-12-31. The background backfill only appends dates after 2025-01, so the rows used do not depend on how
far the backfill had got. Announcements: `corpactions_raw.parquet`, 16,978 rows.

## Counts

By rule: DIVIDEND 2600 · HOLD 366 · AUTO_APPLY 202 · PENDING 5 · total 3173

By classification: DIVIDEND 2600 · OTHER 285 · SPLIT 112 · BONUS 95 · RIGHTS 58 · DEMERGER 22 · SCHEME 1

| classification | AUTO_APPLY | DIVIDEND | HOLD | PENDING |
|---|---|---|---|---|
| BONUS | 93 | 0 | 0 | 2 |
| SPLIT | 109 | 0 | 0 | 3 |
| DEMERGER | 0 | 0 | 22 | 0 |
| SCHEME | 0 | 0 | 1 | 0 |
| RIGHTS | 0 | 0 | 58 | 0 |
| OTHER | 0 | 0 | 285 | 0 |
| DIVIDEND | 0 | 2600 | 0 | 0 |

Notes:
- No BONUS/SPLIT row was classed HOLD ("inconsistent"). The largest |g/factor - 1| among AUTO_APPLY rows is 0.187
  (SAKUMA 2024-08-09), so no row sits close to the 0.20 boundary.
- 12 (symbol, ex-date) pairs in the window combine a BONUS and a SPLIT announced on the same day, e.g. 360ONE
  2023-03-02 (FV 2->1 x 1:1) and CGCL 2024-03-05. Each has exactly two distinct ratios, so the "two rows" wording
  never had to be stretched to three.
- The 5 PENDING rows (GVPTECH 2023-01-23, TIPSMUSIC 2023-04-21, NDRAUTO 2023-07-24, DOLPHIN 2024-01-25, UEL
  2024-09-20) have no EQ/BE/BZ row on the ex-date at all. None of them is a row that was dropped by the
  last_close/open filter. DOLPHIN next trades on 2024-01-29 at about 1/10 of its previous close, and UEL next
  trades on 2024-09-23, so the action happened, just not on the announced date. The spec keys only on the exact
  ex-date and never applies these.
- 285 OTHER HOLDs come almost entirely from subjects that fall through to rule 5: "Annual General Meeting" (228),
  "Buy Back"/"Buyback" (32), "Extra Ordinary General Meeting" (25). Under the spec, any AGM or EGM day with
  |g - 1| > 0.02 becomes a HOLD.
- 773 window rows have |g - 1| > 0.15 and no announcement. Rule 4 gives them no decision.

## Ambiguities and the reading I took

1. **What `bonus A:B` matches.** I required "bonus", optional whitespace, then `A:B` straight after it. This
   matters for `Bonus Ncrps 1:116` (TVSHLTD 2023-03-24). "NCRPS" stands for preference shares, but the subject
   never contains the word "preference", so the exclusion does not catch it. Under my strict reading it becomes
   OTHER, and since there is no exchange row that day it produces no decision. If "bonus ... A:B" may have words
   in between, it becomes BONUS with factor 116/117 and adds **+1 PENDING**. `Scheme Of Arrangement - Bonus Ncrps
   1:10` (RADIOCITY 2023-01-13) is SCHEME HOLD under my reading. A looser bonus regex would parse it as BONUS
   0.909, and with g = 0.80 that would be BONUS HOLD (inconsistent). The classification changes either way.
2. **The 0.02 boundary under floating point (a real divergence).** SHREERAMA 2024-08-29 (OTHER, AGM-type):
   open 30.09 / last_close 29.5 is exactly 1.02 in decimal. In float64, |g - 1| comes out just above 0.02, so
   `> 0.02` makes it a **HOLD**. In exact arithmetic it is no decision. This is the smallest input that
   reproduces a possible divergence: one row, decided by rounding error. Nothing sits on the 0.15 or 0.20
   boundaries.
3. **Does "div" match as a substring or as a word?** I read it as a substring (case-insensitive), with the
   amount taken as the first `rs`/`re` number after the first "div". Note that "Sub-**Div**ision" contains "div",
   so a split subject that fails the split regex would become a DIVIDEND whose cash is the "from" face value. No
   subject in the window triggers this, but a word-boundary implementation would also miss
   "Annual General Meetingdividend" (9 raw subjects across 2022-12..2024).
4. **Gaps allowed inside the split pattern.** Between the split keyword and from/frm I allowed any text. Between
   from/frm and rs/re I allowed whitespace only. Between "to" and rs/re I allowed whitespace only. Every split
   subject in the window parses (116 raw subjects, including "From Rs10/-").
5. **Combining more than two rows, or rows with the same ratio.** I combine over the distinct ratios (all of them
   if there are more than two). Rows with the same ratio are counted once and fall back to the priority rule.
   This never mattered in the data, because every combined day has exactly two.
6. **Exact-duplicate key.** I dropped duplicates on (symbol, exDate, subject) after stripping, but before
   collapsing internal whitespace and with case kept. The spec puts collapsing under parsing, not deduplication.
7. **Announcement series not filtered.** The file also has GS/IV/RR rows, and the spec does not filter them. In
   practice every decision row matched an EQ-series announcement, so this has no effect.
8. **"No exchange row".** I took this to mean no row left after the last_close > 0 and open > 0 filter. It has no
   effect, because all 5 PENDING pairs are missing from the raw bhavcopy too. If a dropped row had carried a
   non-BONUS/SPLIT announcement, I would have produced no decision, since only BONUS/SPLIT rows are classified
   when g is missing.
9. **Factor column for non-AUTO_APPLY rows.** I left it blank for HOLD, PENDING and DIVIDEND, including a
   BONUS/SPLIT HOLD. The spec only says "blank if none". Dividend cash is computed but not written, because the
   output schema has no cash column.
10. **last_close history depth.** The spec says "previous row", over all history. I used a lookback from
    2022-12-01 by default and checked against full history: the output is identical.
11. **Window filter for announcements.** Ex-date between 2023-01-01 and 2024-12-31, inclusive at both ends. The
    priority/combine step runs over all dates, which cannot affect results inside the window.
12. **Subjects that parse to nothing.** Under rule 5, AGM and EGM subjects become OTHER, so they HOLD on a gap
    above 2%. That is a literal reading and it drives 253 of the 366 HOLDs. If the original drops these
    non-events instead, HOLD would fall to about 113.

I have not seen the original engine's numbers, so the side-by-side comparison is for the caller to do.
