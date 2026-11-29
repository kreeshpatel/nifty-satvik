# 0154 — Capital governor: evidence-based allocation, posterior-capped sizing, drawdown steps, tax-aware loss booking

**Status: DRAFT. To be signed by the owner at the January 2027 review. Nothing in this file may be run as a screen
or a trial before that signature, and the spike gate (§g) must pass first.**

**Written:** 2026-11-29, before any governor rule has been computed on any data. No backtest, screen or replay was
run to write it; every threshold below was chosen from the mission's constraints and the cited findings, not from
results.

**Mission line.** The mission caps the worst drawdown at −25% and allocates core capital to the index fund when no
strategy earns it. This file states, before any test, how capital would move between the forward-proven strategies
and the 60/40 core, and how exposure would step down in a drawdown.

**Standing counts at drafting:** screens 25 · sealed opens 4 · n_trials 3. These were read from
`diagnostics/research/label_screen_ledger.md` and `diagnostics/research/n_trials.json`. A DRAFT increments nothing.
At signature the governor is **one trial** (§f): n_trials 3 → 4, in its own commit, before the run.

## Registry confrontation (cite and narrow; none re-tested under the current harness)

| Prior | Verdict as recorded | What this design takes from it |
|---|---|---|
| `research/findings/0033-bhanushali-weekly-regime.md` (pre-reg 0090) | KILL (old epoch, weekly book): a market-regime **entry** filter cut CAGR 4.8pp (to +7.0%) and did not fix the drawdown (MaxDD −55.6%); it blocked recovery entries while the loss came from positions already open | The governor scales **total** exposure, existing positions included, and has a fixed re-risking rule; §c adds a recovery-capture test so it cannot repeat the "blocks the rebound" pattern |
| `research/findings/0095-voltarget-swing.md` (pre-reg 0095) | KILL (old epoch, swing book): vol-target de-grossing; the freed cash was redeployed into weaker names | Cash freed by the governor goes to the **60/40 core**, never to lower-ranked candidates |
| `research/findings/0135-reactive-gates.md` | No trial; every reactive gate cost CAGR (no gate 5.09% / −47.8%; Nifty 10-month SMA 4.40% / −40.9%; clairvoyant ceiling 11.65% / −29.9%) | The kill rule (§c) prices CAGR directly: a drawdown cut bought with more than 1pp/yr of after-tax CAGR is a KILL |
| `research/findings/0134-market-state-screen.md` | Screen underpowered; nine market-state fronts, all null | The governor reads **only the book's own** NAV and forward record; it uses no market-state signal |
| `diagnostics/research/diagnosis/2026-11-02_problem1_throttle_bound.md` | BOUND (live book, train): an entry throttle works as a risk dial (MaxDD −13.5pp) at about −0.1 Sharpe | Evidence that a dial can cut drawdown; the question here is the price in after-tax CAGR on the combined book |
| `research/findings/0003-kelly-sizing-analysis.md` | DECIDED: do not build a Kelly sizer; Kelly is useful as a ceiling; the book already sits near quarter-Kelly (k ≈ 0.18–0.22) | Kelly enters **only as a ceiling** on the existing sizing (§b); it can lower risk per trade, never raise it above today's limits |
| `research/findings/0004-conviction-sizing-c3.md` | KILL: conviction sizing hurt on every axis | No per-trade conviction tilt; one posterior per strategy |

**Correction to the brief.** The brief cites findings 0117 and 0147 as disposition-effect evidence. They are not:
0117 is "post-entry domain is hindsight-only" and 0147 is "beyond-stop slippage is 37% of the loss". The repo has no
internal disposition-effect finding. §d therefore rests on the external literature (Shefrin and Statman 1985, "The
disposition to sell winners too early and ride losers too long", *Journal of Finance*; Odean 1998, "Are investors
reluctant to realize their losses?", *Journal of Finance*) [assumed: cited from the literature, not measured here]
and on the repo's tax work (ADR-0007; `pipelines/diagnostics/explore_after_tax_comparison.py`,
`diag_tax_carryforward.py`; `forward/benchmark_60_40/taxlots.py`).

## a) Evidence-based allocator

