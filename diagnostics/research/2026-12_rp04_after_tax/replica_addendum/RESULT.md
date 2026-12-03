# RP-04 addendum — blind replica — result and ambiguities

Code: `replica.py` (this folder). Numbers: `replica_results.json`. Written from the four METHOD docs only. The engine
script, the rp04 JSON/MD outputs and the earlier `replica/` folder were not read. Only the books' own pre-tax engines
are imported (0001 `simulate_rebalance_book`; R94 `backtest` through `nq.lab.runs`). The lot book, the FY tax, the
set-off, the bootstrap and the replays are all written here from the spec.

## Anchors (rule 4)

| anchor | target | replica |
|---|---|---|
| D3 0001, cost_mult 1, pre-tax | 21.73% / 1.130 | 21.73% / 1.130 |
| D4 replay Sharpe | 1.025 | 1.0248 |
| 60/40 Mom50/arb 2017-26, TER 0.30%, after tax | 15.75% ±0.3pp | 15.53% (−0.22pp, inside); weekly p95 24.73 |

## Results (base branch: Q5 30-day gap, which is inert with no levers; Q6 equity; Q9 0%)

| item | replica |
|---|---|
| D1 2006-04-07..2026-11-27, after-tax CAGR | 11.36% (gross 12.38, costs 0.27, STCG 0.00, LTCG 0.72, cess 0.03) |
| D1 2006-26 weekly p95 (block 8, 5-seed median) | 24.90% (seeds 24.72–25.02) |
| D1 2006-26 replays: 2008 / 2020 / 2024-26 | −34.95% / −13.48% / −8.54% |
| D1 2017-01-06..2026-06-26, after-tax CAGR | 11.84% (gross 13.10, costs 0.27, STCG 0.02, LTCG 0.94, cess 0.04) |
| D1 2017-26 weekly p95 | 15.96% (seeds 15.89–16.05) |
| D1 meets −25% (weekly p95)? | 2006-26: yes, by 0.1pt (1 of 5 seeds is above 25). 2017-26: yes. The realised 2008 path was −35% |
| D0 2017-26 after tax | 20.13% (gross 22.39, costs 0.80, STCG 0, LTCG 1.40, cess 0.06); p95 40.9 |
| D3 2017-26 after tax (Rs 20L) | 18.28% (gross 23.85, costs 2.12, STCG 3.14, LTCG 0.18, cess 0.13); 91% of gains ST; p95 43.0 |
| D3 − D0 after-tax gap | −1.85pp; 95% CI [−10.22, +6.54] (stationary block 8, 2,000 draws); P(gap ≤ 0) = 0.67 |
| after-tax weekly Sharpe D3 / D0 | 0.946 / 1.049 |
| D4 2019-01..2024-06 (Rs 20L) | gross 21.58, costs 1.11, STCG 0.95, LTCG 1.08, cess 0.08, **after tax 18.35** |

## Ambiguities and how they were resolved

1. **D1 sub-window 2017-26: a fresh-capital run from 2017-01-06.** Not a slice of the 2006 run. This is the reading
   the 60/40 anchor uses. A slice would carry 2006–16 lots, so its LT gains and tax would differ.
2. **When the March tax is paid versus the March rebalance's own gains.** The spec says "tax paid at the rebalance,
   before re-targeting", but the rebalance's sales realise gains in that same FY. Resolved by a fixed point: target
   weights are applied to (V − T), where T is the FY tax including the gains from those same sales, iterated to
   convergence (under ₹0.01).
3. **How TD is applied weekly:** r_fund = r_TRI + TD/52 (additive, the weekly analogue of the monthly −TD/12). Mom50
   TD = −0.6561% (td_feed). Midcap150 = −0.47% as printed in the spec. Recomputed here from funds 147622 / 148726 /
   148807 / 149389 as the median CAGR difference, it is −0.474%, so the two agree. Note that rp08_funds.json `td_feed`
   still says −0.636% (the fallback) for midcap150. The spec value was used, not the file value.
4. **Stamp duty and STT on the arbitrage leg:** applied (it is an equity-oriented MF under Q6 = equity). The spec
   lists them for "equity funds". The effect is negligible.
5. **Cost basis** = cash paid including stamp. **Proceeds** = net of STT.
6. **Order of carry-forward set-off:** b/f LTCL against LTCG first, then b/f STCL against STCG and then LTCG, oldest
   first. All of this happens before the ₹1.25L exemption. Losses can be used for 8 FYs after the loss year.
7. **Cash leg switch:** the Kotak arbitrage weekly return is used once Kotak has a NAV at both ends of the week (from
   the week ending 2013-01-18). Before that, HDFC Liquid regular − 0.30%/52.
8. **Weekly MTM:** holdings value after any tax paid. No deferred-tax liability is booked. The last point =
   after-tax liquidation value.
9. **Bootstrap:** stationary bootstrap with circular wrap. The 156-week path starts at 1, so a drawdown includes the
   first week. The RNG is numpy `default_rng(seed)`; the engine's draw scheme is unknown, so the seeds match in name
   only. The gap bootstrap seed is not specified in the spec: 20261202 was used. Its CAGR uses n·7/365.25 years.
10. **Waterfall attribution is sequential:** STCG-only, then +LTCG, then ×1.04. Each step is a separate path, and the
    set-off is always computed in full.
11. **"Scaled to ₹20L":** the trade P&L and NAV are multiplied by 2. The books were *not* re-run at eq0 = 20L, which
    would change ADV-cap binding and rounding.
12. **D3 terminal liquidation: an open question.** The 0001 engine does not close open positions at the end. Their
    unrealised gain is ₹12.28L at 20L scale, recovered as final equity − initial − Σ trade pnl. In the base it is
    taxed as **ST** at the last date, with no exit cost. Variants: as LT gives 18.38%; untaxed gives 18.53%. The
    spec's "net P&L on closed trades" + "on the liquidation value" do not say which to use. **The range is 0.25pp.**
13. **D3/D0 pairing:** D3 after-tax NAV sampled at D0's Fridays (last value on or before). D3's terminal 2026-06-30
    value, which carries the liquidation tax, is put on the last Friday (2026-06-26). Without this, W-FRI resampling
    pushes D3's final tax into a week D0 does not have.
14. **D4 partial exits:** the ledger books a trade's whole net_pnl at its final exit_date. Earlier tranches are not
    dated separately [assumed engine-ledger limit]. Ledger Σnet_pnl and the NAV change differ by ₹7,173 (unscaled),
    which is not reconciled here.
15. **D4 gross** = `R94.backtest(cost_off=True)` driven exactly as `replay()` drives it, since `replay()` has no
    cost switch.
16. **FY-end payment date** = the last NAV date where fy(next date) ≠ fy(date), plus the final date (addendum §0).
    D4 pays on 2019-03-29 and 2024-03-28 (weekend 31 Marches). D4's largest payment, ₹3.60L, is at 2024-06-28: the
    end-of-sample liquidation.

## Note on §5 (no adjudication)

D4 here gives STCG 0.95 / LTCG 1.08 / after tax 18.35. That is identical, to 2dp, to the earlier replica figures the
addendum quotes. If the engine's corrected D4 still differs, the §0 payment-date fix is not the whole cause.
