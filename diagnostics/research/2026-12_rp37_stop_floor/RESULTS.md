# RP-37 stop floor: trade review results (2026-12-25)

Method: [`METHOD.md`](METHOD.md), committed before compute (6e416f8f).
Script: `pipelines/diagnostics/diag_rp37_stop_floor_2026_12.py` and `pipelines/diagnostics/rp37_backtest.py`.
Numbers: [`results.json`](results.json).
Standing counts: **screens 25 · sealed opens 4 · n_trials 3**, all unchanged. This is a measurement; no trial is
spent.

## Anchors and re-derivation

- **Anchor.** RP-04 D4 after-tax CAGR 18.28% reproduced as **18.281%** [measured, results.json backtest.anchor].
- **Committed ledgers.** The card-rule substrate matches the committed ledgers row for row: 87 trades for 2019-24
  and 104 for 2017-24 [measured].
- **Blind replica (rule 3).** A fresh sub-agent with the spec only recomputed every live number. It matches this
  script exactly under both R conventions [measured, the replica's report in SESSION_LOG].

## 1. Live record reproduction (49 rows, f6d57fc1, as_of 2026-12-24)

| figure | owner's number | all r_hybrid (B) | owner's stated rule (A: r_now for open) |
|---|---|---|---|
| closed | 25, −28.95R | 25, −28.945R | same |
| open | 24, +20.87R | 24, **+20.874R** | 24, +23.920R |
| stop < 1 ATR | 30, −0.25R, Rs −95,190 | 30, **−0.253R**, Rs −95,190 | −0.169R |
| stop ≥ 1 ATR | 19, −0.03R, Rs +15,623 | 19, **−0.026R**, Rs +15,623 | +0.003R |
| permutation p (20,000) | ≈ 0.29 | **0.291** | 0.349 |
| fast stop-outs (≤ 11 sessions) | 11, −12.6R, Rs −1,71,640, 10 tight, bench −1.4% | 11, −12.596R, Rs −1,71,640, 10 tight, −1.374% | same |

**Mismatch.** The owner's figures are the all-`r_hybrid` convention (B), not the stated "r_now for open". Under the
stated rule the open book is +23.92R and p = 0.35. The conclusion is the same either way: not proven.

**Dependence** [measured]:
- Shuffling within issue weeks gives p = **0.42** (B).
- A ticker-cluster bootstrap of the difference gives p5 −0.48, p50 +0.23, p95 +0.96; 29% of draws are ≤ 0.

The live gap is inside noise.

## 2. The same split on the backtest substrate (card stop, capped ₹10L book, one path)

| | 2019-24 tight | 2019-24 wide | 2017-24 tight | 2017-24 wide |
|---|---|---|---|---|
| trades (share) | 53 (61%) | 34 (39%) | 59 (57%) | 45 (43%) |
| mean hybrid R, all | 0.73 | 1.17 | 0.97 | 1.99 |
| mean hybrid R, closed only | 0.37 | 0.43 | 0.81 | 1.61 |
| median sessions to exit (closed) | 43 | 103 | 49.5 | 98 |
| rupees, mean per trade | 11,105 | 33,940 | 19,451 | 84,923 |
| rupees, sum | 5.89 L | 11.54 L | 11.48 L | 38.22 L |
| fast stop-outs (≤ 11 sessions, live count) | 7 | 1 | 12 | 3 |
| open at the cut | 3 | 7 | 3 | 7 |
| at the 10% stop cap | 8% | 24% | 8% | 31% |

Designed mean R on the tight side (5.9) is not usable: stops sitting barely under the entry make the designed R
denominator degenerate. The earlier card-stop study noted the same (`n_stop_lt_1pct`). Hybrid R and rupees are
read instead.

Session count: the live record counts the entry session (`scripts/issued_calls.py:751`) and the backtest does
not, so the backtest uses ≤ 10 to match the live ≤ 11. This was aligned after lead-quant's review; the first
draft used ≤ 11 on both and showed 8/1 and 13/3.

**Reading** [measured; the rule is METHOD §2]:
- **Historical:** the tight-stop share, the shorter holds and the clustering of fast stop-outs. Tight is 61% of
  trades in 2019-24 (57% in 2017-24) against 30 of 49 live. Tight trades hold for half as long, and most fast
  stop-outs are tight.
- **Not established historically:** that tight stops lose more R on closed trades.
  - On all trades the 2019-24 deficit is 0.45R, which meets METHOD's criterion. But on closed trades only it is
    0.05R, so the R gap comes mostly from the 10 trades open at the cut.
  - **Added after first look** (sensitivity, counts toward multiplicity):
    - One closed tight trade, ALKYLAMINE (stop 0.74% of entry, hybrid R 12.4), carries the closed-only 2019-24
      tight mean. Without it the means are 0.13 against 0.43.
    - In 2017-24 one wide trade, SUVEN (40.8R), carries the wide side. Without it, tight is ahead: 0.84 against 0.61.
    - The medians are steadier, and both favour wide: −0.70 against +0.53 (2019-24) and −0.42 against −0.06
      (2017-24). Both are closed trades.
  - Designed R reverses the sign (5.9 against 1.2), because near-entry stops make the denominator degenerate.
    Hybrid R was chosen after the first look; it is the unit the live comparison uses.
- **Rupees** favour wide stops in both windows, but they mix in timing, because the book compounds: the same open
  trades show about 2.2 times the rupees in the 2017 run as in the 2019 run. Read them as indicative.
- **F0143's width gap is a percent gap, not an ATR gap** [inferred]. The historical median stop is 7.8% with a
  median ATR of 7.6%, and the tight share is similar live and historically.

The backtest split was not blind-replicated by a fresh sub-agent. Lead-quant recomputed every tight/wide figure from
the enriched CSVs and matched them exactly; that is the second number.

## 3. Draft pre-registration

`diagnostics/research/preregistry/0155-sl10-atr-stop-floor-DRAFT.md`, UNSIGNED, revised on lead-quant's review.
- **Arms.** k = 0.75 / 1.0 / 1.25 as one family, with k = 1.0 fixed in advance as the arm that can be adopted, plus
  a sizing control C0. n_trials would go 3 → 7.
- **Pass needs all of:**
  - paired 20-path p5 ΔSharpe > 0;
  - an equal-or-better weekly 156-week p95 drawdown, after tax;
  - DSR at lifetime N, with the baseline's own DSR reported first;
  - a plateau;
  - beating C0 (paired);
  - no lost top-tenth winners.
- **UNDERPOWERED** when the band straddles 0. That is the likely outcome.
- **Owner decision before signing: skip or cap at 10%.** Skip removes 4.6% / 25% / 47% of entries at k = 0.75 /
  1.0 / 1.25 (lead-quant).
- **Stated, not hidden:**
  - "unchanged rupee risk" fails where the 20% notional cap binds;
  - the +2R target recedes with the floor, F0106's root cause.
- The registry's "KILL-06 (size not cut)" was wrong and is corrected (fault row 46).

## 4. Sector crowding (live, measurement only, for 0154)

- **The owner's split is empty.** No issue week had ≥ 3 names in one sector: 19 issue weeks, at most 2 per sector.
- Banking plus Finance_NBFC is 15 of 49 [measured].
- **Added after first look** (r_hybrid, counts toward multiplicity):

  | variant | crowded | rest |
  |---|---|---|
  | ≥ 2 names in one sector | 18 calls, +0.21R | 31 calls, −0.38R |
  | financials merged, ≥ 3 | 3 calls, −1.36R | 46 calls, −0.09R |
  | financials merged, ≥ 2 | 19 calls, +0.13R | 30 calls, −0.35R |

  No consistent crowding penalty. The one negative cell has 3 trades. The sector map is hand-made and not PIT.

## 5. Gap-through (closed losses)

- **Denominator.** 24 closed losses, not 25: SAIL:2026-08-21 closed at +0.07R. Of the 24, 21 were stop exits; the
  other 3 (2 trend-break exits, 1 partial) cannot gap through a stop.
- **Designed R (`r_net`) worse than −1.3:** 11 of 24 (46%), and the same 11 of the 21 stop exits. The mean designed
  loss is −1.61 over all 24 and −1.71 over the 21 stop exits.
- **Hybrid R** (the sizing unit; designed R is inflated by tiny stops, artifact A8):
  - 6 of 24 worse than −1.3, and 14 worse than −1.0;
  - mean loss −1.21 over all 24 and −1.29 over the 21 stop exits.
- **Tight stops.** 10 of the 11 designed-R gap-throughs are tight stops.
- **Costs.** Gross R gives the same 11 (lead-quant check), so costs are not the driver.

**For sizing:** a stop-out costs about **1.3 hybrid R**, not 1R. The 1.6–1.7 designed-R figure overstates it.

## Artifact check

| # | artifact | status |
|---|---|---|
| A1 | mixed R conventions | shown both ways; the owner's numbers are B |
| A2 | dependent trades | week-block p 0.42, cluster bootstrap 29% ≤ 0: inside noise |
| A3 | open trades at the cut | they carry most of the historical R gap; reported closed-only beside it |
| A4 | the 10% cap compresses historical widths | 24–31% of wide trades sit at the cap, 8% of tight ones |
| A5 | single capped backtest path | description only, no p-value |
| A6 | non-PIT sector map | crowding labelled indicative |
| A7 | dividend-adjusted basis | **not delivered**: METHOD promised a count of ex-date-week trades; it was not computed. ATR is a ratio to price, so basis-neutral except in ex-date weeks. Open |
| A8 (found) | degenerate designed R on near-entry stops | designed mean R not used; hybrid R and rupees read; gap-through restated in hybrid R |
| A9 (found) | one outlier per window drives the closed-only R means | ALKYLAMINE / SUVEN sensitivity and medians shown; the closed R gap is not established |
| A10 (found) | session-count convention differs live/backtest | aligned (backtest ≤ 10 = live ≤ 11) |
| A11 (found) | compounding mixes timing into rupee comparisons | rupees labelled indicative |
