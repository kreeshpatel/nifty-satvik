# RP-04 blind replica — RESULT

Written from `2026-12_rp04_after_tax_METHOD.md`, plus the weekly method (`2026-12_rp02b_weekly_METHOD.md`) and §0/§3 of
`2026-12_index_sleeve_METHOD.md`. I did not open the study script, its output folder or its result doc. Code:
`replica.py`. Numbers: `replica_results.json`. Not committed.

Shared inputs used: `nq.lab.runs` (replay, _engine, cut_universe, engine_kwargs), the swing engine `R94.backtest`
(cost_off=True for gross), `scripts/run_bhanushali_sixstep._cost_leg` (for the D4 L3 round-trip cost), and
`rp08_funds.json` `td_feed`.

## Numbers (base: Q5 = 30-day gap, Q6 = equity, Q9 = 0%)

TD: Mom 50 −0.656pp (td_feed). Midcap 150 −0.474pp = median of four fund-minus-TRI CAGRs on common dates
(147622 −0.279, 148726 −0.550, 148807 −0.399, 149389 −0.575). Both match the method's −0.66 / −0.47.

Anchor: 60/40 Momentum 50 / arbitrage, 2017-01-06..2026-06-26, TD −0.30%, after-tax **15.53%** against 15.75%
(−0.22pp, inside the 0.3pp band).

**D1 equity share.** The interpolated e* where the weekly 156-week p95 = 25% (block 8, 10,000 paths, full window,
after-tax MTM with costs) is 0.4074 / 0.4074 / 0.4073 / 0.4069 / 0.4074 across seeds 20261202..06. Median **0.407**,
which **rounds to 40%**. The p95 at e = 0.40 is 24.7%; at 0.45 it is 27.0% (seed 20261202).

**D1 waterfall at e = 0.40 (20/20/60)**

| | 2006-04-07..2026-11-27 | 2017-01-06..2026-06-26 |
|---|---|---|
| gross CAGR | 12.38% | 13.10% |
| − costs | −0.270pp | −0.274pp |
| − STCG | −0.003pp | −0.018pp |
| − LTCG | −0.722pp | −0.937pp |
| − cess (s = 0) | −0.030pp | −0.039pp |
| **after-tax CAGR** | **11.36%** | **11.84%** |
| % of positive realised gains that are ST (incl. terminal) | 0.13% | 0.49% |
| avg holding days (by count / proceeds-weighted) | 3,526 / 3,918 | 1,801 / 2,443 |
| L1, pp/yr (the same in both Q5 branches) | −0.021 | +0.075 |
| L3, pp/yr, 30-day gap (base) | −0.503 | −0.223 |
| L3, pp/yr, same day | −0.111 | −0.049 |

**D4 swing book, 2019-01-01..2024-06-28, scaled ×2 to ₹20L**

