# Blind replica — 2026-12 index sleeve (RP-08, RP-02, RP-03, sizing run 2, RP-01)

Built from `diagnostics/research/2026-12_index_sleeve_METHOD.md` only. I did not open the original script, its outputs
or its report. Code: `replica.py`. Numbers: `replica_results.json`. Nothing is committed.

Shared helpers used: `nq.validation.dsr` (deflated_sharpe_ratio, expected_max_sharpe, lifetime_n_trials),
`nq.runner.research.after_tax_curve`. The bootstrap is a cached copy of `boot_dd`'s generator, and the script asserts
it gives the same result as `boot_dd`.

**Anchor check of the sizing pipeline.** On cap_a without the arbitrage leg, this code gives Sharpe 1.253 /
after-tax CAGR 24.1% / p95 43.0. #244 reports 1.253 / 24.1% / 43.6 (its own replica got 43.2).

## Headline table

| item | replica |
|---|---|
| RP-08 TD (annualised CAGR difference, fund − TRI) / TE: 150902 | −0.656% / 0.432% |
| 150738 | −1.384% / 0.498% |
| 152916 | −0.581% / 0.182% |
| 150428 (Quality 50) | −0.245% / 0.096% |
| 150313 (Quality 50) | −0.358% / 0.073% |
| TD feed: Momentum 50 / Quality 50 / Alpha LV30 | −0.656 / −0.3015 / −0.671 |
| TD feed: fallback for LV50, QLV30, AQLV30, Midcap150 (median of 9 equity funds) | −0.636 (−0.627 without the FOF) |
| RP-02 anchor 60/40, bought at the 2017-01 month-end, liquidated at 2026-06 | after-tax CAGR 14.91%, p95 19.07, max DD 15.80 |
| anchor variant, bought at the 2016-12 month-end | 15.48% / 18.86 / 15.80 |
| distinct cells | 315 |
| best cell at cap 25 | e 0.30, 100:0 (Mom only): CAGR 11.00, p95 24.59; replays 2008 17.10 (25.07 measured from Dec-07), 2020 7.66, 2024-26 6.16 |
| best cell at cap 35 | e 0.55, 50:50, B = Alpha Quality LV30: 12.45 / 34.60; replays 25.77 (35.58), 12.02, 12.85 |
| best cell at cap 50 | e 0.65, 100:0: 14.85 / 49.23; replays 40.29 (50.48), 17.49, 15.81 |
| RP-03 daily correlation of Mom50 with Q50 / LV50 / ALV30 / QLV30 / AQLV30 / M150, 2008-01..2009-03 | .950 / .888 / .916 / .850 / .884 / .975 |
| same, 2024-09..2026-06 | .924 / .812 / .842 / .747 / .826 / .972 |
| sizing, bf100 vs a | cap_a scaled, k 0.958; ΔSharpe (after tax) +0.184 [5–95: +0.066, +0.529]; ΔCAGR +4.92pp [−1.14, +12.24] |
| sizing, bf125 vs a | bf125 scaled, k 0.993; ΔSharpe +0.096 [−0.148, +0.424]; ΔCAGR +2.16pp [−6.25, +8.97] |
| sizing, bf150 vs a | cap_a scaled, k 0.966; ΔSharpe +0.092 [−0.112, +0.398]; ΔCAGR +3.52pp [−3.04, +12.35] |
| RP-01 pass DSR > 0.95, N = 141 / 80 / 111, raw | 0 / 0 / 0 (51 scorable) |
| same, after the haircut | 0 / 0 / 0 (both variance conventions) |
| t > 3 | 11 |
| expected-max Sharpe bar at N = 141, annualised | 1.301 (top DSR: 0148, 0.803) |

## Ambiguities resolved (each is a place where two careful people could differ)

**RP-08**
1. **"Annualised TD over the common period"**: I used CAGR(fund) − CAGR(TRI) over the dates both series have, from
   the first NAV to 2026-12-01. The alternative is the mean of daily differences × 252.
2. **TD sign.** TD = fund − TRI, so it is negative. In RP-02, monthly fund return = TRI return + TD/12, which is the
   METHOD's "TRI − TD/12" with TD read as a positive drag.
3. **Calendar-year TD.** Only years after the inception year, through 2025. The first year's return is measured
   from the first common date of the prior year.
4. **TE.** Daily returns on intersected dates only, so a gap compounds into one return; ddof 1; × √252.
5. **"All equity index funds" for the fallback.** I included all 9, the ICICI FOF among them: −0.636. Without the
   FOF it is −0.627. The FOF's TE is 4.8%, against the TRI and not its own ETF.
6. **Alpha LV30 feed.** The median of its 4 funds, FOF included: −0.671. Without the FOF it would be −0.636.
7. Midcap150 has no fund in the list, so it takes the fallback. It is not in the grid, so this does not matter.

**RP-02**
8. **The HDFC Liquid NAV has a ×100 jump on 2015-08-30** (a face-value change), and the METHOD is silent on it. I
   set that day's return to 0. It has no effect here, because liquid is used only through 2013-01.
