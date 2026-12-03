# RP-06 addendum: blind replica, RESULT and ambiguities

The replica was written from these METHOD documents only: the addendum, the post-trade METHOD, #244 and #242. It did
not read `diag_rp06_post_trade_2026_12.py`, the existing `replica/` folder, or any `per_call*.csv` / `rp06*.json`. No
`nq/` import. Script: `replica_addendum.py`. Outputs: `replica_results.json` and `replica_table.csv` (one row per call,
every intermediate).

**Inputs** (the sha256 values are in the JSON):
- `results/issued_calls.json`, as_of 2026-11-27;
- `C:/ns-techm/data/ohlcv.pkl` (sha256 523aca00…59152), last bar 2026-11-27;
- Midcap 150 TRI, last date 2026-11-13;
- `data/peer_clusters.parquet`.

**Anchors reproduced:**
- The closed mean designed R is −1.384, the same as the ledger's `risk_summary.closed.expectancy_r`.
- The mean `r_now` over the 38 non-CA-pending calls is −0.426, the same as the ledger's `risk_summary.all`.

## Headline

| set | n | mean designed R | mean hybrid R | mean excess R | share R>0 (designed / hybrid / excess) | mean score |
|---|---|---|---|---|---|---|
| closed (EXITED) | 22 | −1.384 | −0.974 | −0.355 | 4.5% / 4.5% / 22.7% | 4.455 / 5 |
| open (FILLED) | 17 | +0.649 | +0.455 | +0.687 | 76.5% / 76.5% / 76.5% | 3.529 / 4 |
| all | 39 | −0.498 | −0.351 | +0.099 | 35.9% / 35.9% / 46.2% | n/a (mixed scales) |
| all, without TECHM (CA pending) | 38 | −0.347 | −0.196 | +0.281 | 36.8% / 36.8% / 47.4% | n/a |
| open, without TECHM | 16 | +1.079 | +0.873 | +1.156 | 81.3% / 81.3% / 81.3% | 3.625 / 4 |

**2×2, all calls** (closed: good process = score ≥ 4 of 5; open: good process = score ≥ 3 of 4; good outcome = designed
R > 0):

| | R>0 | R≤0 |
|---|---|---|
| good process | 13 (1 closed + 12 open) | 23 (20 closed + 3 open) |
| bad process | 1 (0 closed + 1 open) | 2 (1 closed, MANAPPURAM + 1 open, TECHM) |

Without TECHM, the bad-process / bad-outcome cell is 1.

**Stock-specific share over losing closed calls** (R < 0), Σ component / Σ R:

| set | n | ΣR | market | cluster | stock | gap | slippage |
|---|---|---|---|---|---|---|---|
| with USHAMART | 21 | −30.48 | 70.3% | −4.1% | **−14.6%** | 42.5% | 5.9% |
| without USHAMART | 20 | −29.74 | 55.4% | −1.9% | **+2.5%** | 38.3% | 5.7% |

These shares are near zero and change sign with one name, so a relative (5%) tolerance means nothing here. Compare
them in percentage points.

## Ambiguities and how each was resolved (A = a judgement call; a match that depends on one is coincidental)

1. **Which calls are open.** The spec says every `state == "FILLED"` call, which gives 17 and includes TECHM
   (`corporate_action_pending = true`). The vendor cache is demerger-adjusted (open on the entry day 872.78 vs fill
   1745.57), so last close − fill gives R = −6.23, an artifact. Primary: 17 by the letter. Shown beside it: without
   TECHM. A sensitivity on the cache basis puts TECHM's R at +0.51. **A.**
2. **Designed R for open calls** = (close on 2026-11-27 − fill) / (fill − stop0), with partial books ignored. This
   differs from `r_now` for ENGINERSIN, PTCIL, ADANIPORTS, MCX and GESHIP (2026-09-11), which book partials. Clear in
   the spec.
