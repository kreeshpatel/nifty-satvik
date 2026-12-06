# 0153 L1 harness — method note (locked)

**Build-track item 6** (`forward/ROADMAP.md`). Written 2026-12-06, **before** the data-readiness counts were run.

**How this serves the mission.** L1 (the earnings-trend forecast) is the first layer of the company engine, the
candidate core for the system. This harness makes L1 runnable on the day pre-registration 0153 is signed, so the
January review can run it without building anything. It computes no L1 result now.

**Process tier.** Engineering plus a data-coverage measurement. No trial and no screen is spent. No counter moves.

**Status: LOCKED.** The harness refuses to compute any forecast, outcome or metric on real data until
`diagnostics/research/preregistry/0153-company-engine.md` carries a valid owner signature (see "The lock"). The
pre-registration is unsigned today and this work does not sign or edit it.

Code: `nq/research/l1_harness.py`. Command line: `pipelines/diagnostics/l1_harness_cli.py`. Tests:
`tests/test_l1_harness.py`.

## What 0153 fixes for L1, and how the harness implements it

| 0153 text | Harness |
|---|---|
| L1 must beat the seasonal random walk by at least 5% in MASE, out of sample (§b) | `KILL_IMPROVEMENT = 0.05`; `_mase_stats` returns `passes = improvement >= 0.05` |
| Seasonal random walk = the same quarter last year, with drift (§b) | `srw_drift_forecast`: ŷ(T+h) = y(T+h−4k) + k·drift, k = ⌊(h−1)/4⌋+1, m = 4 |
| L1 is price-free (§b) | The harness reads only the quarterly results panel. No prices are loaded. |
| Financials are excluded from L1 entirely (amendment, PR #221) | Rows with `is_financial` are dropped before any forecast |
| Interior gaps stay NaN, never interpolated; report forecast points lost to them (PR #221) | NaN is never filled. `lost_base_gap` and `lost_actual_gap` are counted and reported |
| The 425 member-quarters before a company's first filed quarter are not gaps (PR #221) | Readiness counts split missing member-quarters into "before first filing", "interior" and "never files" |
| Primary window starts 2018-01; every statistic is also reported with 2017; 2017 cannot rescue a result (amendment 2026-11-30) | `PRIMARY_START = 2018-01-01`, `ALSO_2017_START = 2017-01-01`; the verdict is the primary window's alone |
| Holdout 2024-07-01..2026-06-30 (§d) | `nq.research.holdout.assert_pre_holdout` is called on every date that reaches a statistic (see "Holdout") |

## Point-in-time rule

The input is the quarterly fundamentals panel built from the XBRL results filings (`data/fundamentals_q.parquet`,
`nq/data/fundamentals_q.py`, PRs #217/#218). Each row is one filing of one fiscal quarter. Its `known_at` is the
filing's `broadcast_ts`.

A forecast made at origin `t` sees only rows with `broadcast_ts <= t`. Where a quarter has several versions known by
`t`, the latest one known by `t` is used. A filing or revision broadcast after `t` cannot change a forecast made at
`t`. A test enforces this: appending future filings, including revisions of old quarters, changes no forecast.

## Holdout

The owner's instruction for this build is stricter than 0153's text. 0153 §b allows L1's forecast accuracy to be
evaluated through 2026, because L1 is price-free. The build instruction (2026-12-06) says nothing after 2024-06-30
may enter any research statistic. The harness follows the build instruction:

- the statistic function calls `assert_pre_holdout` on the forecast origin, the target quarter's end and the date
  the actual became known; any date after 2024-06-30 raises `HoldoutViolation`;
- before the statistic, points whose actual is not known by 2024-06-30 are dropped and counted as "censored at
  cutoff";
- evaluation through 2026, as 0153 allows, needs an unseal token (a signed owner amendment id). This conflict is
  listed as GAP-12.

## The lock

The signature is one line, which must be the **last non-blank line** of the pre-registration file:

```
Owner signature: sha256=<64 lowercase hex characters>
```

The hash is the SHA-256 of every byte above that line, as UTF-8, with line endings normalised to `\n`. Everything
above the line is covered, including the amendments. Text added below the line makes the file unsigned again,
because the signature line is then no longer the last line.

`signature_status(path)` returns one of `signed`, `unsigned` (no signature line last) or `tampered` (the hash does not
match). `require_signed(path)` raises `L1Locked` unless the status is `signed`. `run_l1` calls it before it reads any
target value from a real panel.

What the lock is and is not: anyone can compute the hash, so it is an integrity and intent marker, not proof of who
signed. The proof of authorship is the commit that adds the line, which the owner makes, and the governance hook that
protects the pre-registration file. The owner can produce the line with `python pipelines/diagnostics/l1_harness_cli.py
sign-line`, which prints it and writes nothing.

**What runs while locked:**

1. synthetic panels (made by `make_synthetic_panel`, which marks them with an in-memory token that a file on disk
   cannot carry): a planted signal, which the harness must find, and a planted null, which it must reject;
2. data-readiness counts on the real panel, which read the presence of rows, timestamps and values but never a
   value itself.

## Readiness counts (run on the real panel while locked)

Counts only. No target value is read, no forecast is made, no error is computed.

- **Scope.** Fiscal quarters ending 2017-01-01..2024-06-30 (the sealed cutoff applies to these counts too). Primary
  basis rows only. Financials excluded (the L1 universe); a with-financials company count is shown beside it.
- **Companies × quarters covered.** Distinct companies, and distinct (company, fiscal quarter) pairs with at least
  one primary-basis filing, by calendar year of the quarter end.
- **PIT timestamp coverage.** Share of filing rows with a non-null `broadcast_ts`, and share known by 2024-06-30.
- **Missing-quarter rate (company span).** For each company, the quarters between its first and last filed quarter
  (in scope) with no filing, divided by the quarters in that span. Quarters before the first filing are not gaps.
- **Missing-quarter rate (PIT Nifty 500).** Member-quarters (symbol a member of `data/nifty500_membership.csv` on the
  quarter-end date) with no primary-basis filing known by 2024-06-30, split into before first filing, interior and
  never files. Membership symbols are mapped to companies through every symbol the panel has used. Financial members
  are excluded when the panel flags them; members that never file cannot be flagged and are counted separately.
- **Target presence.** For the three candidate target columns (`pat`, `core_pat`, `adj_core_eps`), the share of
  covered company-quarters with a non-null value. 0153 does not name the target (GAP-1); this is presence only.

Artifacts: `readiness.json`, `readiness.md` in this folder.

## Synthetic check

`make_synthetic_panel` builds 300 companies, 2010Q1–2024Q1, with a seasonal level, a trend, filing lags of 25–60
days, about 3% interior gaps and 5% financials. Seasonal differences d(t) = y(t) − y(t−4) follow
d(t) = μ + φ·(d(t−1) − μ) + ε.

- **Planted signal:** φ = 0.6. The placeholder candidate (`foster_sar1`) must beat the seasonal random walk with
  drift by at least 5% MASE.
- **Planted null:** φ = 0. It must not.

Origins: each quarter end plus 75 days, 2017-03-16..2024-06-30, horizon 1. Results: `synthetic.json`.

## GAPS — what 0153 does not say about L1

Every item below is a choice the code needs and 0153 does not make. Each is an explicit field of `L1Spec` with **no
default**; a real-data run cannot start without the owner filling all of them. The values used in the synthetic check
are placeholders for that check only.

1. **Target.** 0153 says "earnings-trend forecast" and names no series: reported PAT, core PAT, adjusted core EPS,
   EPS, TTM or a single quarter. (`L1Spec.target`; synthetic uses `synthetic_earnings`.)
2. **Forecast horizon.** No horizon in quarters. "Same quarter last year" fixes the season (m = 4), not the horizon.
   (`L1Spec.horizon`; synthetic uses 1.)
3. **Candidate model.** No model is named. The harness ships one placeholder, `foster_sar1` (seasonal differences
   AR(1), the classic Foster 1977 earnings model), for the synthetic check only. (`L1Spec.candidate`.)
4. **Drift.** "With drift" does not say how drift is estimated: mean of all known seasonal differences, a trailing
   window, or a median. (`L1Spec.drift`: `expanding_mean` or `last4_mean`.)
5. **MASE scale.** Not defined. Options: Hyndman–Koehler in-sample seasonal-naive MAE per company (known at the
   origin), or a pooled scale. Behaviour when the scale is zero is not defined either; the harness drops and counts
   such points. (`L1Spec.mase_scale`: `insample_snaive_m4`.)
6. **Aggregation across companies.** Pooled mean of scaled errors, or mean of per-company MASE.
   (`L1Spec.aggregation`.)
7. **"5% improvement".** Relative (1 − MASE_cand / MASE_base ≥ 0.05) or absolute (MASE_base − MASE_cand ≥ 0.05).
   (`L1Spec.improvement_kind`.)
8. **Forecast origins.** When forecasts are made: quarter ends, a fixed lag after them, monthly, or just before each
   filing. Overlapping origins give repeated, dependent forecasts of one target. (`L1Spec.origins`.)
9. **Which actual.** The first filing of the target quarter, or the latest version known at the cutoff.
   (`L1Spec.actual_version`.)
10. **Minimum history.** How many known seasonal pairs a company needs before it is forecast.
    (`L1Spec.min_pairs`.)
11. **Window dimension.** "Primary window from 2018-01" does not say whether it applies to the forecast origin or the
    target quarter's end. (`L1Spec.window_on`.) "2017 included" is read as starting 2017-01, the first quarter the
    panel holds.
12. **Holdout conflict.** 0153 §b allows L1 accuracy through 2026; the 2026-12-06 build instruction forbids any
    post-2024-06-30 row in any statistic. The harness enforces the stricter rule; evaluation to 2026 needs an unseal
    token. Owner decision.
13. **Universe.** 0153 does not define L1's universe. The harness takes a membership table (`L1Spec.universe`:
    `pit_nifty500` or `all_filers`); `pit_nifty500` uses membership on the origin date. Which membership file
    (current or the rebuilt #237 file) is also open; the 2026-11-30 amendment keeps the current file until the owner
    switches.
14. **Basis.** 0153 does not say consolidated or standalone. The panel's primary-basis rule (consolidated where it
    covers ≥ 80% of a company's quarters) is used; whether L1 may fall back to the other basis, as
    `feature_view` does, is open. (`L1Spec.basis`: `primary_only`.)
15. **Inference.** 0153 gives a point bar (≥ 5%) and no significance test, confidence interval or treatment of
    cross-sectional dependence between companies in the same quarter. The harness reports the point estimate and the
    counts; it adds no test.
16. **Non-positive and tiny earnings.** MASE is scale-free per company, but a company whose earnings cross zero or
    are near zero can dominate pooled errors. 0153 sets no trimming rule; the harness trims nothing.
17. **Missing forecasts.** When the candidate cannot forecast a point that the baseline can (or the reverse), 0153
    does not say whether to compare on the common sample. The harness uses the common sample and reports both
    counts.

## Standing counts

Read from `diagnostics/research/label_screen_ledger.md` and `diagnostics/research/n_trials.json` on 2026-12-06:
screens 25 · sealed opens 4 · n_trials 3. Unchanged by this work.

## Results (added after the runs, 2026-12-06)

- **Synthetic** (`synthetic.json`, seed 1, primary window): planted signal, MASE 1.0434 → 0.8520, relative
  improvement 18.35%, PASS; planted null, MASE 1.0080 → 1.0225, improvement −1.44%, FAIL. These are checks of the
  harness, not of L1.
- **Readiness** (`readiness.md`, `readiness.json`): counts only. Anchor: member-quarters with financials reproduce the
  Phase 0 close-out exactly (1,964 / 1,993 / 1,998 for 2018 / 2019 / 2023).