9. **Month-end** is the last observation in the calendar month, per series. **Lot dates** are the TRI's last
   trading day in the month. This matters for the "> 365 days" test: a March-to-March lot can be held 363–367 days,
   so some annual top-up lots are short-term by calendar accident. With calendar month-ends, every non-leap
   March→March lot would be exactly 365 days and therefore short-term.
10. **Cash leg switch.** Liquid − 0.30%/yr/12 for months up to 2013-01. Kotak arbitrage from the 2013-02 return
    onward, Feb-end over Jan-end.
11. **Tax timing at the March rebalance.** Gains realised at the March rebalance belong to the FY ending that March.
    The tax T is solved by fixed point, so that the post-rebalance portfolio is (V − T) × targets and T is the tax
    on those same sales after set-off. This is my reading of "paid before re-targeting". The alternative, deferring
    the March sales to next year's bill, is a different number.
12. **Set-off order.** Current-year STCL against STCG, then LTCG; current-year LTCL against LTCG. Then
    brought-forward losses, oldest first: ST against STCG then LTCG, LT against LTCG. Then the ₹1.25L exemption is
    applied to the remaining LTCG. A loss can be used for 8 FYs after its own. Gains are netted within a category
    across lots and assets before set-off.
13. **Rates.** Flat 20% / 12.5% / ₹1.25L for every year since 2006, not the historical rates. The METHOD states no
    era rates.
14. **Risk series at the last month.** Pre-liquidation MTM. The terminal tax is not put into the MTM path.
15. **CAGR denominator.** Months / 12.
16. **Bootstrap.** `boot_dd` generator (seed 20261118 + 1000·12 + 36), wrap-around, NAV starting at 1. The same
    indices for every grid cell, because T = 247 for all of them. The original's seed is unknown, which leaves
    Monte Carlo noise of roughly ±0.3pp at p95.
17. **Replay "from the window's first value".** I took the first month-end inside the window. That **misses
    January 2008**: for the cap-25 winner the 2008 replay is 17.10 this way and 25.07 measured from the Dec-2007
    month-end. Both are in the JSON. This is the single most consequential ambiguity in the replays.
18. **Anchor window "2017-01..2026-06".** Bought at the 2017-01 month-end gives 14.91%. Bought at the 2016-12
    month-end, so that January's return counts, gives 15.48%. The ST-01 target of 14.97% sits between them, so the
    CAGR match is window-dependent.
19. **Ties in "best".** There are none in practice. Per-B tables include the shared 100:0 column.

**RP-03**
20. Daily returns are computed on each full series, inner-joined on dates, then restricted to the window. The
    first day's return uses the prior day's level. Pearson.

**Sizing run 2**
21. **Window.** 2019-03-01..2024-06-28, taken from #244's METHOD because this METHOD does not restate it. NAV is
    anchored at the first session on or after 2019-03-01.
22. **Which series the p95 is measured on.** It is unstated whether this is the pre-tax r′ or the after-tax series.
    Primary: pre-tax r′ = r + c·a, scaled as r″ = k·r′ + (1−k)·a·0.875, which is the formula exactly as written.
    Variant: the p95 on the after-tax series. The variant changes k slightly and flips the scaled book for bf150
    (k 0.998 on cap_bf150 instead of 0.966 on cap_a). ΔCAGR moves by 0.2–0.7pp.
23. **The scaled book's after-tax return** is k·(after-tax book + c·a·0.875) + (1−k)·a·0.875.
24. **"Sharpe"** is reported after tax, from daily returns (mean/std·√252). The pre-tax ΔSharpe is also in the JSON,
    and it is about 0.02–0.04 higher.
25. **c on dates with no position-log row** = 1 (all cash). c_{t−1} = cash/equity from the base plog; the first
    day defaults to 1.
26. **Arbitrage NAV** is forward-filled onto book dates. A missing day's return accrues on the next date.
27. **Taxes.** after_tax_curve runs on the full path NAV and every ledger trade (eos exits included), and the
    returns are sliced afterwards. The 2019 tax therefore includes Jan–Feb exits.
28. **Bisection.** 30 halvings on [0, 1]. The target is the unscaled book's median p95.
29. **CAGR.** Calendar days / 365.25, from the first to the last return date.

**RP-01**
30. Window parsing follows the brief: "YYYY" start → Jan 1; end "2026" → 2026-06-30, other years → Dec 31;
    "YYYY-MM" → the first or last day of the month.
31. **n_obs for daily data** = weekdays in the window (`np.busday_count`), not exchange sessions.
32. **sharpe_variance** = the ddof-1 variance of the per-period Sharpes across the 51 scorable rows. After the
    haircut I recomputed it on the haircut Sharpes. Keeping the raw variance also gives 0 passes.
33. **t > 3** = SR_annual × √years, with years = window days / 365.25. No alpha_t is present in the CSV.
34. Skew and kurtosis come from the CSV where present (0011's skew −0.253), else 0 and 3.
