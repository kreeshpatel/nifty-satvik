# Pre-trade grade in SHADOW (IDEA-27, Build track item 5) — METHOD (committed before any outcome is read)

**Class: ENGINE (shadow) with a MEASUREMENT report.** Owner-only display. The grade never skips, resizes or reorders
anything the live scan does. No trial counter moves, no screen row, no sealed read. **Standing counts: screens 25 ·
sealed opens 4 · n_trials 3** (`diagnostics/research/n_trials.json`, `diagnostics/research/label_screen_ledger.md`).

**Goal line.** ROADMAP "Build track" item 5. A pre-trade grade shown to the owner beside each new card starts a
26-week shadow record of whether a 7-factor risk grade separates winners from losers out of sample. That record is
the only route by which a grade could ever earn a role in the 70/30 system. Until then it changes nothing.

**Prior (program-laws, wall I).** Five instruments found that entry quality is not visible before entry on this
44-week-SMA touch funnel. The expected result here is a **flat** reliability table. A flat table is a valid outcome
and is reported as such. Nothing is retuned towards separation.

**Outcome blindness.** This note is written and committed before any outcome (R, win/loss, exit) of any trade is
read for this study. Disclosure: while locating the trade ledger, its first two data rows (two 2017 trades) were
printed once, R visible. No other outcome has been seen. The cut-offs below are fixed numbers chosen a priori. They
were not fitted to factor distributions or to outcomes. If a factor puts more than 90% of fit signals in one score,
that is reported, and the cut-off is **not** changed.

---

## 1. Population, windows and the holdout rule

- **Ledger.** `research/substrate/tv_review/all_trades_uncapped.csv`: the live config (Grade-A top-5 CRS per week,
  `LIVE_DISCIPLINE`, P2 exit), uncapped, from `pipelines/report/export_all_trades.py`.
  - **Anchor:** the file must hold **971** rows (`diagnostics/research/2026-12_usage_lists/README.md`,
    `forward/FAULT_REGISTER.md` row 22). The count is checked before anything else. If it differs, stop.
  - Rows with `entry_date` after 2024-06-30 are dropped at load, before any column other than `entry_date` is used.
- **Fit window:** trades with `entry_date` in 2017-01-01..2023-12-31.
- **Reliability window:** trades with `entry_date` in 2024-01-01..2024-06-30.
- **Signal date** = the row's `signal_week`, the setup week's last session (a Friday, or the Thursday of a
  holiday week). Every factor uses only data dated on or before the signal date.
- **Holdout.** No price, event or outcome after 2024-06-30 is used. Raw NSE data is read from the main checkout
  (`NQ_ROOT`, default `C:/nifty-satvik`) and never committed.

## 2. Outcome

- **Hybrid R** (`scripts/call_metrics.py:434-437`, `apply_hybrid`; IDEA-26):
  `r_hybrid = R × (entry − stop0) / max(entry − stop0, 1.0 × weekly ATR13 at the signal week)`.
- The scale factor is strictly positive whenever `entry > stop0`, so **sign(r_hybrid) = sign(R)**. The win label
  therefore needs no ATR: **y = 1 if R > 0, else 0** (R = 0 is a loss).
  - R is the ledger's own realised R, the engine's net R including partial exits (the `R` column).
- **Trades still open at the cut** (`exit_date` after 2024-06-30) have a ledger R that uses post-cut prices. Their R
  and exit price are **not read**. Their label is marked at the cut:
  - y = 1 if the last vendor close on or before 2024-06-28 is above the entry (fill) price, else 0.
  - This ignores any partial exit taken before the cut [assumed]. It is reported as a separate count.
- `exit_date > 2024-06-30` is used only as the boolean "still open at the cut", which is known at the cut.

## 3. The seven factors

