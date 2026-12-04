# Study 0001: as coded (daily re-trade) vs the intended monthly rebalance (lead-quant item 3, 2026-12-04)

**Goal line.** This serves Build track item 6 and the 70/30 blend's momentum leg. It measures what the `armed`-never-resets
behaviour (fault register row 31) does to the 0001 record before anyone decides whether to conform the code.
**Measurement only.** No change to 0001's code: the monthly arm runs a patched in-memory copy of
`nq/engine/rebalance_book.py`.

## Method (stated before results)

- **Script:** `pipelines/diagnostics/explore_0001_monthly_rebalance_2026_12.py`.
- **Universe and signal:** `run_0001_xsec_momentum` exactly as coded (`forward/specs/0001.md`), 2017-01-01..2026-06-30.
- **As coded:** `simulate_rebalance_book` as committed. Targets stay armed from the first rebalance onwards, so every
  session re-trades toward equal weight whenever an order exceeds 0.25% of equity (`rebalance_book.py:202,220,430`).
- **Monthly:** the same engine with three source insertions. At each month-end rank, every target and held name becomes
  *pending*. A pending name is traded at the first session on which it has a quote, then leaves the pending set. Unquoted
  names keep retrying, which is the reason the persistent targets exist (`rebalance_book.py:188-201`). The costs, the
  rank and the first-session-of-month execution are unchanged.
- **Metrics:**
  - pre-tax CAGR, Sharpe and MaxDD come from `compute_metrics` (`nq/engine/portfolio.py:343-410`);
  - trades/yr = sell rows / calendar years;
  - turnover = sell notional / mean equity / years;
  - costs = CAGR at `cost_mult` 0 minus CAGR at `cost_mult` 1;
  - STCG share and after-tax CAGR come from RP-04's `trade_after_tax(nav, trades, 2.0, "full", 0.0)`, exactly as it
    computed D3;
  - the gap vs the Momentum 50 fund is at equal exposure against D0 2017-2026 after tax (`rp04_addendum.json`).
- **Anchors:** the as-coded arm must give 21.73% / 1.130 pre-tax and 17.84% after tax (RP-04 D3).

## Result [measured, `result.json`]

| | as coded (daily re-trade) | monthly (intended) |
|---|---|---|
| pre-tax CAGR / Sharpe / MaxDD | 21.73% / 1.130 / −37.17% | 21.64% / 1.127 / −36.39% |
| sell rows; trades / yr | 2,951; 311 | 1,494; 158 |
| one-way turnover (× equity / yr) | 3.76 | 3.33 |
| costs (pp CAGR / yr) | 2.12 | 1.81 |
| STCG share of realised gains | 91.2% | 89.5% |
| average hold (days) | 107 | 115 |
| after-tax CAGR (RP-04 engine) | 17.84% | 17.93% |
| gap vs Momentum 50 fund (D0, 20.43% after tax), equal exposure | −2.59 pp | −2.50 pp |

**The anchors reproduce.** As coded gives 21.73 / 1.130, and 17.84% after tax matches RP-04 D3 (17.837).

**Reading.**
- The daily re-trade doubles the trade count, but each re-trade is a small trim, so turnover rises by only 13%.
- The net effect is +0.09 pp pre-tax and −0.09 pp after tax: within noise [inferred, single path].
- Under both versions 0001 trails the Momentum 50 fund by about 2.5 pp a year after tax.

## Which version runs on paper

The paper/forward record `forward/records/xsec_momentum_0001.csv` is produced by
`pipelines/lifecycle/update_records.py:138-151`. That code calls the committed `simulate_rebalance_book`, so it runs
**the as-coded (daily re-trade) version** [measured, code read]. The record holds 0 positions through 2026-11-27, so the
first trades fall after the first month-end rank. The 70/30 blend record reads the same NAV.

## Artifact check

1. **Single path.** Both arms run on one price history, and the 0.09 pp gap has no confidence interval. It is not
   claimed as a difference.
2. **Patched-copy drift.** The monthly arm is built from the committed source by asserted single-occurrence insertions.
   A source change would make the assert fail rather than silently test something else.
3. **Tax engine liquidation.** Open positions are liquidated as STCG at the end in both arms, the same treatment as
   RP-04. That convention moves both arms equally.

Not re-derived by a fresh sub-agent (rule 3): no verdict, pass mark or capital change rests on these numbers.