3. **"entry" in hybrid R.** #244 says R × (entry − stop)/max(entry − stop, ATR13w). I used **fill** − stop0, consistent
   with R's own denominator. Using card_entry instead changes the all-calls mean by less than 0.001 (−0.3506 vs
   −0.3508), but the open mean moves from 0.455 to 0.478. **A.**
4. **ATR13w.** The weekly true range uses ISO-week bars from the daily cache (H = max, L = min, C = last). It is a
   **simple mean** of the last 13 TRs (not Wilder), over weeks up to and including the ISO week of `issued_date`
   (ACE/BALRAMCHIN were issued on Sunday 2026-11-08, which falls in the same ISO week as Friday 2026-11-06). **A**
   (simple vs Wilder).
5. **Excess R for open calls when the TRI ends on 2026-11-13 but the mark is 2026-11-27.** "Excess vs the TRI to its
   last date" was read as: the trade R at 2026-11-27 minus r_mkt from the close before entry to the TRI's last date,
   as-of. So calls entered on 2026-11-16 or 2026-11-23 (RBLBANK, UNIONBANK-2, ADANIENSOL, APOLLOHOSP, GLAXO) get
   r_mkt = 0 and excess = R. Alternative: NaN when the window starts at or after the TRI's end. That gives n = 12 open
   / 34 all, open mean +1.060, all mean +0.144. This is a mismatched window either way. **A**, and the excess mean
   depends on it.
6. **Excess R for closed calls.** The post-trade definition is used: r_mkt from the close before entry to the close
   before exit, × fill/(fill − stop0). #244's "entry−1 .. exit" would use the exit close instead. **A.**
7. **Slippage tier ADV.** The mean of close × volume over the 20 sessions strictly before entry; > ₹1e9 is large,
   > ₹1e8 is mid. The window is **A**. Using the cache open on the entry date.
8. **Zone.** `buy_zone_low..high` where printed, else `band_low..high`, inclusive. Many fills fall just outside the
   printed buy zone while inside the band (APLAPOLLO, MCX, STARHEALTH, BALRAMCHIN, HINDALCO, …). The point counts
   these as misses by the spec's letter.
9. **Size point.** Rule shares = min(20,000/(fill − stop0), 200,000/fill), compared with `shares` within 1%. Every call
   passes.
10. **Stop point for closed stop exits** is read as a conjunction: stop0 ≈ card stop within 0.5% **and** the last
    completed ISO week's close strictly before the exit's week is < stop0. Every stop exit triggers. The one stop-point
    failure is M&MFIN (stop0 324.9 vs card 317.6, 2.3%). **A** (conjunction, and which week counts).
11. **Exit point.** `exit_reason` in {stop, stop_part, sma_break, time, pattern, tranche}, and |exit_price / cache open
    on exit_date − 1| ≤ 0.5%. Every call passes.
12. **β.** The 127 closes before entry give 126 daily returns. The TRI is aligned as-of to the stock's dates. OLS slope,
    with at least 100 observations required (#242).
13. **Cluster return.** The PIT month-end strictly before entry, the ticker excluded. The equal-weight mean of peer
    close ratios over the same d0..d1. Peers missing from the cache or without bars spanning d0..d1 are dropped (the
    count is in `n_peers`). **A** (peer drop rule).
14. **Denominators of the outcome split.** R_slip uses card_entry − stop0, as the spec states; every other term uses
    fill − stop0. Kept as written, although the mixed denominators mean the residual absorbs the difference.
15. **"Losing" = R < 0** (strict), using `r_multiple`. SAIL (stop_part, +0.03) is not a loser. USHAMART's
    `r_multiple` (−0.74) is partial-weighted, while its price terms run to the full exit (price R ≈ −2.57). That is why
    its residual is +5.2R and why the stock share flips sign without it. This is the spec's artifact check 2 showing up
    as the dominant effect.
16. **MANAPPURAM.** The fill is 1.00339× the cache open, so it fails the slippage point (score 3/5, the only closed
    call with bad process). It is flagged and kept.
17. **"share with R > 0"** is reported for each of designed, hybrid and excess R. The spec does not say which R. **A.**