| step | |
|---|---|
| replay Sharpe (anchor 1.025) | 1.0248 |
| gross CAGR (cost_off) | 21.58% |
| − costs | −1.109pp (→ 20.47%, equal to the engine's own CAGR) |
| − STCG | −0.953pp |
| − LTCG | −1.080pp |
| − cess | −0.083pp |
| **after-tax CAGR** | **18.35%** |
| % of positive realised gains that are ST | 37.3% |
| avg holding days (count, entry→exit) | 184 |
| L3, 30-day gap (base) | **−0.505 pp/yr** |
| L3, same day | **−0.032 pp/yr** |

Five harvests drive D4 L3: AUROPHARMA and TECHM in 2019-03, DRREDDY in 2020-03, RELCAPITAL in 2021-03 and MAXHEALTH in
2023-03. The gap branch's result comes almost entirely from the 30-day moves it missed, and DRREDDY's April 2020
move alone is about ₹49k on the ₹10L engine book. **It is a single path: noise, not a property of the lever.**

Not computed: the Q6-debt and Q9 10/15% branches (the 12-branch range), L2, and D2/D3. They were not in the brief.

## Ambiguities and how I resolved them (each is a possible divergence source)

**D1 data**
1. **TD application on weekly data.** Fund level = TRI × (1+TD)^(calendar years elapsed), i.e. geometric by calendar
   day. The monthly method used TD/12.
2. **Cash-leg link.** The liquid proxy runs up to the first Kotak NAV (2013-01-07), and Kotak runs from then on. That
   follows the weekly method's wording "before the first Kotak NAV". #246 §0 says "2013-02 onward", which would put a
   one-month difference into the link.
3. **Proxy drag.** −0.30%/yr compounded geometrically by calendar day from the first liquid NAV.

**D1 costs**
4. Buy stamp 0.005% and STT 0.001% apply to the **arbitrage leg too**, not only the equity funds. The spec lists them
   under "equity funds" ambiguously.
5. **Stamp goes into the cost basis. STT is not deductible.** Both are immaterial at these rates.

**D1 tax engine**
6. **Tax-payment circularity.** At each March rebalance, the targets are set on (V − T), where T is the FY tax
   *including* the rebalance's own realisations. It is solved by fixed-point iteration to ₹0.01. The alternative of
   paying the tax before re-targeting, on realisations to date, would lag every tax by a year.
7. **Brought-forward losses are set off before the ₹1.25L exemption** (they can be absorbed by gains that would have
   been exempt). Current-year intra-head set-off comes first, then brought-forward losses, oldest first. This
   choice drives the sign of D1 L3 (see 12).
8. **Waterfall decomposition** is done by **sequential full re-runs**: tax at (ST 20%, LT 0%, ×1.0), then (20%, 12.5%,
   ×1.0), then ×1.04. Tax paid changes the path, so the steps are path-dependent. An attribution of one run's tax by
   head would differ slightly.
9. **Realisation stats** are taken from the after-tax base run and include the terminal liquidation. The JSON also
   carries the version without it. "Average holding days" is ambiguous between count- and proceeds-weighted, so both
   are reported.
10. **The 2017–26 window is a fresh ₹20L start on 2017-01-06**, not a slice of the 2006 run. A slice was not
    possible as specified, because the method reports a waterfall "on" each window and the anchor is a fresh start.

**D1 levers**
11. **L1.** Overweight legs sell only lots aged > 365 days (FIFO stops at the first young lot). If sales fall short of
    the FY tax, more LT lots are sold from the most-overweight leg first, then ST lots. Buys are spread pro rata to the
    deficits.
12. **L3 (D1).**
    - **Lots are picked by specific identification:** every lot with price < basis is sold, including arbitrage lots
      in loss. **Finding: Indian MF redemptions are FIFO by law**, so selling a younger loss lot without first
      redeeming the older gain lots is not actually available. As written, the lever is not executable for a FIFO
      fund book.
    - The harvest runs **before** the same-day rebalance.
    - **Gap branch:** the proceeds buy arbitrage units, which count toward the original fund's target at rebalance and
      are not traded. They are sold four Fridays later (an ST realisation in the new FY) and the fund is rebought.
13. **Rebalance date** is the last Friday of March in the weekly grid. 52 weeks between some last-Fridays are 364 days,
    so lots bought at a March rebalance can still be ST at the next one.

**D1 equity share**
14. The bootstrap series is the **full-window (2006–26) after-tax weekly MTM** at 15 equity shares (0.30–1.00). The
    terminal liquidation tax is not in the MTM series.
15. **Bootstrap mechanics:**
    - stationary bootstrap, circular wrap;
    - numpy `default_rng(seed)`;
    - the same indices serve every cell within a seed;
    - drawdown measured from a starting wealth of 1;
    - `np.percentile`, linear interpolation.
    Paths cannot match the original's random draws, only their distribution.
16. **e\* is linear between grid points, and the median across seeds is rounded.** The 2017 window reuses the
    full-window share (40%). The spec does not say which window sizes the equity share.

**D4**
17. **Scaling.** The ₹10L engine book is scaled ×2 linearly. It is not re-run at eq0 = ₹20L: ADV-tiered slippage
    depends on notional, so a re-run would differ.
18. **Each trade's whole `net_pnl` is realised on its `exit_date`.** Partial (half) exits are not split out. The
    spec's input is "net P&L, entry and exit dates".
    - Open positions at the cut are in the ledger as `eos` exits on 2024-06-28, so the liquidation is built in.
    - **The ledger P&L sum (₹17,72,049) is ₹7,173 below the NAV gain (₹17,79,223).** Tax follows the ledger; CAGR
      follows the NAV.
19. **FY tax as a fraction of NAV.** Each FY's realised gains are multiplied by 2 × f, where f is the cumulative
    after-tax factor (the after-tax book is smaller). Tax ÷ NAV at the last session of the FY sets the new f. The
    terminal FY 2024-25 is partial (to 2024-06-28).
20. **D4 L3 mechanics:**
    - **Harvest date and selection:** the last NAV date in March (2019–2024). A position qualifies if it is held
      strictly between entry and exit and `shares × (mark − entry)` < 0 in the position log. The basis resets to the
      mark on a same-day rebuy, or to the rebuy price in the gap branch.
    - **Costs:** a round trip at `_cost_leg(adv20, notional)` per leg.
    - **Gap branch:** the position is out for 30 calendar days. The missed move is shares × (last mark ≤ day 30 −
      March mark). If the engine exits inside the gap, the name is never rebought and the miss runs to the exit price.
    - **The adjustment is booked as a NAV step on the rebuy date.** This approximates the path inside the gap,
      including the FY-end NAV used for the tax fraction.

## Coin-flip-sensitive items

These resolutions could move a headline beyond 5% relative if the original chose the other way:
- **D1 L3 sign and size:** item 7 (brought-forward before exemption), item 12 (specific-ID vs FIFO; harvest before
  vs after the rebalance), and the gap treatment.
- **D4 L3 gap:** item 20. It is dominated by one name's 30-day move.
- **Equity share:** e* = 0.407 sits 1.8pp from the 0.425 rounding boundary. Block length, window (item 14) or the
  MTM definition could move it, but probably not across the boundary.
- **D1 L1:** a small number of either sign; the shortfall rule (item 11) could flip it.