Every factor scores **0, 1 or 2; 2 is the favourable (lower-risk) side.** A factor whose input is missing or does
not cover the signal date scores **1 (unknown)** and is listed in `missing`. All windows end on the signal date,
inclusive. The implementation is `nq/risk/pretrade_grade.py`. Daily bars are the vendor OHLCV (`data/ohlcv.pkl`,
then `data/ohlcv_backfill.pkl` for a name the first lacks). Weekly bars are ISO weeks: weekly close = the last daily
close of the week, weekly low/high = the min/max of the daily lows/highs.

**Card geometry at the signal date** (used by F3). It is rebuilt exactly as `scripts/run_bhanushali_cron.py:850-856`
builds the card:
- lo / hi = the signal week's low / high; cur = the signal-date close;
- entry = cur if lo < cur < hi, else (lo + hi) / 2;
- stop = max(lo, 0.90 × entry).

A live call uses its own `card_entry` and `stop`.

### F1. Extension over the 44-week SMA, against the stock's own 52 weeks

- ext_w = C_w / SMA44_w − 1, where C_w is the weekly close of week w and SMA44_w the mean of the 44 weekly closes
  ending at week w.
- ext_t = ext at the signal week. Reference = ext_w for the 52 weeks before the signal week (t−52..t−1). At least
  26 valid values are needed, else unknown.
- pct = share of the reference values strictly below ext_t.
- **Score:** 2 if pct ≤ 1/3; 1 if 1/3 < pct ≤ 2/3; 0 if pct > 2/3.

### F2. Stop overshoot (gap-through count)

- A session s is a **gap-through** when the prior session's close was at or above the previous completed ISO week's
  low, and the open of s is below it: `Close[s−1] ≥ Lw(s)` and `Open[s] < Lw(s)`. Lw(s) = the low of the last
  completed ISO week before the week of s. This is the engine's stop reference, a weekly low, being gapped through
  at the open.
- Count over the trailing 252 sessions ending on the signal date. At least 126 sessions are needed, else unknown.
- **Score:** 2 if count ≤ 1; 1 if 2 ≤ count ≤ 4; 0 if count ≥ 5.

### F3. Liquidity against the position the live sizing would give

- Position (₹) = `nq.risk.sizing.size(...)["inr"]` with:
  - equity = ₹10,00,000 (`call_metrics.EQ0`, the shadow-sizing base);
  - heat cap off, as `scripts/shadow_sizing.py` standalone;
  - the liquidity cap not applied, because it is the quantity under test (`median_traded_value_20=None`);
  - entry and stop = the card geometry above;
  - ATR13 = the weekly true-range ATR(13) over the 13 completed ISO weeks ending with the signal week
    (`call_metrics.weekly_atr13_at` definition).
  - The position is min(1% × equity / hybrid R unit, 20% × equity / entry), floored to whole shares.
- MTV20 = the median of Close × Volume over the 20 sessions ending on the signal date. Fewer than 20 sessions, or
  no position, means unknown.
- ratio = position ₹ / MTV20.
- **Score:** 2 if ratio < 0.001 (0.1%); 1 if 0.001 ≤ ratio < 0.005; 0 if ratio ≥ 0.005 (0.5%).

### F4. Event risk in the buy window

- The source is the NSE daily PR zip's `Bm*.txt` (board-meeting intimations announced that day: symbol, meeting date,
  purpose). The zips are in `NQ_ROOT/.cache/bhavcopy/raw/pr_YYYYMMDD.zip`.
- **Point in time:** only zips dated on or before the signal date, in the 90 calendar days before it.
- Buy window = the sessions after the signal date up to signal date + 7 calendar days (the card's
  `buy_window_until`).
- A results meeting is one whose purpose contains "result" (case-insensitive), as in
  `scripts/eod_risk_scan.py:results_from_bm`.
- **Score:**
  - 0 if a results meeting date falls in the buy window;
  - 1 if only a non-results meeting falls in it;
  - 2 if no meeting falls in it.
  - **Coverage:** the zips start 2019-01-01. A signal date before 2019-02-01 has no coverage and scores 1 (unknown).
    So does a live run where no zip is readable.