**Strategies:** the momentum book (0001) and the swing book (the call record's capital book), as defined in the
mission's 70/30 blend (`pipelines/lifecycle/core.py:204`, `vol_target_blend`, 15% target). The core is the 60/40
forward benchmark (`forward/benchmark_60_40/`).

**Posterior on expectancy, updated weekly from the forward record only** (never from backtests):

- Swing: per-trade **net R** (after all charges and dividends; `results/issued_calls.json` `r_net`, the
  trade-accounting standard of 2026-11-29), closed trades only.
- Momentum: the 0001 record has weekly NAV, not trades. Its unit is the **weekly excess return over the 60/40 core**,
  annualised for the posterior.
- Model: normal likelihood with known variance per observation, σ² = max(sample variance, floor²); floor 1.0R
  (swing) or 10%/yr annualised (momentum). Normal prior **centred at 0**, prior sd τ = **0.25R** (swing) or
  **5%/yr** (momentum). That is shrinkage: with n observations of mean x̄, the posterior mean is
  μₙ = (n·x̄/σ²) / (1/τ² + n/σ²) and the posterior sd is σₙ = (1/τ² + n/σ²)^(−1/2).
- **P(edge > 0) = Φ(μₙ / σₙ).**

**Allocation function** (monotone, capped, fixed now). For each strategy s with mission share mₛ (momentum 0.70,
swing 0.30) of the risk sleeve:

- wₛ = 0 if P < 0.60;
- wₛ = mₛ × (P − 0.60) / (0.95 − 0.60) for 0.60 ≤ P < 0.95;
- wₛ = mₛ if P ≥ 0.95.

Two gates override the function (owner, 2026-11-29):

- **Readiness:** wₛ = 0 until strategy s has **at least 40 closed trades** in its forward record (the existing
  readiness gate, `scripts/bhanushali_review_scorecard.py:41` `READY_CLOSED`, prereg_swing.md §10.2). For momentum,
  whose record has no trades, the gate is 40 closed weekly rebalances.
- **Concentration:** wₛ ≤ **50% of capital** for any single strategy until it has completed **26 weeks of paper and
  a quarterly review**.

The remainder, 1 − Σ wₛ, goes to the 60/40 core. The function is non-decreasing in P and can never exceed the
mission's own share, so the governor can only hold **less** risk than the mission blend, never more.

## b) Sizing: fractional Kelly as a ceiling

For the swing book, the Kelly fraction of capital risked per trade on an R-multiple bet is f* ≈ μₙ / σ². The
governor sets the risk per trade to **min(0.25 × f*, 2%)**, then the existing cap applies: notional ≤ 20% of the
book per position (`LIVE_DISCIPLINE max_notional_pct`). With μₙ ≤ 0 the risk per trade is 0 (no new entries).
Consistent with finding 0003 ("do not build a Kelly sizer"; Kelly is useful as a ceiling), this is a **ceiling
only**: it can lower today's 2%-risk / 20%-notional sizing, never raise it (owner, 2026-11-29).

## c) Drawdown governor on the combined book (all thresholds fixed now)

Drawdown d = combined NAV / high-water mark − 1, read on each weekly close.

| d at a weekly close | Exposure multiplier on the risk sleeve |
|---|---|
| above −10% | 1.00 |
| −10% or deeper | 0.75 |
| −15% or deeper | 0.50 |
| −20% or deeper | 0.25 |

- **Stepping down** applies to total exposure, existing positions included: positions are trimmed pro rata at the
  next session's open; the freed cash goes to the 60/40 core.
- **Re-risking:** move up **one** step after **4 consecutive weekly closes** with d above the step's threshold
  + 5pp. For example, from 0.50 back to 0.75 needs four weekly closes with d above −10%. There is no jump of more than
  one step per four weeks.
- **Kill rule (fixed before any test).** On the combined book, with the governor ON vs OFF:
  - **KILL** if after-tax CAGR falls by more than **1.0 pp/yr**, measured as the median of the 20-path ensemble
    (`nq/lab/ensemble.py`) **and** on the stationary bootstrap (10,000 draws, mean block 8 weeks;
    `pipelines/diagnostics/explore_blend_drawdown_sizing.py:100` `boot_dd`). After-tax CAGR comes from the FIFO
    lot simulator (`explore_after_tax_comparison.py`, `config/tax_india_fy2627.yaml`).
  - **KILL** if the p95 156-week drawdown does not fall by at least **3.0 pp** on both.
  - **KILL (the 0033 pattern)** if, averaged over drawdown episodes deeper than −15%, the governed book captures
    less than **50%** of the ungoverned book's gain over the first 26 weeks after the trough.
  - **PROMOTE** only if none of the three fires on both the ensemble and the bootstrap. Promotion is to the
    26-week paper stage, never directly to capital.
  - **UNDERPOWERED** if fewer than **5** drawdown episodes deeper than −15% exist across the ensemble paths. The
    recovery-capture test is then unanswerable, and the governor is not promoted.

## d) Tax-aware loss booking

- Losses are realised when the engine's exit rules realise them, **never deferred** to avoid booking a loss (the
  disposition effect, §Registry).
