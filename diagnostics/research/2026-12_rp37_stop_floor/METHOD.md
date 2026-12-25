# RP-37 stop floor: trade review measurement (METHOD, committed before any compute)

**Class.** MEASUREMENT plus an UNSIGNED draft pre-registration. Research freeze: no live change, no trial spent,
`n_trials` not touched. Standing counts at the start: **screens 25 · sealed opens 4 · n_trials 3**
(`diagnostics/research/n_trials.json`, `diagnostics/research/label_screen_ledger.md`).

**Goal line.** This measures whether stops set inside one week's normal range (weekly ATR13) explain the live
swing book's R losses, which bears on the mission's risk-adjusted return and the −25% drawdown limit. ROADMAP item
6 (risk manager) and P2 "fill-band and minimum-stop questions". Registry: this is **SL-10, the ATR-floor stop**
(`forward/strategy_lab/registry.yaml:116-125`). Owner research plan: RP-37 (`forward/owner/research-plan.md`).

**Ordering.** This file is committed before any number below is computed. Definitions marked **(owner)** are the
owner's words of 2026-12-25. Definitions marked **(plan)** come from lead-quant's plan of 2026-12-25, written
before any compute. Anything added after the first look is listed under "Added after first look", with its
reason, and counts toward multiplicity.

## 1. Live record (owner items 1, 4, 5)

- **Source (owner).** `results/issued_calls.json` as of 2026-12-24, pinned to commit **f6d57fc1** (read with `git
  show`, never the working-tree file). Rows with `state` FILLED or EXITED and a non-null `stop0`. Expected: 49 rows.
- **R (owner).** `r_hybrid` for EXITED, `r_now` for FILLED. **(plan)** All 49 rows also carry `r_hybrid`; the
  all-`r_hybrid` figure is reported beside the owner's mix, because `r_now` is designed R and inflates open R in the
  tight-stop group (artifact A1).
- `r_hybrid` = r_net × (entry − stop0) / max(entry − stop0, ATR13): `scripts/call_metrics.py:437-461`.
- **Rupees (owner).** `net_total_inr`, else `pnl_inr`.
- **Stop inside noise (owner).** (fill_price − stop0) / fill_price < atr13_signal / fill_price, i.e. stop distance
  smaller than 1 × weekly ATR13 at the signal week. ATR13 = weekly true-range ATR(13) over completed ISO weeks
  strictly before the entry week: `scripts/call_metrics.py:416-434`. A row with no `atr13_signal` is reported as
  "ATR unavailable" and left out of the split.
- **Fast stop-out (owner).** EXITED with `sessions` ≤ 11.
- **Permutation test (owner).** Statistic = mean R (stop ≥ 1 ATR) − mean R (stop < 1 ATR). The labels are
  shuffled 20,000 times (seed 20261225). One-sided p = share of shuffles with a difference ≥ the observed one.
  **(plan)** Two dependence checks are reported beside it, without replacing it:
  1. a permutation that shuffles within issue-week blocks;
  2. a bootstrap of the difference, clustered by ticker (10,000 draws).
- **Item 1 reproduction targets (owner).**
  - Closed: 25 trades, −28.95R. Open: 24 trades, +20.87R.
  - Stop < 1 ATR: 30 of 49, mean −0.25R, Rs −95,190. Stop ≥ 1 ATR: 19, mean −0.03R, Rs +15,623.
  - Fast stop-outs: 11, −12.6R, Rs −1,71,640; 10 of them have stop < 1 ATR; mean benchmark −1.4%
    (`bench_return_pct`).
  - Permutation p ≈ 0.29.
  - Any mismatch is reported with the cause; no target is tuned to.
- **Sector crowding (owner, item 4).**
  - Per `issued_date` (issue week): the number of calls in each `sector`, and the largest single-sector share.
  - Mean R of calls in weeks with ≥ 3 names in one sector, against the rest. A call is "crowded" when its own
    sector has ≥ 3 names that week.
  - Measurement only, for 0154. Expected: 15 of 49 Banking/Finance_NBFC.
- **Gap-through (owner, item 5).**
  - Among the closed losses (EXITED, R < 0): the share whose designed R (`r_net`, `scripts/issued_calls.py:765`)
    is worse than −1.3, and the mean realised loss in R.
  - **(plan)** The same figures at the ledger's −1.0 gap flag (`nq/brain/ledger.py:138-142`) are reported beside
    it. r_net includes costs, so −1.3 mixes gap-through with costs.
  - Expected: 11 of 25 closed losses.

## 2. Backtest substrate (owner item 2)

- **Substrate (plan).** The live swing rule with the card/record stop, the capped ₹10L book, one path:
  - produced by `pipelines/diagnostics/diag_card_stop_backtest_2026_12.py` with `stop_rule="card"`;
  - the same engine call as the committed `diagnostics/research/2026-12_card_stop_backtest/ledger_*_card.csv`;
  - re-run here only to keep the columns the committed CSVs dropped: `net_pnl` (rupees), sessions to exit, and
    ATR13.
  - A re-run of a committed measurement is not a trial.
- **Window (owner).** 2017-01..2024-06 only. The sealed slice starts 2024-07-01 (`nq/research/holdout.py`), and
  the run asserts its last bar ≤ 2024-06-30. **(plan)** 2019-01..2024-06 is reported as primary (CLAUDE.md: trust
  folds from 2019 only), with 2017-01..2024-06 beside it.
- **Universe.** The engine's PIT membership gate (`load_membership()`), the corrected universe on the pinned
  `data/ohlcv.pkl` (sha f8625a8f).
- **Split.** Stop distance (entry − stop0)/entry < ATR13/entry, ATR13 from the same function as live
  (`CM.weekly_atr13_at`). Not the engine's `_watr` and not `min_stop_atr20`.
