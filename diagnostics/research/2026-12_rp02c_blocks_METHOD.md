# RP-02c — block length, real uncertainty, mission scale, Momentum 50 back-test haircut — METHOD ADDENDUM

**Committed before any recompute.** It amends `2026-12_rp02b_weekly_METHOD.md`, and everything not named here carries
over unchanged. **Class: MEASUREMENT.** No trial counter moves, no sealed-slice read, the holdout rule is unchanged.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3.** **The January weight choice will be pre-registered.**

**Why** (lead-quant review of #247). RP-02b used a mean block of 26 weeks. The mission anchor ST-01 (24.2% p95) is
block 8, and #247's own anchor reads 24.47 at block 8 against 21.99 at block 26. #247's frontier is therefore about
2.5pp looser than the mission yardstick. Its "5-seed interval" is **weight-grid quantisation (0.05 steps), not
uncertainty**. #247 is not merged as-is.

## 1. Block length

**Politis–White automatic block length** (stationary bootstrap), with the Patton–Politis–White (2009) correction,
implemented in the script (`pw_block`) because `arch` is not installed:
- ρ̂(k) is the sample autocorrelation.
- m̂ is the smallest m such that |ρ̂(m+j)| < 2·√(log10 n / n) for j = 1..K_n, with K_n = max(5, √log10 n).
- M = min(2m̂, ⌈√n⌉ + K_n).
- The flat-top window is λ(t) = 1 for |t| ≤ ½, 2(1 − |t|) for ½ < |t| ≤ 1, and 0 otherwise.
- Ĝ = Σ_{|k|≤M} λ(k/M)·|k|·R̂(k), and ĝ = Σ_{|k|≤M} λ(k/M)·R̂(k).
- D̂_SB = 2ĝ², and b̂ = (2Ĝ² / D̂_SB)^{1/3} · n^{1/3}.

It is computed on two series, both reported:
- the full-window weekly 60/40 after-tax MTM return;
- the Momentum 50 weekly TRI return.

**Grid at mean blocks 8, 13, 26, 52 and the automatic lengths** (each rounded to whole weeks; a value equal to an
existing block is not duplicated):
- the 360 RP-02b cells, unchanged;
- 10,000 draws and 5 seeds each.

Per cap (−25 / −35 / −50%) and per block, reported:
- the frontier after-tax CAGR (the max over cells with p95 ≤ cap), its equity share and split;
- the 2008 / 2020 / 2024–26 replays.

The anchors are re-reported at each block.

## 2. Real uncertainty: outer bootstrap of the history

- **200 outer resamples** of the joint weekly history. One stationary-bootstrap index of length T, block 8, is drawn
  per resample and applied to every cell's weekly after-tax MTM returns at once, so the cross-cell structure is
  kept.
- In each resample:
  - CAGR = the annualised geometric return of the resampled after-tax MTM series (52 weeks/yr). This is an MTM
    proxy: it excludes the terminal liquidation tax, so its level sits above the liquidation CAGR, and only its
    spread is used.
  - p95 = an inner stationary bootstrap, **1,000 draws** of 156 weeks (deviation from 10,000, for runtime, stated),
    on the headline scale (§3).
  - The frontier at each cap is the max CAGR over cells with p95 ≤ cap.
- **Reported: the 5th/95th percentiles of the frontier CAGR across the 200 outer draws**, as a spread around the
  point frontier.

**Replica gap reconciliation.** The #247 replica's frontier was 0.2–0.35pp lower. Its bootstrap algorithm
(circular, Politis–Romano, path starting at 1, p95 of the max drawdown) matches this study's. Its NAV series,
however, **ends at the liquidation value**, so the final weekly return carries the whole terminal tax bill. That is a
tax payment, not a market return, and it should not enter the risk series. Test: recompute this study's p95 with
that terminal week appended. If the frontier then drops by the replica's 0.2–0.35pp, the replica's convention is the
one at fault, and the risk series stays MTM excluding liquidation, as the #246 METHOD states.

## 3. Mission scale — PROPOSAL (CLAUDE.md is not edited)

**Proposed gate:** a cell's p95 is the **stricter (larger) of its block-8 p95 and its automatic-block p95**, on the
same seed. **The frontier on that scale is the headline.** Block 8 alone and block 26 are reported beside it.

## 4. Momentum 50 back-test haircut

- Momentum 50's weekly return in the **provider back-test period only** (before the launch, 2022-08-16) is reduced by
  h/52 per week.
- h ∈ {0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0} pp/yr. The owner named 0, 1.5 and 3.0; the finer grid only locates
  the tie, stated.
- Single-leg Momentum 50 + arbitrage cells are re-simulated for each h (15 equity shares).
- Head-to-head at equal p95 (25% and 35%) on the **headline scale**: Momentum 50 vs Midcap 150 / Nifty 500 /
  Nifty 50. Those three are un-haircut; Midcap 150's own pre-2016 back-test is noted but not haircut, as the owner
  specified.
- Ranks are given at h = 0, 1.5 and 3.0. **The tie haircut** is h where Momentum 50's interpolated CAGR equals
  Midcap 150's, by linear interpolation in h.
- **Measured live-vs-back-test gap:** Momentum 50's CAGR and its excess over Midcap 150 (TRI, pre-tax, measured TD),
  in 2006-04..2022-08-16 (back-test) against 2022-08-16..2026-11-27 (live).

## 5. Counts

- Configurations: 360 (RP-02b) + 8 × 15 = 120 new haircut cells (h > 0) = **480 configurations**.
- Risk evaluations: 360 cells × (number of blocks) × 5 seeds, plus the outer bootstrap. All are reported.

## 6. Replica (rule 3)

A fresh `blind-replica` re-derives, from this addendum and the two prior METHODs without seeing any numbers:
- item 1 at block 8 and at the automatic length (the frontier per cap, the automatic lengths);
- item 4 (the ranks at 0 / 1.5 / 3.0 and the tie point).

Agreement within 5%, or explained.