### F5. Crash history

- **Lower-circuit lock** on session s: `High == Low == Close` (relative tolerance 1e-6) and
  `Close ≤ prev_close × (1 − 0.019)`. The second test means a down move of at least the smallest NSE band (2%),
  less rounding. It also excludes stale repeated bars, which carry no move.
  - locks = the count over the trailing 252 sessions ending on the signal date.
  - Source: the vendor daily bars, in research **and** live, so both read the same definition.
  - **Deviation from the owner's wording, stated:** the request names the bhavcopy. The bhavcopy starts 2019-01-01,
    so it cannot cover 2017-18 fit signals. It is also not available to the Saturday Actions scan, which carries
    only the vendor OHLCV cache. One source on both sides avoids a train/serve skew. The bhavcopy is used as a
    cross-check: lock agreement on fit signals whose 252-session window lies wholly inside 2019-01-01..2023-12-31.
- **Surveillance stage:** long-term ASM, or any GSM, in force at the signal date.
  - `results/surveillance_record.json` is **current-only**: its lists start 2026-12-02 and its bands 2026-11-23. It
    is used for live cards only: the latest list dated on or before the signal date and at most 7 days old. A name
    is flagged when `asm_lt` ≥ 1 or it is in `gsm`.
  - **History** uses `NQ_ROOT/data/asm_events.parquet` (ASM circulars from 2019-01-01; combined stage code, 2x =
    long-term stage x). In force = the latest event with circular date ≤ the signal date; flagged when the
    stage ≥ 21.
  - GSM has no history source, so it is never flagged in research [stated skew; live already refuses GSM fills].
  - Research coverage starts at signal date 2019-01-02.
- **Score:**
  - 0 if locks ≥ 2, or the surveillance flag is set;
  - 1 if locks == 1, or (locks == 0 and the surveillance source does not cover the date), or the lock count is
    unknown (fewer than 126 sessions);
  - 2 if locks == 0, the date is covered, and there is no flag.

### F6. Portfolio fit (same-cluster names already open)

- **Cluster** = the point-in-time peer cluster of `pipelines/diagnostics/diag_sizing_cluster_2026_12.py:124-140`
  (`Clusters.of`). It is `NQ_ROOT/data/peer_clusters.parquet` at the latest `month_end` strictly before the signal
  date. The file starts 2017-10-31, so earlier signals are unknown.
- **Open names** = the other positions of the same book open at the signal date (entry_date ≤ signal date <
  exit_date, or no exit yet):
  - in research, the uncapped ledger above;
  - live, the call record (`results/issued_calls.json`, FILLED/EXITED rows), the same uncapped signal ledger the
    cards follow.
- **Live, the clusters come from a committed derived snapshot:** the latest `month_end` (2026-06-29) symbol→cluster
  map, written to `diagnostics/research/2026-12_pretrade_grade/peer_clusters_latest.json`. That parquet is not in
  the Actions checkout. The snapshot is point-in-time valid for every live date.
- n = the open names in the candidate's cluster.
- **Score:** 2 if n == 0; 1 if n == 1, or the candidate's cluster is unknown; 0 if n ≥ 2.

### F7. Overlap with the Nifty Midcap150 Momentum 50 (the mission benchmark)

- The source is `diagnostics/research/2026-12_sizing_cluster/inputs/ind_niftymidcap150momentum50_list.csv`: the
  current 50 constituents, downloaded 2026-11. **No point-in-time constituent history exists in the repo.** The index
  launched in August 2022, and its pre-December-2022 history is back-calculated
  (`diagnostics/research/2026-11_data_readiness_v2.md:205`).