- **Per side, reported:**
  - the share of trades;
  - mean R, and mean hybrid R;
  - median sessions to exit (NSE sessions, entry date to exit date, from the panel's own dates);
  - rupee P&L sum and mean (`net_pnl`);
  - open-at-cut trades (`eos`) separately.
- **Live versus history.** Each live figure is compared with the historical one. The live pattern counts as
  "historical" if the tight side's mean-R deficit has the same sign and at least half the live size in 2019-24;
  otherwise it is called a 2026 live-regime effect. Stop-width medians are quoted from the ledger: live 5.50%
  against 8.95% historical (`research/findings/0143-stop-width-r-denominator.md:135-141`), superseding F0143's first
  3.76% / 8.85%.
- **Anchor (rule 4), first.** Engine rule, fill guard off, 2019-24: after-tax CAGR **18.28%** (RP-04 D4,
  `diag_card_stop_backtest_2026_12.py:31,84-93`), within 0.05pp. If it fails, stop. Then the card rule's committed
  trade counts (104 trades for 2017-24) must match the committed CSV row for row (ticker, entry date, R).

## 3. Draft pre-registration (owner item 3): written, not signed, not run

The draft goes in `diagnostics/research/preregistry/` as SL-10's pre-registration, under the next free id, marked
UNSIGNED. Its counter increment happens only after the owner's signature, in its own commit. It must state:

- **The rule:**
  - stop distance = max(card stop distance, k × weekly ATR13);
  - size from the 1.0% hybrid-R budget, so rupee risk is unchanged;
  - +2R target on the floored unit;
  - k ∈ {0.75, 1.0, 1.25} pre-stated as one trial family.
- **The arms and their count (plan):**
  - Three k arms, plus a control arm "1.0% budget, current stop", so that sizing and stop are not confounded
    (ST-20).
  - n_trials goes 3 → 7, lifetime 141 → 145.
  - k ∈ {0.8, 0.9, 1.1, 1.2} is an uncounted PBO neighbourhood (the 0001 precedent).
- **Pass, all required:**
  - beats current at equal weekly 156-week p95 drawdown, after tax (block bootstrap);
  - deflated Sharpe at lifetime N (`nq/validation/dsr.py:46`), with the post-reset N beside it;
  - the 20-path ensemble (`nq/lab/ensemble.py:221,265`), paired, with p5 of ΔSharpe > 0;
  - a parameter plateau, monotone or flat across k;
  - no loss of top-tenth winners (SL-10 `must_report`).
- **Kill, written now:** p5 of paired ΔSharpe ≤ 0, or a deeper p95 drawdown, or non-monotone across k, or lost
  top-tenth winners.
- **Interactions to settle in the pre-reg (plan):**
  - the 10% stop cap against a 1.25 ATR floor: which wins;
  - the 20% notional cap, which binds on almost every position, so "rupee risk unchanged" must be defined against
    it.
- **Difference from F0106 / KILL-06 and 0152:**
  - F0106 widened every stop by 20% (about 14% → 17%) on the 0094 book (`research/findings/0106-widenstop-swing.md`).
  - SL-10's floor binds only on stops inside 1 ATR, on the current live configuration, and cuts shares.
  - The registry line "KILL-06 (wider stop, size not cut)" is wrong: 0106 did cut size. It is corrected in this PR.
  - 0152 (withdrawn) was a stop × target interaction with the notional cap binding. Its reopening rule ("not a
    different floor number") is answered by the share cut.

## 4. Dependence and overlap

- **Live.** 49 trades over about 25 issue weeks (measured afterwards: 19), overlapping in time and clustered by week and sector. Hence the
  week-block permutation and the ticker-cluster bootstrap. No significance is claimed from the plain permutation
  alone.
- **Backtest.** One capped path of about 100 trades, with overlapping holds. No p-value is computed on it. It is a
  description, compared in sign and size.

## 5. Artifact check (at least 3; each is ruled out or bounded in the results)

| # | how the result could be the method, not the market |
|---|---|
| A1 | mixed R conventions (r_now for open trades): reported all-r_hybrid beside it |
| A2 | dependent trades (same week, same sector): block permutation and cluster bootstrap |
| A3 | open trades counted at the cut (24 live, `eos` in the backtest): reported separately |
| A4 | the 10% stop cap compresses historical widths (38.5% of historical stops sit at the cap against 5.5% live): reported as the share at the cap per side |
| A5 | single capped backtest path: description only, no p-value |
| A6 | the hand-made, non-PIT sector map (`config.py`): crowding is labelled indicative |
| A7 | dividend-adjusted prices (FAULT_REGISTER row 28) shift ATR/price in ex-date weeks: those trades are counted |

## 6. Outputs

- `diagnostics/research/2026-12_rp37_stop_floor/results.json`, plus the backtest ledgers with the added columns.
- Script: `pipelines/diagnostics/diag_rp37_stop_floor_2026_12.py`.
- Independent re-derivation (rule 3): a `blind-replica` recomputes the item-1 live numbers from this spec alone.
  Both numbers are reported; more than 5% relative difference stops the report.

## Added after first look

- **Sector crowding variants (2026-12-25).** The owner's split (a call is crowded when ≥ 3 names share its sector
  that issue week) is empty on the live record: no week had ≥ 3 names in one sector. Three variants were added after
  seeing that, all on all-r_hybrid R, and they count toward multiplicity (measurement only):
  1. ≥ 2 names in one sector;
  2. Banking and Finance_NBFC merged into one financials group, ≥ 3 names;
  3. the same merged group, ≥ 2 names.

  Reason: the owner's concern is the 15 of 49 calls in Banking plus Finance_NBFC, which the hand-made sector map
  splits in two.
