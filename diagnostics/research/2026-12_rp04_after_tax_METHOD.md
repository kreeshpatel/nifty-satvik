# RP-04 — after-tax by design — METHOD (committed before any compute)

**Class: MEASUREMENT.** No trial counter moves, no sealed-slice read, no live change. The holdout rule is unchanged:
the swing book is cut at 2024-06-30. **Standing counts: screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** RP-04 (SYS-08 accounting and tax): the mission is judged after costs and Indian capital-gains tax.
This measures how much each candidate design keeps after tax, and which tax levers are worth anything.

**Read first:**
- #214 tax Monte Carlo (`2026-11-19_tax_montecarlo.md`, `config/tax_montecarlo.yaml`);
- #215 blend waterfall (`explore/2026-11-19_blend_cost_tax.md`);
- the #246/#247 lot-level fund book (`explore_index_sleeve_2026_12.Book`, `explore_rp02b_weekly_2026_12.WBook`);
- `config/tax_india_fy2627.yaml`;
- `forward/drafts/2027-01/decisions.md` (recommendations E–G; CA questions Q5, Q6, Q9).

## 1. Designs and windows

The swing book is holdout-cut, and 0001's data start in 2017, so each design runs on the windows its data and the
holdout allow:

| design | what | windows |
|---|---|---|
| **D1** index core via funds | 50/50 Midcap150 Momentum 50 + Midcap 150 index funds as the equity leg (recommendation F). Equity share = the weekly p95 = 25% (block 8) point for this mix, **rounded to the nearest 5%** (recommendation G). Arbitrage ballast. Annual rebalance at the last Friday of March. | 2006-04..2026-11 weekly (cash leg as #246); 2017-01..2026-06 |
| **D2** 25-name in-house replica | The same equity share, held as a **25-name momentum book**: the 0001 engine at top_n = 25, monthly, buffer 1.5, mid band. Arbitrage ballast at the same weight. **This is not a constituent replica: no constituent history exists** [assumed proxy]. | 2017-01..2026-06 (0001 data) |
| **D3** 0001 as run | `run_0001_xsec_momentum.BOOK`, fully invested. | 2017-01..2026-06 |
| **D4** swing as run | `nq.lab.runs.replay({})`, the live capped book, cash idle (as the engine). | 2019-01..2024-06 (holdout) |

"Rebalance by new cash first" (D1): there are no contributions in the mandate, so it is **inactive** in the base, and
every rebalance trades units [assumed].

## 2. Tax engines

- **D1 fund lots.** A lot-level FIFO fund book (the #247 `WBook` logic):
  - long-term when held > 365 days;
  - set-off: STCL against STCG then LTCG; LTCL against LTCG only;
  - 8-year carry-forward;
  - the FY's tax is paid at the March rebalance;
  - terminal liquidation.
  - Costs: TD (#247 feed: Mom 50 −0.66pp, Midcap 150 −0.47pp a year) for equity funds; buy stamp 0.005%; equity-MF
    redemption STT 0.001%. The arbitrage leg uses its NAV, which is net of TER.
- **D2–D4 trades.** A trade-level FY engine on the books' own closed trades: net P&L after engine costs, entry and
  exit dates.
  - ST/LT by holding days > 365, with the same set-off, carry-forward and ₹1.25L LTCG exemption.
  - Books are scaled to **₹20L** (the FULL stage) so the absolute exemption bites correctly.
  - The tax is paid out of the book at FY end as a fraction of NAV (the `after_tax_curve` method, FY-based).
  - 0001 records a top-up under the first entry date, so its holding days are an upper bound [assumed].
  - D2's arbitrage sleeve is mixed daily at a fixed weight; sleeve rebalancing is not taxed [assumed].

## 3. Waterfall (each design and window)

Each step is a CAGR difference, pp/yr:

1. **gross**: no costs, no tax (D1: TRI and arbitrage NAV, no TD; D2/D3 `cost_mult` 0; D4 `cost_off`);
2. **− costs**;
3. **− STCG** at 20% (ST only);
4. **− LTCG** at 12.5% above ₹1.25L/yr;
5. **− cess / surcharge**: tax × (1 + surcharge) × 1.04;
6. **= after-tax CAGR**, on the liquidation value.

Also reported: **% of realised gains that are short-term** (gross positive gains) and **average holding days** of
realisations.

## 4. Levers (each alone, then all together)

- **L1 — 12-month minimum hold where the rule allows** (tax clock, IDEA-22).
  - D1: at a rebalance, sell only lots held > 365 days; any remaining imbalance waits.
  - D2–D4: an exit that falls in holding days 335–365 is deferred to day 366 at that day's close (costs as the
    engine's exit leg). The rules allow this because the exit is a rank or stop decision; this is an
    **override, measured as a bound** [assumed rule tolerance].
- **L2 — annual ₹1.25L LTCG reset** (sell and rebuy).
  - D1: at each March, sell and rebuy lots held > 365 days that are in gain, until the FY's net LTCG reaches
    ₹1.25L. The rebought units restart their holding clock.
  - D2–D4: holdings are not exposed by the 0001 engine, and the swing book rarely holds a name 12 months, so the
    **upper bound** min(₹15,625 × (1 + s) × 1.04, the tax on available LT gains) per FY is reported, labelled bound.
- **L3 — March loss harvesting** (sell and rebuy at the last March session).
  - D1: lots in loss.
  - D4: open positions in loss from the daily position log. The loss is realised in that FY and the cost basis
    reset, so the later exit gain is larger by the same amount.
  - D2/D3: **n/a** (no holdings snapshot), stated.

**CA unknowns are BRANCHES, every one reported, labelled [assumed]:**
- **Q5 buy-back:** same day allowed / 30-day gap. In the gap, the sold value sits in the arbitrage leg for 4 weeks
  (D1), or is out of the market for 30 days (D4 L3).
- **Q6 arbitrage fund:** taxed as equity / as debt at slab 30% + cess (D1 and D2 arbitrage legs).
- **Q9 surcharge:** 0 / 10 / 15%.
- **Base branch:** Q5 = 30-day gap, Q6 = equity, Q9 = 0%. The range across all 12 branches is reported.

## 5. Anchors (rule 4)

- D3 gross run reproduces 0001 = **21.73% / 1.130** (`run_0001_xsec_momentum`, cost_mult 1, pre-tax).
- D4 reproduces the live-book replay Sharpe **1.025**.
- D1's after-tax engine on 60/40 Momentum 50 / arbitrage, 2017–26 (TER 0.30%), reproduces **15.75%** (#247) within
  0.3pp.

## 6. Artifact checks to answer

1. Windows differ by design, so cross-design CAGRs are not same-period comparisons. The 2017–26 slice is the common
   window for D1–D3.
2. D2 is a proxy, not a replica.
3. 0001's holding days are an upper bound (top-ups).
4. The L1/L2 rule tolerance is assumed.
5. FY-end proportional tax payment vs lot-level sale.
6. CA branches.

## 7. Replica

A fresh `blind-replica` re-derives, from this document only:
- the D1 waterfall (2017–26 and full window);
- the D4 waterfall;
- the L1 and L3 levers for D1.

Agreement within 5%, or explained.
