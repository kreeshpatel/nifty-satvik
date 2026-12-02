# RP-02c blind replica: items 1 and 4

Written from `2026-12_rp02c_blocks_METHOD.md`, `2026-12_rp02b_weekly_METHOD.md` and §3 of
`2026-12_index_sleeve_METHOD.md` only. No engine script, no RP-02b/RP-02c artifact, and no `nq/` import were read
or used. Code: `replica.py`. Numbers: `replica_results.json`. Runtime is about 7.5 minutes.

## Inputs as resolved

- **Window.** 1,078 Fridays from 2006-04-07 to 2026-11-27, giving 1,077 weekly returns. Each value is the last daily
  value on or before its Friday (forward-filled).
- **TD.** Taken from `rp08_funds.json[td_feed]` for Momentum 50 and the five B indices. For the alternative legs it is
  recomputed with the RP-08 definition: fund CAGR minus TRI CAGR over the common dates, in days/365.25. This definition
  reproduces 150902's published -0.006561 exactly, and 150738 and 152916 as well. Results:
  - Midcap 150: -0.474%. This is the median of -0.279, -0.550, -0.399 and -0.575. `td_feed` holds a fallback of
    -0.636 for Midcap 150, and it is **not** used.
  - Nifty 500: -0.320%.
  - Nifty 50: -0.359%.
- **Cash leg.** HDFC Liquid 100868 weekly return minus 0.30%/52 until the first Kotak 119771 NAV (2013-01-07). From the
  first week whose start Friday is on or after that date, it is the Kotak weekly return. It is held as one chained
  "fund" for lot purposes.

## Ambiguities and how I resolved them

1. **TD sign.** The #246 text says "TRI return − TD/12", but TD is stored negative (fund − TRI). I applied
   r = r_TRI + TD/52, which is a haircut. Literal application would add return. The weekly conversion is additive
   (TD/52), not compounded.
2. **Lot age > 365 days with Friday rebalances.** The gap between consecutive last-Fridays-of-March is 364 or 371
   days. A lot bought at one rebalance is therefore short-term at the next rebalance whenever the gap is 364. I applied
   the rule literally. This is a material tax-path choice that the METHOD states but may not have intended.
3. **Tax at the rebalance is circular.** The FY tax includes gains realised by the rebalance sells, and those sells are
   sized to targets of (V − tax). I solved it by fixed-point iteration (tolerance ₹1e-7): targets are w·(V − T), and T
   is the FY tax on the FIFO gains of the overweight sells.
4. **Set-off order.**
   - Current year first: STCL against LTCG.
   - Then brought-forward losses, oldest first. Brought-forward STCL is used against STCG and then LTCG. Brought-forward
     LTCL is used against LTCG only.
   - The ₹1.25L exemption is applied after all set-off, which can waste losses below the exemption.
   - A loss can be used in FY+1..FY+8.
   - Rates are 20% / 12.5% for all years, with no cess or surcharge.
5. **CAGR annualisation.** CAGR is on the liquidation value, annualised over calendar days/365.25 (20.64 years). The
   alternative of weeks/52 (20.71 years) would lower CAGR by about 0.3% relative.
6. **Bootstrap.**
   - Politis–Romano stationary bootstrap, circular, with a geometric mean block b. It uses `numpy.default_rng(seed)`.
   - The same indices are used for every cell within a (seed, block).
   - Each path starts at 1, and its max drawdown includes the start point.
   - p95 uses `np.percentile` with linear interpolation.
   - The RNG stream cannot be identical to the original's, so seed-level agreement is distributional, not
     path-for-path.
7. **Politis–White.**
   - The search for m̂ starts at m = 0. K_n = max(5, ⌈√log10 n⌉) = 5, and c = 2√(log10 n / n) = 0.1061.
   - **The 60/40 MTM series gives m̂ = 0**, because ρ̂(1) = 0.091 < c. Then the literal M = min(2m̂, ·) = 0, and b̂ is 0
     or undefined. **The spec does not cover this case.** I used M = 2·max(m̂, 1) (the arch convention), which gives
     b̂ = 2.95.
   - Autocovariances use the demeaned series divided by n. Returns are simple, not log.
   - There is no 3√n cap.
   - With log returns the 60/40 gives m̂ = 2 and b̂ = 6.74. **The automatic length is driven by Momentum 50 either way,
     and rounds to 7 under every variant tried.**
8. **Automatic length is below 8.** The headline is max(block-8 p95, block-7 p95) per cell and seed. The METHOD reads
   as if it expected the automatic length to exceed 8. With 7, the headline frontier is **identical to block 8** at
   every cap.
