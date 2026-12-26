# 0155: SL-10 ATR stop floor with an unchanged rupee-risk budget (DRAFT, UNSIGNED)

**Status: DRAFT, UNSIGNED, PARKED (owner, 2026-12-25).** RP-37 closed DONE (no-go). This draft is not on the January
signing list unless the swing book is kept at the RP-21 review. If revived, the owner's choices are fixed now: **cap**
the stop at 10% (not skip), **4 test runs, counter 3 → 7**, and open sealed data **only if it passes**. §8 decisions 2–4 are
answered by this.

**Nothing has been run for this pre-registration.** Revised 2026-12-25 on lead-quant's
review: the skip-or-cap rule, notional-cap risk, UNDERPOWERED versus KILL, the chosen arm, the P5/P6 units, the
receding target and P0.
- No counter has moved, and no sealed slice has been opened.
- Standing counts at drafting: **screens 25 · sealed opens 4 · n_trials 3** (lifetime N = 141 by ledger,
  `nq.validation.dsr.lifetime_n_trials()`).
- Written 2026-12-25 for the owner's January review (RP-37; registry SL-10, `forward/strategy_lab/registry.yaml`).
- The measurement that motivates it is `diagnostics/research/2026-12_rp37_stop_floor/` (METHOD committed before
  compute). That measurement is description, not evidence for a pass: the live permutation p is about 0.29.

**Tier:** 3 · CONFIRM if signed (`docs/PROCESS_TIERS.md`). It changes how the live swing book sets its stop and
size, so any adoption also needs the owner's named live-change go-ahead (CLAUDE.md, 2026-11-29).

**Counter, if signed.** `n_trials` 3 → 7 (three floor arms plus one sizing-control arm; lifetime 141 → 145). The
increment is its own commit, after the owner signs §9 and before any run. Whether the confirm also spends a sealed
open (4 → 5) is a separate owner decision (§8).

## 1. Hypothesis

On the live swing rule, setting the stop distance to max(card stop distance, k × weekly ATR13) and cutting shares so
the rupee risk per trade is unchanged gives a better after-tax Sharpe than the current rule, at an equal or
shallower weekly 156-week p95 drawdown. The reason given: stops inside one week's normal range are hit by noise,
which F0143 ("R denominator problem") and the live record (30 of 49 stops inside 1 ATR) point at. This is not an
edge claim.

## 2. The rule (fixed now)

- **ATR13.** Weekly true-range ATR(13) over the completed ISO weeks strictly before the entry week
  (`scripts/call_metrics.py:416-434`). The same function the live `atr13_signal` uses.
- **Stop.** stop distance d = max(entry − card stop, k × ATR13). The stop price is entry − d.
- **The 10% stop cap is OPEN, and the owner decides it before signing (§8, decision 4).**
  - **Skip:** a trade whose k × ATR13 > 10% of entry is not taken. Lead-quant measured, on 2019-24 entries, that
    this removes **4.6% / 25% / 47%** of entries at k = 0.75 / 1.0 / 1.25. That turns the floor into a filter on
    high-volatility names, and it muddles the stop effect, P4 and P6.
  - **Cap:** d = min(d, 10% of entry). This keeps every trade, but the floor binds less in high-volatility names.
  - If skip is chosen, the skip share per arm is reported, and P4 is read only with it.
- **Size.** shares = min(floor(budget ÷ d), 20%-notional cap), with budget = 1.0% of book equity in hybrid-R
  rupees.
  - **Rupee risk is unchanged only where the notional cap does not bind.** Every live position sits at the 20% cap
    (`size_pct_book`). A stop under about 5% stays notional-capped even at a 1% budget, so widening it there **adds**
    rupee risk.
  - The per-trade rupee risk before and after is reported, never re-scaled.
  - This is the 0152 interaction. It is only partly answered here, and §5 P2 is the guard.
- **Target.** The first partial at +2R is on the floored unit d, not on the card distance. This pushes the target
  further away wherever the floor binds, and a target set further away was F0106's own root cause. The share of
  trades that reach +2R, per arm against the baseline, is reported (§6).
- **Arms (one family).**
  - **k ∈ {0.75, 1.0, 1.25}.**
  - **C0** = the 1.0% hybrid-R budget with the current card stop. This sizing control separates the stop effect
    from the ST-20 sizing effect.
  - The baseline is the current live rule.
- **Uncounted PBO neighbourhood:** k ∈ {0.8, 0.9, 1.1, 1.2}. Reported, never adopted (the 0001 precedent).

## 3. How this differs from F0106 / KILL-06 and 0152

- **F0106** (`research/findings/0106-widenstop-swing.md`) widened **every** stop by 20% (about 14% → 17%) on the
  frozen 0094 book. ΔSharpe −0.347 [−0.72, +0.11]. KILL (epoch 2026-07, 0094 book), not re-tested under the current
  harness.
- **This rule** moves only the stops that sit **inside one week's normal range**: 30 of 49 live, and the share on the
  substrate is in the measurement. It leaves the rest alone, on the current live configuration.
- Correction: the registry line "KILL-06 (wider stop, size not cut)" is wrong. 0106 did cut size. It is corrected in
  the same PR as this draft.