- **Label: [assumed current constituents].**
- **What this does to the backtest:**
  - Today's list holds names that trended in 2025-26. Scoring a 2017-23 signal against it is **look-ahead**. It
    marks names that later had momentum, whether or not they were constituents then.
  - Any fit-window association of F7 with the outcome is therefore not evidence. It is reported but must not be read.
  - Live, the factor is point-in-time only while the list is current. The list is refreshed by hand (semi-annual
    reviews, June and December).
- **Score:** 0 if the name is in the list (the trade duplicates the benchmark the system must beat); 2 if not. No
  factor value 1 except unknown (an empty ticker).

## 4. Score, grade and probability

- **Score** = F1 + … + F7, equal weights, range 0–14.
- **Grade:** **A** 11–14 · **B** 9–10 · **C** 7–8 · **D** 0–6.
- **p_win(grade)**, fitted on the fit window only:
  - p_g = (wins_g + 2·b) / (n_g + 2), where b = the fit-window win rate (wins / n over all fit trades).
  - This is a base-rate prior worth 2 trades. A grade with no fit trades gets b.
- The table is frozen in `diagnostics/research/2026-12_pretrade_grade/grade_table.json`. Live and backfilled calls
  read it. It is never refitted on live data.

## 5. Reliability and Brier score (reliability window only)

- **Reliability table:** per grade, n, predicted p_g, and the observed win rate on 2024-01-01..2024-06-30.
- **Brier score:** BS = (1/N) Σ_i (p_i − y_i)², over the N reliability trades, p_i = p of trade i's grade.
- **Base-rate Brier:** the same with p_i = b for every trade. Brier skill = 1 − BS / BS_base.
- **Dependence.** Trades in the same signal week share the market, and holding periods overlap. No independence is
  assumed for uncertainty. A 95% interval for BS − BS_base comes from a **block bootstrap over signal weeks**
  (resample signal weeks with replacement, all trades of a drawn week together, 2,000 draws, seed 0).
- The fit-window (in-sample) table and Brier are reported beside it, labelled in-sample.
- The reliability window is small (an expected ~57 trades). A table that cannot separate the grades is reported as
  UNDERPOWERED, not as a finding.

## 6. Shadow wiring and backfill

- `scripts/issued_calls.py` `build_record` adds owner-only fields to every row that lacks them, computed at the
  row's `issued_date` from data on or before it:
  - `shadow_grade`, `shadow_p_win`, `shadow_grade_score`, `shadow_grade_factors`, `shadow_grade_missing`,
    `shadow_grade_source`.
  - A row that already carries a grade keeps it (frozen at first computation).
- The API strips every `shadow_grade*` / `shadow_p_win*` key for non-admins (`dashboard/backend/routers/signals.py`),
  beside the SYS-04 strip.
- Nothing in the scan reads these fields. A failure costs the shadow fields, never the scan.
- **Backfill.** The 51 existing calls are graded at their `issued_date` with `shadow_grade_source = "backfilled"`,
  using local data on or before each date. Pattern: `pipelines/diagnostics/backfill_shadow_sizing_2026_12.py`. Every
  other field is asserted byte-identical before the file is written.

## 7. Artifact risks named in advance

1. **F7 look-ahead** (current constituents), above.
2. **Coverage-driven unknowns.** F4 is unknown before 2019-02. F5's surveillance part is unknown before 2019-01. F6
   is unknown before 2017-11. Each unknown scores 1, so early signals drift toward the middle grades. The share of
   unknowns per factor per year is reported.
3. **Marked-at-cut labels** for trades open on 2024-06-30. Their count is reported, and the reliability table is
   repeated on closed-only trades.
4. **Dependence:** overlapping trades and same-week clustering (block bootstrap).
5. **Small reliability sample:** UNDERPOWERED is a first-class outcome.
6. **Train/serve skew live:**
   - F4 needs the PR zips, which the Actions scan does not carry, so live F4 reads unknown unless a local cache is
     present;
   - F5's surveillance part reads the current-only record live and the ASM history in research.
   - Both are stated; neither changes any live action.