9. **Frontier universe.** I used all 360 cells, including the 45 alternative single-leg cells, and also the 315 grid
   cells alone. They give the same answer at every cap.
10. **Haircut boundary.** The haircut applies to weeks whose end Friday is before 2022-08-16. The last such week ends
    2022-08-12, and the week ending 2022-08-19 is treated as live. The haircut applies after TD.
11. **Head-to-head interpolation.**
    - The crossing used is the first share whose p95 exceeds the cap, interpolated linearly from the share before it.
    - No leg hit the "even 30% exceeds cap" or "100% under cap" edge cases.
    - The median is taken across seeds.
    - The tie is found on the across-seed median CAGR, interpolated linearly in h.
12. **Live-vs-back-test.**
    - The split is at the last Friday before launch (2022-08-12), on the weekly TD-adjusted pre-tax series.
    - A daily pure-TRI version on the exact dates (2006-04-07 to 2022-08-16 to 2026-11-27) is also given.
    - "2006-04" was taken as 2006-04-07.
13. **Replays.** The base is the last Friday before each window. The worst drawdown runs from the running max that
    includes that base.

## Results

**Anchor** (block 8 check), 60/40 on 2017-01..2026-06, TRI − 0.30% TER: after-tax CAGR **15.58%**. p95 by block:

| block | p95 range over 5 seeds |
|---|---|
| 8 | 24.11–24.47 |
| 7 | 24.17–24.34 |
| 26 | 21.85–22.26 |

These are consistent with the expected ~24.0 / ~15.5, and with #247's 24.47 (b8) / 21.99 (b26).

**Politis–White automatic block lengths**

| series | m̂ | M | b̂ |
|---|---|---|---|
| (a) full-window 60/40 after-tax MTM | 0 | 2 (guarded) | 2.95 |
| (b) Momentum 50 weekly TRI with TD | 2 | 4 | 6.75 |

The larger of the two, rounded, is **7**.

**Frontier after-tax CAGR**: median over 5 seeds (min–max), 10,000 draws.

| cap | block 8 | block 7 (auto) | headline max(b8, b7) | block 26 |
|---|---|---|---|---|
| 25 | 12.02 (12.02–12.02): QLV30, A75:25, e 0.45; 2008 replay 35.1% | 12.02 (12.02–12.08) | **12.02**, same cell | 11.66 |
| 35 | 14.09 (14.09–14.09): AQLV30, A75:25, e 0.65; 2008 replay 49.2% | 14.37 (14.09–14.37), mostly 60/40 A100 | **14.09**, same cell | 13.33 |
| 50 | 16.57 (16.57–16.57): A100, e 0.85; 2008 replay 65.2% | 16.57 (16.57–16.94) | **16.57**, same cell | 15.76 |

The full-window 60/40 is 14.37% after tax, with block-8 p95 of 35.3–35.8%. It sits just over the 35% cap at block 8.

**Head-to-head at equal p95, headline scale** (median after-tax CAGR over seeds, with e*)

| leg | at 25% | at 35% |
|---|---|---|
| Momentum 50, h = 0 | 11.95 (e 0.379) | 14.26 (e 0.590) |
| Momentum 50, h = 1.5 | 11.44 | 13.41 |
| Momentum 50, h = 3.0 | 10.95 | 12.59 |
| Midcap 150 | 10.71 (e 0.425) | 11.78 (e 0.590) |
| Nifty 500 | 9.63 (e 0.508) | 10.32 (e 0.694) |
| Nifty 50 | 9.40 (e 0.540) | 10.01 (e 0.731) |

- **Ranks** at h = 0, 1.5 and 3.0, at both caps: Momentum 50 > Midcap 150 > Nifty 500 > Nifty 50.
- **Tie haircut** at 25%: **h = 3.71 pp/yr**. It is 3.81 on block 7 alone.
- **Tie haircut** at 35%: **none within 0..4**. At h = 4.0 Momentum 50 still has 12.06 against 11.78. Linear
  extrapolation from the last segment gives about 4.5, and that figure is an extrapolation.

**Momentum 50 excess over Midcap 150** (pre-tax, measured TD)

| period | weekly, TD-adjusted | daily, pure TRI |
|---|---|---|
| back-test (2006-04-07..2022-08-12) | 18.76 vs 13.04 = **+5.72 pp/yr** | +5.99 |
| live (2022-08-12..2026-11-27) | 16.49 vs 16.96 = **−0.47 pp/yr** | −0.38 |
