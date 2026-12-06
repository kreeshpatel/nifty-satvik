# Pre-trade grade in SHADOW (IDEA-27, Build track item 5): report

> **Uninformative in backtest (Brier 0.2494 vs base 0.2518).** Owner decision 2026-12-06: merged as infrastructure.
> `shadow_grade` and `shadow_p_win` are computed silently each scan, as a free forward check, and are shown on no
> page, the owner's included. Factor 4 (results date) is sourced from the archives bm feed (#266) on the live scan.
> Factor 7 is unchanged: the factors were pre-stated, and nothing is edited after seeing results.
> The 2026-12-06 re-backfill covers all 53 calls. It used the live cache to 2026-11-27, so the two 2026-12-04 calls
> were graded on bars one week old.

**Class: ENGINE (shadow) with a MEASUREMENT report.** Owner-only display. Nothing the live scan does is skipped,
resized or reordered. No trial counter moves, no screen row, no sealed read. **Standing counts: screens 25 · sealed
opens 4 · n_trials 3.**

**Goal line.** ROADMAP Build track item 5. The grade starts a 26-week shadow record of whether a 7-factor pre-trade
risk grade separates winners out of sample. Only that forward record could earn it any role in the 70/30 system.

## 1. Method (fixed before any outcome)

[`METHOD.md`](METHOD.md), commit `04e3472`, committed before any outcome was read. The factors were computed and
committed in `ab682f4`, still before any outcome was read. The outcome step ran after that.

- **Factors:** `nq/risk/pretrade_grade.py`. Each factor truncates its data at the signal date and scores 0/1/2, with
  equal weights. The grade is A 11–14, B 9–10, C 7–8, D 0–6.
- **Outcome:** y = 1 if hybrid R > 0. The sign of hybrid R is the sign of the ledger R (`scripts/call_metrics.py:434`).
  A trade open on 2024-06-30 is marked at the 2024-06-28 close.
- **p_win:** p_g = (wins_g + 2b) / (n_g + 2), fitted on the 2017-01..2023-12 entries
  (`nq/risk/pretrade_grade.py:fit_table`).
- **Brier:** BS = mean (p − y)² (`nq/risk/pretrade_grade.py:brier`). The base rate uses p = b.
- **Uncertainty:** a 95% block bootstrap over signal weeks for BS − BS_base, 2,000 draws, seed 0.
- **Anchor:** the ledger holds **971** rows (`load_ledger` asserts it) [measured]. 713 rows enter on or before
  2024-06-30: 656 fit and 57 reliability. No row entered after 2024-06-30 is used.

## 2. Results

[measured, `report.json`, `grade_table.json`, `labels_per_trade.csv`, `factors_per_trade.csv`; built by
`pipelines/diagnostics/pretrade_grade_2026_12.py`]

**Reliability, 2024-01..2024-06** (out of sample, 57 trades; 34 of them marked at the cut):

| grade | n | predicted p_win (fit) | observed 2024H1 | observed, closed-only (n=23) |
|---|---|---|---|---|
| A | 33 | 0.510 | 0.636 | 0.462 (13) |
| B | 18 | 0.495 | 0.500 | 0.333 (9) |
| C | 6 | 0.474 | 0.667 | 0.000 (1) |
| D | 0 | 0.476 | — | — |

| | Brier | base-rate Brier | skill | BS − base, 95% block CI |
|---|---|---|---|---|
| 2024H1, all 57 | **0.2494** | **0.2518** | +0.010 | [−0.0062, +0.0012] |
| 2024H1, closed only (23) | 0.2487 | 0.2481 | −0.003 | [−0.0059, +0.0065] |
| fit, in-sample (656) | 0.2497 | 0.2499 | +0.001 | [−0.0013, +0.0009] |

- **Fit table** (in-sample): A 143 trades, 51.0% wins · B 281, 49.5% · C 192, 47.4% · D 40, 47.5%. The base rate
  is 49.1%.

