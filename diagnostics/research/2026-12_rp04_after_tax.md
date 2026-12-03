# RP-04 — after-tax by design — 2026-12

> **Correction (2026-12-03, addendum §0).** The D2–D4 trade-level engine skipped an FY's tax whenever 31 March was not a
> trading day (2018, 2019 and 2024). Fixed and recomputed: **D3 19.62% → 17.84%, D4 18.59% → 18.28%, D2 11.88% →
> 10.71%** (base branch). D1 has its own engine and is unchanged. This fix is also what reconciles D4's STCG/LTCG split
> with the replica. The tables below are corrected.

**Class: MEASUREMENT.** No trial counter moves, no sealed read, the holdout rule is unchanged (swing cut at
2024-06-30), no live change. **Standing counts: screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** RP-04 / SYS-08: the mission is judged after costs and Indian capital-gains tax. This shows how much
each design keeps, where the tax goes, and whether any tax lever is worth running.

**Files.**
- Method, committed before compute: [`2026-12_rp04_after_tax_METHOD.md`](2026-12_rp04_after_tax_METHOD.md) (`dbef034`).
- Script: `pipelines/diagnostics/explore_rp04_after_tax_2026_12.py`.
- Record: [`2026-12_rp04_after_tax/rp04.json`](2026-12_rp04_after_tax/rp04.json).

**Anchors (rule 4)** [measured]:
- 0001 gross run reproduces **21.73% / 1.13**;
- the #247 60/40 after-tax reproduces **15.75%**;
- the live swing book reproduces **Sharpe 1.025**.

**D1 equity share:** the weekly p95 = 25% (block 8) point for 50/50 Momentum 50 + Midcap 150 is 40.7%, rounded to
**40%** (recommendation G).

**Base branch:** Q5 = 30-day gap, Q6 = arbitrage taxed as equity, Q9 = 0% surcharge. Every CA branch is labelled
**[assumed]**.

## 1. Waterfalls (base branch)

pp/yr; after-tax CAGR is on the liquidation value. [measured, `rp04.json`]

| design · window | gross | − costs | − STCG | − LTCG | − cess / surcharge | **after tax** | ST share of gains | avg hold (days) |
|---|---|---|---|---|---|---|---|---|
| **D1** fund core 40% equity · 2006–26 | 12.39 | 0.27 | 0.00 | 0.72 | 0.03 | **11.37** | 0.1% | 3,708 |
| **D1** · 2017–26 | 13.21 | 0.27 | 0.02 | 0.94 | 0.04 | **11.94** | 0.6% | 1,685 |
| **D2** 25-name proxy, 40% + arbitrage · 2017–26 | 13.87 | 0.85 | 2.15 | 0.06 | 0.10 | **10.71** | 95% | 96 |
| **D3** 0001 as run · 2017–26 | 23.85 | 2.12 | 3.50 | 0.22 | 0.17 | **17.84** | 91% | 107 |
| **D4** swing as run · 2019–24 (holdout) | 21.58 | 1.11 | 0.97 | 1.13 | 0.09 | **18.28** | 37% | 184 |

**Range across CA branches** (after tax) [measured]:

| design · window | base | range | branches |
|---|---|---|---|
| D1 · 2006–26 | 11.37% | 10.66–11.37% | 12 |
| D1 · 2017–26 | 11.94% | 11.12–11.94% | 12 |
| D2 | 10.71% | 9.58–10.71% | 6; Q5 does not apply |
| D3 | 17.84% | 17.15–17.84% | 3 surcharges; no arbitrage leg, so Q6 does not apply |
| D4 | 18.28% | 17.94–18.28% | 3 surcharges |

The widest swing is Q6 (debt taxation of the arbitrage leg, −0.5 to −0.6pp for D1), then Q9 (−0.1 to −0.35pp).

**What the waterfalls say** [inferred]:
- **The fund wrapper (D1) loses about 1.0pp a year to cost and tax combined.** Almost all of it is LTCG on the
  annual rebalance; short-term gains are about 0% because the rebalance sells the oldest lots.
- **The same exposure held directly (D2) costs about 0.85pp more in trading** and turns almost every gain
  short-term. It ends **about 1.2pp below D1** after tax on 2017–26 (10.71 vs 11.94), with no gross advantage.