- **0152** (withdrawn) floored stops at 8% of entry. Its gain was an interaction of stop and target, with the
  notional cap binding, so shares did not change.
  - Its reopening rule asks for "a reason to believe the interaction is structural, not a different floor number".
  - The answer offered here: the floor is in ATR units, not percent; size is cut toward an unchanged rupee budget;
    and C0 isolates the sizing effect. This answers the objection only partly: where the 20% notional cap binds,
    size is not cut and rupee risk rises (§2).
  - If C0 explains the gain, the floor is not adopted.
- What it shares with F0106: a target that recedes with the stop (§2). That is not answered by design, only measured.

## 4. Data, window and harness

- **Exploration and fit (dataset A).** 2017-01..2024-06, with 2019-01..2024-06 primary. Corrected universe on pinned
  `data/ohlcv.pkl` (f8625a8f) and `data/ohlcv_backfill.pkl` (9ebbe448), PIT membership gate.
- **Ensemble.** 20 paths, paired (`nq/lab/ensemble.py:221` `replay_ensemble`, `:265` `compare_ensembles`), seed
  `E.DEFAULT_SEED`.
- **After tax.** The RP-04 method (`pipelines/diagnostics/explore_rp04_after_tax_2026_12.py`).
- **Drawdown.** Weekly 156-week p95, block bootstrap (`pipelines/diagnostics/diag_sizing_cluster_2026_12.py:303`).
  Monthly figures are labelled and never used for pass or fail.
- **Sub-periods.** Continuous slices of one full run (`nq.runner.research.evaluate_overlay`).
- **Anchor first.** The card-stop substrate after-tax CAGR (RP-04 D4 18.28%, corrected engine, pre-guard). If it
  does not reproduce, stop.
- **Confirm (only if the owner opens it).** Sealed slice B, 2024-07-01..2026-06-30, one run of the chosen k, no
  retune.

## 5. Pass, kill and underpowered (fixed now)

**Chosen arm.** Fixed now: **k = 1.0**. The other two arms test the plateau only; they are never adopted on their
own. Picking the best arm after the run would be a search.

**Pass** (all required):

| # | bar |
|---|---|
| P0 | reported first: the baseline's own deflated Sharpe at lifetime N. If the baseline fails it, P3 cannot be met by any risk control, and the report says so before any arm is read |
| P1 | k = 1.0 beats the baseline on after-tax Sharpe, paired across 20 paths: **p5 of ΔSharpe > 0** |
| P2 | weekly 156-week p95 drawdown equal or shallower (within 0.5pp counts as equal) |
| P3 | deflated Sharpe at **lifetime N** (145 or 144 after the increment, §8) > 0.95, with the post-reset N reported beside it |
| P4 | plateau: the point ΔSharpe at k = 0.75 and k = 1.25 each within 0.10 of k = 1.0, or monotone in k; no PBO-neighbourhood point (0.8/0.9/1.1/1.2) of opposite sign to k = 1.0 |
| P5 | k = 1.0 beats **C0**, paired: **p5 of Δ(arm − C0) Sharpe > 0** |
| P6 | top-tenth winners, in **hybrid R**: the count of trades above the baseline's 90th-percentile hybrid R falls by at most 1 |

**Kill:** point ΔSharpe ≤ 0 and p95 < 0. Or a p95 drawdown more than 0.5pp deeper. Or C0 ≥ the arm at the point
estimate with Δ p95 < 0. Or more than 1 top-tenth winner lost.

**MIXED** (no adoption, not a kill): P1 passes but any of P2–P6 fails. Reported with the failing bar named; it
closes nothing and is not retuned.

**UNDERPOWERED** (a first-class outcome, never a kill): the ΔSharpe band [p5, p95] straddles 0. The instrument's
half-width is about 0.59 (`n_trials.json` `_reset`), and 0152's stop-only test gave p5 −0.20, so this is the likely
outcome. It closes nothing, and nothing is retuned toward a pass.

## 6. What must be reported whatever the outcome

- Share of trades floored.
- Share skipped by (or capped at) the 10% cap, per arm.
- Share of trades reaching +2R, per arm against the baseline.
- Per-trade rupee risk before and after, and the share where the notional cap binds.
- Median stop % before and after.
- Mean R and mean rupees per stop-out.
- The gap-through share (< −1.3 and < −1.0), in designed R and in hybrid R, out of all losses and out of stop exits.

## 7. Artifacts to rule out

- Mixed R conventions.
- Notional-cap binding.
- The 10% stop cap.
- Open trades at the cut.
- Single path (answered by the 20-path ensemble).
- Dividend-adjusted price basis (FAULT_REGISTER row 28).
- Sector-crowded weeks, using the measurement's crowding variants.

## 8. Owner decisions before signing

1. Sign or not (January).
2. The arm count. Recommended: 4 (three k plus C0), n_trials 3 → 7. The mind-map says the 1% hybrid budget is "not a
   separate trial", so not counting C0 (3 → 6) is defensible; the safer count is 7.
3. Whether a sealed open (4 → 5) is spent on a confirm.
4. Floor against the 10% stop cap: skip or cap (§2). Skip removes up to 47% of entries at k = 1.25.

## 9. Signature

Unsigned. Signed by: ______ on ______. The counter increment follows in its own commit.