**Reading.** The grade is flat [measured].
- The predicted spread is 3.5 points, from 47.4% to 51.0%.
- Every Brier interval spans zero, so there is no skill over the base rate.
- The 2024H1 sample is **UNDERPOWERED**: 57 trades, 34 of them marked at the cut, and no D.
- This is what wall I of `skills/program-laws` predicts: entry quality is not visible before entry on this funnel.
- The 2024H1 base rate (59.6% wins, all trades) is lifted by open trades marked in a rising market. Closed-only it is
  39.1%.

## 3. Artifact check

1. **Year confound in the in-sample gradient** [measured, added after first look; reason: the event and crash
   factors looked predictive in-sample]. F4, F5 and F6 are unknown (score 1) for 2017-18 signals, and 2017-18 trades
   won 36.1% against 53.1% for 2019-23 (155 and 501 trades). Within 2019-23 alone the grades are not monotone: A 52.1%
   (140), B 54.0% (224), C 51.2% (121), D 62.5% (16). The in-sample tilt is the coverage artifact named in METHOD
   §7.2, not a property of the market. **Not ruled out; it is the explanation.**
2. **F7 look-ahead** (current Momentum 50 list) [assumed current constituents]. In-index 55 fit trades won 50.9%,
   against 48.9% for the rest. It is reported and not read. 91.6% of fit signals score 2, above the 90% line in
   METHOD; the cut-off was left unchanged. **Stated.**
3. **Marked-at-cut labels.** 0 fit trades and 34 of 57 reliability trades are open on 2024-06-30. The table is repeated
   on closed-only trades above and does not change the reading. **Ruled out as the driver of the flat result.**
4. **Overlap and dependence.** The intervals use the signal-week block bootstrap. Trades overlap in time, so the
   effective sample is smaller than n. **Handled.**
5. **Lock source.** Vendor bars agree with the bhavcopy on 385 of 386 checked signals (`factors_summary.json`). The
   one miss is a renamed symbol. **Ruled out.**
6. **No-peek.** Every price factor is unchanged when bars after the signal date are appended or rescaled
   (`tests/test_pretrade_grade.py`). Board meetings filed after the date and clusters dated on or after it are unseen.
   **Ruled out by test.**

## 4. Shadow wiring and backfill

- `scripts/issued_calls.py:build_record` calls `scripts/pretrade_grade.py:apply_shadow_grade` after every live field
  is set. It writes `shadow_grade`, `shadow_p_win`, `shadow_grade_score`, `shadow_grade_factors`,
  `shadow_grade_missing` and `shadow_grade_source` on each new call, at its `issued_date`.
  - A graded call keeps its grade, frozen at first computation.
  - With no price data, nothing new is graded and the prior is carried.
  - A failure prints a warning and carries the prior. The scan itself is never touched.
- `dashboard/backend/routers/signals.py` strips `shadow_grade*` and `shadow_p_win*` for every non-admin.
- **Backfill** [measured, `backfill_report.json`, `backfill_per_call.csv`]: all **51** calls graded, marked
  `"backfilled"`.
  - Grades: **A 23, B 23, C 5**.
  - One call (HEG, not in the live cache) is unknown on its four price factors.
  - Inputs: the live cron OHLCV (sha256 `523aca00…`), 147 PR-zip days, ASM history to 2026-11-20, and the PIT
    clusters.
  - Every other field is asserted byte-identical before the write.

**Known live gaps** (train/serve skew, stated, no live action affected):
- **F4 needs the PR zips.** They are not in the Actions checkout, so new live cards read F4 as unknown (score 1)
  unless a fetch is provisioned.
- **F5's surveillance part** reads `results/surveillance_record.json` live (lists from 2026-12-02) and the ASM
  history in research. Locks use vendor bars on both sides.
- **The live OHLCV cache starts 2025-01** for most names. F1's reference window is therefore about 38–52 weeks
  live, against 52 in research (the ≥ 26 minimum holds).