- **The active books (D3, D4) give up 3.3–6.0pp a year** between gross and after tax. 0001 is the worst: 91% of
  its gains are short-term.
- Windows differ: D4 is 2019–24 only, and D1's 2006–26 includes 2008. **Compare designs only on the 2017–26 rows**
  (D1, D2, D3).

## 2. Levers

pp/yr after tax, each alone, then all together. [measured, `rp04.json` `levers_pp`]

| design · window | branch | L1 12-month min hold | L2 annual ₹1.25L LTCG reset | L3 March loss harvest | all |
|---|---|---|---|---|---|
| D1 · 2006–26 | same-day buy-back | −0.02 | −0.08 | −0.11 | −0.08 |
| D1 · 2006–26 | 30-day gap (base) | −0.02 | **−1.23** | **+0.55** | +0.64 |
| D1 · 2017–26 | same-day | +0.09 | +0.09 | −0.05 | **+0.53** |
| D1 · 2017–26 | 30-day gap (base) | +0.09 | +0.09 | +0.78 | +1.30 |
| D2 · 2017–26 | — | +0.05 (40 exits deferred) | ≤ +0.45 (upper bound) | n/a (no holdings snapshot) | — |
| D3 · 2017–26 | — | +0.03 (44 exits deferred) | ≤ +0.29 (upper bound) | n/a | — |
| D4 · 2019–24 | 30-day gap | 0.00 (2 exits deferred) | ≤ +0.51 (upper bound) | +0.07 | — |

**Read the D1 30-day-gap rows with care** [inferred, from the same-day vs gap contrast]:
- In the 30-day branch, every harvest or reset parks the sold value in arbitrage for 4 weeks each March. That makes
  the March→April equity return part of the "lever".
- On 2006–26 this is −1.23pp for L2 and +0.55pp for L3: opposite signs from the same parking.
- **The same-day branch isolates the tax effect, and there the levers are about zero:** −0.11 to +0.09 alone,
  −0.08 / +0.53 together.
- **The 30-day numbers are a market-timing path effect, not tax value.** If the CA's Q5 answer is "30-day gap",
  the levers carry real timing risk with no expected tax gain.

**The two largest levers** (tax value):
- **D1 all levers together, 2017–26, same-day: +0.53pp/yr.**
- **L2 LTCG reset:** at most +0.45 to +0.51pp/yr for the active books. That is an upper bound: 12.5% × ₹1.25L a
  year, if enough long-term gains exist, which they mostly do not for D2/D3 (91–95% short-term).
- **No lever is worth more than about 0.5pp a year**, and none changes a design's ranking.
- **Replica caveat (§4):** the 30-day-gap lever values flip sign between implementations and are withdrawn as evidence. D1's L3 is not executable for funds, because units are redeemed oldest-first.

## 3. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **different windows per design** | not ruled out. Compare on 2017–26 only (D1, D2, D3). D4 cannot reach past the holdout. |
| 2 | **D2 is a proxy**, not a constituent replica | stated. Its gross is a momentum book's at 40%, not the index mix. |
| 3 | **0001 holding days are an upper bound** (top-ups keep the first entry date) | stated. The true short-term share is at least 91%. |
| 4 | **lever rule tolerance** (deferring exits; resets) | stated. L1/L2 are bounds on what the rules permit. |
| 5 | **FY-end proportional tax payment** (D2–D4) vs lot sales | stated. It slightly understates the drag where sales would realise more gains. |
| 6 | **30-day-gap path dependence** | **measured**: same-day vs gap differ by up to 1.2pp, a March-timing artifact. |
| 7 | **the D2 arbitrage sleeve** was untaxed in the first build | **fixed before reporting**: the sleeve is taxed at liquidation (LT as equity, slab as debt). D2 base 11.80 → 11.88 then (and 10.71 after the addendum §0 fix); the debt branch now moves. |

## 4. Independent re-derivation (rule 3)

