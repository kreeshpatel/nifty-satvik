# RP-02b — index-sleeve grid on the WEEKLY scale — METHOD (committed before any result)

**Class: MEASUREMENT / EXPLORATION.** No rule change, no trial, no screen row, no sealed read, no live change.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3** (unchanged). **The January weight choice will be
pre-registered.** This grid only describes the frontier.

**Goal line.** RP-02 / RP-26: the frontier of the index-fund core on the scale the mission's −25% is judged on. The
owner decided on 2026-12-02 that this scale is the **weekly 156-week p95** (CLAUDE.md promotion-gate rule).

**What carries over unchanged from #246** (`2026-12_index_sleeve_METHOD.md` §3):
- the grid (A = Midcap150 Momentum 50; B = Quality 50, Low Volatility 50, Alpha LV 30, Quality LV 30, Alpha Quality
  LV 30; equity share 30–100% in 5pp steps; A:B 100:0, 75:25, 50:50, 25:75, 0:100);
- the cash leg (HDFC Liquid regular − 0.30%/yr before the first Kotak arbitrage NAV, then Kotak arbitrage direct);
- the fund-wrapper tax: lot-level FIFO, an annual March rebalance, LTCG 12.5% above ₹1.25L, STCG 20%, set-off and
  8-year carry-forward, the arbitrage leg taxed as equity, liquidation at the end;
- the tracking-difference haircuts (#246 RP-08 feed).

**What changes.**
1. **Weekly series.** W-FRI weeks; the last daily TRI or NAV on or before each Friday.
   - Window: the first Friday after the liquid NAV starts (2006-04-07) to **2026-11-27**, the last complete week.
     The request's "2005-04" start is limited by the cash leg, as in #246.
   - The rebalance is at the **last Friday of March**.
   - Lot age is **> 365 calendar days**. #246 counted months; the intent is the same.
2. **Three alternative single equity legs**: Nifty Midcap 150 TRI, Nifty 500 TRI and Nifty 50 TRI.
   - Their daily history comes from the same niftyindices endpoint, added to `pipelines/build/fetch_index_tri_long.py`.
   - Launch dates from their factsheets: Nifty 50 base 1995-11-03, launched 1996-04-22; Nifty 500 base 1995-01-01, with
     no launch date printed (launched before 2005 [assumed]); Midcap 150 launched 2016-04-01. So only Midcap 150 has a
     back-tested stretch inside the window (2006–2016). Months before launch are marked BACK-TESTED by the provider.
   - Their TD is the median annualised TD of their index funds: Midcap 150 147622, 148726, 148807, 149389; Nifty 500
     147625, 152731; Nifty 50 120716, 119063. TD is computed exactly as #246 RP-08.
3. **Risk measure: the weekly 156-week p95 drawdown.**
   - Stationary bootstrap of the cell's weekly after-tax mark-to-market returns, **mean block 26 weeks**, 10,000
     paths of 156 weeks. The max drawdown per path; p95 across paths.
   - **5 bootstrap seeds** (20261202 + s, s = 0..4). The same seed's indices serve every cell, so cells within a seed
     are comparable.
   - The monthly 36-month figure is **not** computed here. It is reported only by #246, labelled, and never a
     pass/fail (owner rule).
4. **Replays**: the worst weekly MTM drawdown inside 2008-01..2009-03, 2020-01..2020-06 and 2024-09..2026-06, measured
   from the last week before each window.

**Cells.** 315 grid cells, plus single-leg cells for Midcap 150, Nifty 500 and Nifty 50 (15 equity shares each, 45
cells). **360 distinct cells.** Every cell gets one after-tax CAGR (deterministic) and five p95s (one per seed).

**Outputs.**
- **(i) Frontier level** for each cap of −25%, −35% and −50% (weekly p95).
  - Per seed: the highest after-tax CAGR among cells with p95 ≤ cap.
  - Reported: min / median / max across the 5 seeds, overall and per B table, with the equity share and split range
    of the cells that attain it. **No single named cell is reported as the answer** (owner decision C).
- **(ii) Return per extra drawdown point**: Δ(frontier median CAGR) / Δ(cap), from −25% to −35% and from −35% to
  −50%.
- **(iii) Head-to-head at equal weekly p95.** Momentum 50, Midcap 150, Nifty 500 and Nifty 50, each as the single
  equity leg with arbitrage ballast.
  - For each leg and seed: interpolate linearly across the equity-share grid to the share e* whose p95 equals 25%,
    and then 35%. Report the interpolated after-tax CAGR at e*.
  - If even 100% equity stays under the cap, report e = 1 and say so.
  - Median and range across seeds.
- **(iv) Anchor (rule 4).** 60/40 Momentum 50 / arbitrage on 2017-01..2026-06, on TRI less the 0.30% TER, with
  **block 8**, the committed setting of `2026-11-19_static_long_window_alpha` (15.64% / 23.99).
  - Must reproduce a weekly p95 of ~24.0 and ~15.5% after tax. Differences: annual March rebalance on Fridays,
    monthly-vs-daily valuation, the lot rule.
  - Reported beside it: the same with block 26 and with the measured TD.
  - Then the **same 60/40 on the full 2006-04..2026-11 window**.

**Artifact checks to answer (rule 2).**
1. Provider back-tests: post-launch CAGRs ran below the back-tests in #246.
2. Selection over 360 cells (hence the frontier level with a seed interval, not a cell).
3. Bootstrap-seed dependence (5 seeds).
4. Block length 26 vs the committed 8 (the anchor carries both).
5. The cash proxy before 2013.
6. Weekly sampling vs daily troughs: weekly still misses intra-week troughs, though by less than monthly.

**Replica (rule 3).** A fresh `blind-replica` gets this document and the raw files, not the script. It recomputes:
- the anchor;
- the frontier level at each cap (seed range);
- the head-to-head at 25%;
- the 2006–26 60/40.

A difference above 5% relative on a headline is reconciled before reporting.