- **March loss-harvesting defaults OFF** until CA question 5 (whether a same-week sale and re-purchase is
  recognised as a loss, with no wash-sale rule) is answered (owner, 2026-11-29). If the answer allows it, the rule
  below is switched on at a quarterly review, as a `rules_version` change.
- When switched on: between 1 and 31 March each year, an open position with an unrealised short-term loss may be sold
  and re-bought the next session **only** when that financial year has realised short-term or long-term gains for
  the loss to offset. The sale size is capped at the loss needed to offset those gains. India has no wash-sale rule
  [assumed; CONFIRM WITH CA].
- Set-off order follows `config/tax_india_fy2627.yaml`: STCL against STCG, then LTCG; LTCL against LTCG only.
  Carry-forward is 8 years (CONFIRM WITH CA).
- This rule changes no stop, target or entry. It is measured inside the same trial: after-tax CAGR with the rule ON
  vs OFF is reported, but the kill rule in §c binds on the combined governor.

## e) Decision log

`results/governor_log.jsonl`, **append-only**, one line per weekly decision:

```
{week, as_of, inputs: {per strategy: n, x̄, σ, μₙ, σₙ, P_edge}, nav, hwm, drawdown,
 decisions: {weights, core_weight, risk_per_trade, exposure_multiplier, harvest_sales},
 reasons: [text], confidence: P_edge per strategy, owner_override: null | {by, what, why}, rules_version}
```

- An owner override is recorded on the same line, with a reason; it never rewrites an earlier line.
- Rules (every number in §a–§d) change **only at a quarterly review**, by a new `rules_version` line and a
  committed amendment. A change between reviews is a protocol breach.

## f) Trial accounting

- **One trial:** n_trials 3 → 4 at signature, in its own commit, before the run. Family: "capital governor".
- Every parameter is fixed in this draft:
  - prior sd τ (0.25R; 5%/yr) and variance floors (1.0R; 10%/yr);
  - P thresholds 0.60 and 0.95, mission shares 0.70 and 0.30;
  - readiness gate 40 closed trades; single-strategy cap 50% until 26 weeks of paper and a quarterly review;
  - March loss-harvesting OFF until CA question 5 is answered;
  - Kelly fraction 0.25, caps 2% risk and 20% notional;
  - drawdown steps −10/−15/−20% with multipliers 0.75/0.50/0.25, re-risk after 4 weeks at +5pp;
  - kill thresholds 1.0pp, 3.0pp, 50% and 5 episodes.
- Nothing is re-tuned after the run. **UNDERPOWERED and KILL are first-class outcomes.**

## g) Gates before signature (not run; listed so they cannot be skipped)

1. **Spike gate** (`skills/pre-register` Step 1b): every numeric parameter above nudged ±10% and ±20% over the
   20-path ensemble. A parameter whose nudge flips the outcome table makes the rule un-registrable until it is
   re-specified.
2. **Anchors:** the harness reproduces one published number first. Candidates: 0001 = 21.73% / 1.130; frozen 0094
   ≈ 1.132 / 24.7% / −42.4%. If it does not match, stop.
3. **Independent re-derivation** of the decisive numbers by a blind replica from this spec alone, within 5%
   relative.

## What would make this wrong

- **Artifact 1:** the forward record is short, so the posterior sits near the prior and the allocator holds mostly
  60/40 by construction. A "lower drawdown" could then be just less exposure. The kill rule prices this through
  after-tax CAGR.
- **Artifact 2:** ensemble paths share history, and their drawdown episodes overlap. The episode count (UNDERPOWERED
  rule) and the stationary bootstrap guard this.
- **Artifact 3:** the step thresholds sit near the mission's −25% limit, so a single path can dominate. The p95 is
  taken over paths and bootstrap draws, not one path.
- **Artifact 4:** after-tax CAGR depends on the liquidation date's lot state. It is reported both with and without
  end-of-window liquidation.

## Reproduction

At signature, the run script and its inputs are named here with their commit hashes; until then this section is
empty by design.