A fresh `blind-replica` got this METHOD (and the carried-over #246/#247 methods), the raw files, and the shared engine
helpers. It did not get the script. [measured, `replica/replica_results.json`]

| number | original | replica | relative diff |
|---|---|---|---|
| anchors: live Sharpe / 60/40 2017–26 after tax | 1.025 / 15.75 | 1.025 / 15.53 | 0 / 1.4% |
| D1 equity share (interpolated → rounded) | 40.7% → 40% | 40.7% → 40% | 0 |
| **D1 after tax, 2006–26 / 2017–26** | **11.37 / 11.94** | **11.36 / 11.84** | 0.1% / 0.8% |
| D1 waterfall steps 2006–26 (costs / STCG / LTCG / cess) | .27 / .00 / .72 / .03 | .27 / .00 / .72 / .03 | ≈ 0 |
| **D4 after tax, 2019–24** | **18.59 (pre-fix) → 18.28** | **18.35** | 0.4% after the fix |
| D4 STCG / LTCG steps | 0.70 / 1.10 → **0.97 / 1.13** after the fix | 0.95 / 1.08 | **reconciled** (cause: the FY-boundary bug, addendum §0) |
| D1 L1, 2006–26 / 2017–26 | −0.02 / +0.09 | −0.02 / +0.08 | — (tiny) |
| **D1 L3, same-day** (the tax value) | −0.11 / −0.05 | −0.11 / −0.05 | **identical** |
| **D1 L3, 30-day gap** | +0.55 / +0.78 | **−0.50 / −0.22** | **opposite sign: not reconciled** |
| D4 L3, 30-day gap / same-day | +0.07 / +0.08 | −0.51 / −0.03 | **not reconciled** |

**What the disagreements mean** (rule 3: they were stopped and examined before reporting):
- **Every headline after-tax CAGR agrees within 1.3%.**
- **The 30-day-gap lever values are not reproducible.** The original and the replica park the sold value on the same
  days, but differ in how it re-enters (value vs units, the 28-day vs 4-week boundary). That flips the sign, because
  the effect is the March 2009 and March 2020 rebounds caught or missed.
- **The same-day branch, which is the actual tax value, agrees exactly and is about zero.** So "no lever has
  reliable value" holds on both implementations. The +0.55 / +0.78 in §2 are withdrawn as evidence of a benefit.
- **The D4 STCG/LTCG split is not reconciled.** The likely causes are the replica taxing whole-trade P&L on the exit
  date (partials not split) and a ₹7,173 ledger-vs-NAV residual. The after-tax total agrees, so no decision rides on
  the split.
- **Legal point raised by the replica** [inferred]: mutual-fund units are redeemed **oldest-first by law**, so the
  specified "sell any lot in loss" harvest (D1 L3) is not executable as written for funds. A fund-level harvest has
  to sell older gain lots first. **L3 for D1 should be treated as not available**, whatever the numbers.

## 5. Owner decisions (none needed now; for January)

1. **Core wrapper.** On 2017–26 the fund core keeps about 11.9% after tax, with near-zero short-term gains. A direct
   25-name equivalent keeps about 10.7%, with more trading and almost all gains short-term. The fund wrapper is
   the lower-maintenance choice at equal outcome.
2. **Tax levers.** Their tax value is ≤ 0.5pp/yr and path-sensitive under a 30-day rule. Options:
   - (a) adopt none until the CA answers Q5;
   - (b) adopt same-day L2 + L3 for the fund core if Q5 allows same-day buy-back (+0.5pp on 2017–26).

## 6. Addendum (2026-12-03) — risk, equal-exposure and equal-risk comparisons

Method, committed before recompute: [`2026-12_rp04_addendum_METHOD.md`](2026-12_rp04_addendum_METHOD.md) (`d6717e4`).
Record: [`2026-12_rp04_after_tax/rp04_addendum.json`](2026-12_rp04_after_tax/rp04_addendum.json).

### 6.1 D1's own risk (base branch)

[measured]

| window | after tax | weekly p95 (block 8, 5-seed median) | after-tax Sharpe | 2008 replay | meets −25%? |
|---|---|---|---|---|---|
| 2006–26 | 11.37% | **24.7** | 1.26 | **−35.0%** | **yes, by 0.3 points** (the replica gets 24.9; one seed is over 25) |
| 2017–26 | 11.94% | 15.4 | 1.63 | — | yes |
| 2019–24 | 15.15% | 15.8 | 1.97 | — | yes |

**D1 at 40% equity meets the mission's −25% weekly p95 on the full 2006–26 window, but only just.** That is by design:
the share was set at that point. Its 2008 replay is −35%: the stress loss to write down (recommendation E).

### 6.2 D0 / D0b (100% equity fund books)

[measured]

| book · window | gross | after tax | weekly p95 | after-tax Sharpe |
|---|---|---|---|---|
| D0 100% Momentum 50 · 2017–26 | 22.70 | **20.43** | 39.9 | 1.14 |
| D0 · 2019–24 | 32.59 | **29.23** | 38.6 | 1.54 |
| D0b 50/50 Mom 50 + Midcap 150 · 2017–26 | 20.87 | 18.85 | 40.6 | 1.10 |
| D0b · 2019–24 | 29.02 | 26.05 | 41.2 | 1.43 |

### 6.3 Head-to-head at EQUAL EXPOSURE (100% equity)

[measured]

| pair | book after tax | D0 after tax | gap (liquidation) | gap, MTM [95% paired block bootstrap] | Sharpe book / D0 | p95 book / D0 |
|---|---|---|---|---|---|---|
| **D3 vs D0**, 2017–26 | 17.84 | 20.43 | **−2.6pp** | −3.5 **[−12.3, +5.1]** | 0.94 / 1.14 | 43.1 / 39.9 |
| **D4 vs D0**, 2019–24 | 18.28 | 29.23 | **−11.0pp** | −12.3 **[−28.0, +2.3]** | 0.97 / 1.54 | 45.6 / 38.6 |

- **At equal exposure, both active books trail the plain Momentum 50 fund after tax.** They do so with lower Sharpe
  and deeper p95.
- Both intervals include zero, so neither gap is distinguishable from noise on one history.

### 6.4 Head-to-head at EQUAL RISK (scaled with arbitrage to D1's p95)

[measured]

| pair | target p95 | equity share k | scaled book after tax (MTM) | D1 after tax (MTM) | gap [95%] |
|---|---|---|---|---|---|
| **D3 at D1's risk**, 2017–26 | 15.4 | 0.37 | 10.6% | 12.7% | **−2.1pp [−5.0, +0.8]** |
| **D4 at D1's risk**, 2019–24 | 15.8 | 0.35 | 10.7% | 16.3% | **−5.6pp [−11.1, −1.0]** |

- **At D1's risk, both active books earn less than the fund core.**
- The swing book's shortfall (−5.6pp) **excludes zero** on 2019–24 [measured].
- 0001's (−2.1pp) does not exclude zero.

### 6.5 Replica of the addendum (rule 3)

[measured, `replica_addendum/replica_results.json`]

| number | original | replica | diff |
|---|---|---|---|
| D1 2006–26 after tax / p95 / 2008 replay | 11.37 / 24.67 / −34.95 | 11.36 / 24.90 / −34.95 | ≤ 0.9% |
| D1 2017–26 after tax / p95 | 11.94 / 15.36 | 11.84 / 15.96 | 0.8% / 3.8% |
| D0 2017–26 after tax | 20.43 | 20.13 | 1.5% |
| D3 2017–26 after tax | 17.84 | 18.28 | 2.4% |
| D3 − D0 gap [95%] | −2.6 (MTM −3.5 [−12.3, +5.1]) | −1.85 [−10.2, +6.5] | see note |
| D4 after tax / STCG / LTCG | 18.28 / 0.97 / 1.13 | 18.35 / 0.95 / 1.08 | ≤ 4.6% |

- **Every level agrees within 5%.**
- The D3 − D0 gap differs in relative terms, because it is the small difference of two numbers that each agree
  within about 2%. **Both intervals span zero and the conclusion is the same.**
- The replica's main open choice is how 0001's open positions at the end are taxed (₹12.3L of unrealised gain:
  short-term, long-term or untaxed moves D3 by up to 0.25pp).

### 6.6 Artifact check (addendum)

1. **Equal exposure is not equal risk.** Both are reported, and they agree in sign.
2. **Scaling with arbitrage** uses an approximate 12.5% tax on the arbitrage leg (stated).
3. **D0 uses Momentum 50's 2022–26 measured TD** throughout (stated).
4. **One path, 5.5–9.5-year windows.** The intervals are conditional on this history.
5. **The 0001 end-of-sample unrealised gain** is taxed as short-term [assumed]; the alternatives move D3 by up to
   0.25pp.
