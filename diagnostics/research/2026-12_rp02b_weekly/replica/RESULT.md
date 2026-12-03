# RP-02b blind replica — result

Written only from the two method documents. Nothing imported from `pipelines/` or `nq/`. The only #246 output read was
the `td_feed` key of `2026-12_index_sleeve/rp08_funds.json`. Not committed.

Code: `replica.py`. Output: `replica_results.json`. Runtime about 2 minutes.

## Numbers (replica)

| item | replica |
|---|---|
| Anchor 60/40, 2017-01-06..2026-06-26, TRI − 0.30% TER: after-tax CAGR | 15.58% |
| p95 at block 8 (median over 5 seeds; range) | 24.55 (24.51–24.95) |
| p95 at block 26 | 22.04 (22.01–22.41) |
| Anchor with measured TD (−0.656%): CAGR / p95 at block 8 / p95 at block 26 | 15.34% / 24.63 / 22.19 |
| Full 60/40, 2006-04-07..2026-11-27: after-tax CAGR | 14.37% |
| p95 at block 26 (seed range; median) | 40.32–41.72 (41.48) |
| 2008 replay DD / 2020 / 2024-26 | 50.49 / 19.06 / 15.12 |
| Frontier at a 25% cap: min / median / max | 11.32 / 11.39 / 11.66 |
| Frontier at a 35% cap | 13.17 / 13.17 / 13.33 |
| Frontier at a 50% cap | 15.39 / 15.39 / 15.76 |
| Return per extra DD point: 25→35 / 35→50 | 0.178 / 0.148 pp per pp |
| Cells evaluated | 315 grid + 45 single-leg = 360 |
| H2H at p95 = 25 (median CAGR over seeds, range, e*) | Mom50 11.54 (11.50–11.54, e* 0.344) · Midcap150 10.22 (10.20–10.28, e* 0.359) · Nifty500 9.35 (9.33–9.39, e* 0.444) · Nifty50 9.19 (9.19–9.24, e* 0.485) |
| H2H at p95 = 35 | Mom50 13.27 · Midcap150 11.26 · Nifty500 10.05 · Nifty50 9.82 |
| TD medians | Midcap150 −0.474% · Nifty500 −0.320% · Nifty50 −0.359% |

Fund TDs: Midcap150 147622 −0.279, 148726 −0.550, 148807 −0.399, 149389 −0.575. Nifty500 147625 −0.444, 152731
−0.196. Nifty50 120716 −0.377, 119063 −0.341 (all % a year).

## Ambiguities and how they were resolved

1. **TD formula.** "Annualised difference over the common period" could be a CAGR difference or a log difference.
   I used fund CAGR − TRI CAGR, from the first fund NAV to the last common date, on common dates. I checked this
   against the Momentum 50 value in `td_feed`. Fund 150902 gives −0.006561242423, the same as the feed's median to
   every digit printed. A log difference gives −0.00560, so this choice is **confirmed, not guessed**.
2. **TD sign.** The spec says "fund return = TRI return − TD/12", but the feed's TDs are negative (fund − TRI).
   Taken literally, that would add return. I applied it as a haircut: weekly return = TRI return + TD/52 (TD < 0).
   This is the intent, but it is a resolution, not a reading.
3. **Weekly TD and TER scaling.** I used additive /52 per week. Compounding it instead would make an immaterial
   difference.
4. **When the cash proxy switches to Kotak.** I use the Kotak return for a week only when Kotak has a NAV on both
   Fridays. Kotak's first NAV is 2013-01-07, so 353 weeks are on the proxy.
5. **Tax and rebalance timing.** The spec says the FY's tax is paid at the March rebalance "before re-targeting", but
   the rebalance sales are themselves gains of that FY. I solved a fixed point: V_post = V − tax(sales needed to
   retarget V_post), iterated to 1e-6. Tax is paid by shrinking the retarget base; overweight legs are sold FIFO
   and underweight legs are bought. **A coin-flip choice.** The alternative is to pay the prior realised tax and
   then retarget, which would defer the tax on the March sales by a year.
6. **Set-off order.** First within the year: net ST, net LT, then a net STCL against LTCG. Then brought-forward
   losses, oldest first: a b/f STCL goes against STCG and then LTCG; a b/f LTCL against LTCG only. The ₹1.25L
   exemption applies after set-off. A loss from FY y is usable through FY y+8. The rates are 20 / 12.5 for every
   year, with no historical regime, as the spec states.
7. **Terminal week.** The last weekly NAV is the post-tax liquidation value, so the last bootstrap return includes
   the terminal tax. Excluding it would also be defensible; the effect is small.
8. **The March rebalance date** is the last W-FRI Friday in March in the grid, valued at the last print on or
   before it. There is no rebalance at week 0.
9. **Anchor window.** "2017-01..2026-06" was taken as the first Friday of January 2017 (bought there) to the last
   Friday of June 2026, with liquidation there. **Assumed.** Starting at the last Friday of 2016 would shift it
   slightly.
10. **Stationary bootstrap mechanics.** Politis–Romano, circular wrap. At each step, with probability 1/block, a
    fresh uniform start; otherwise the next index. `numpy.default_rng(seed)`. The draw order is first starts,
    then the jump uniforms, then the fresh indices. The max DD includes the path's starting value 1.0, and p95 is
    `np.percentile` (linear). The random stream **cannot** match the original's draw for draw, so only seed ranges
    are comparable.
11. **The anchor bootstrap** uses its own index matrix (same seeds, N = anchor weeks).
12. **The replay** is the worst drawdown from the running peak of a slice that starts at the last Friday before the
    window. The peak is reset at that point, not taken from the full history.
13. **Frontier feasibility** is p95 ≤ cap, inclusive.
14. **Head-to-head.** I take the first grid crossing p95[i] ≤ cap < p95[i+1] and interpolate e and CAGR linearly.
    Every seed had a crossing, so none reached e = 1 or fell below the grid at a 25 or 35% cap. For Momentum 50, the
    100:0 grid column is the single leg.
15. **Midcap 150 TD.** `td_feed` holds midcap150 = −0.636%, the #246 all-funds fallback. Per the RP-02b spec, I used
    the median of its own four funds instead (−0.474%).
16. **CAGR years** are calendar days / 365.25, from the first to the last Friday.

## Sanity checks (not part of the spec)

- The pre-tax full-window 60/40 is 15.20%, so the tax drag is 0.83pp.
- Momentum 50 TRI less its TD: 18.28% CAGR. Cash leg: 7.11%.
