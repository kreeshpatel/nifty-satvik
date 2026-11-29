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

## Revision 2 (owner hold filter)

Built from the revised `SPEC.md` only, under the same do-not-read list. Run `python replica.py --rev 2` to
produce `replica_decisions_v2.csv` (3119 rows). The revision 1 path is still in the code: `python replica.py`
regenerates a `replica_decisions.csv` byte-identical to the first run. Data, window and lookback are unchanged.

### Counts (v2)

By rule: DIVIDEND 2810 · AUTO_APPLY 202 · HOLD 102 · PENDING 5 · total 3119

By classification: DIVIDEND 2810 · SPLIT 112 · BONUS 95 · RIGHTS 79 · DEMERGER 22 · SCHEME 1 ·
CONSOLIDATION 0 · CAPITAL_REDUCTION 0

| classification | AUTO_APPLY | DIVIDEND | HOLD | PENDING |
|---|---|---|---|---|
| BONUS | 93 | 0 | 0 | 2 |
| SPLIT | 109 | 0 | 0 | 3 |
| DEMERGER | 0 | 0 | 22 | 0 |
| SCHEME | 0 | 0 | 1 | 0 |
| RIGHTS | 0 | 0 | 79 | 0 |
| DIVIDEND | 0 | 2810 | 0 | 0 |

### What changed from v1, row by row (outer join on symbol, date)

| v1 | v2 | rows | why |
|---|---|---|---|
| OTHER HOLD | (no decision) | 264 | AGM, EGM and buyback subjects are now NONE |
| OTHER HOLD | DIVIDEND | 21 | a separate AGM/EGM row used to outrank the dividend (OTHER 3 < DIVIDEND 4); NONE (9) now ranks below DIVIDEND |
| (no decision) | DIVIDEND | 189 | same masking as the row above, on days with |g - 1| <= 0.02 |
| (no decision) | RIGHTS HOLD | 21 | RIGHTS now always HOLDs; these days had |g - 1| <= 0.02 |
| unchanged | unchanged | 2885 | BONUS, SPLIT, DEMERGER, SCHEME and DIVIDEND rows keep identical rules and factors |

So v1 hid 210 dividend days behind a same-day AGM/EGM row. Revision 2 removes this as a side effect of moving
NONE to the bottom of the priority list.

The v1 float-boundary row (SHREERAMA 2024-08-29, OTHER, |g - 1| = 0.02 exactly in decimal) is now NONE, so it no
longer produces a decision. Revision 2 has no float-sensitive boundary left: only the 0.15 and 0.20 tests remain,
and no row sits near either.

### New ambiguities in Revision 2

1. **CAPITAL_REDUCTION and CONSOLIDATION with no exchange row.** Only BONUS/SPLIT get a missing-g decision. Both
   capital reductions in the window have no row on the ex-date: MELSTAR 2024-08-16 (BZ trades on 08-12 and 08-19
   only) and EASTSILK 2024-11-22 (absent). Both therefore produce nothing, and the CAPITAL_REDUCTION count is 0.
   I read the spec literally. If missing-g rows for these kinds were meant to HOLD or PENDING, add 2 HOLDs.
   There is no consolidation in the window. The only one in the file is VERTOZ 2025-06-25.
2. **The rule 5 parenthetical against step 4.** The parenthetical says "AGM, EGM, interest, redemption ... never
   create an event", but step 4 comes first. So "Annual General Meeting/Dividend - Rs N" is a DIVIDEND (1057 such
   v2 rows). I applied the steps in their stated order and treated the parenthetical as describing step 5 only. If
   it were read as a veto on any subject containing those words, these dividends would disappear. No v2 dividend
   row's subject mentions interest or redemption: unit-trust distributions are not in EQ/BE/BZ.
3. **Consolidation is classed by keyword with no factor.** A consolidation such as "From Re 1 To Rs 10" is a
   reverse split with a computable factor of 10. The spec gives it HOLD and does not parse it, and I followed
   that. No such row falls in the window.
4. **The RIGHTS/OTHER threshold is gone.** RIGHTS now HOLDs even at g = 1. I took "always" literally, which adds
   21 rows.
5. **v1 ambiguities that still apply:** 1 (the strict `bonus A:B` reading; "Bonus Ncrps 1:116" is now NONE, and a
   loose reading would add +1 BONUS PENDING), 3, 4, 5, 6, 7, 9, 10 and 11. Ambiguity 2 (the 0.02 float edge) and
   12 (AGM/EGM handling) are resolved by the revision.
