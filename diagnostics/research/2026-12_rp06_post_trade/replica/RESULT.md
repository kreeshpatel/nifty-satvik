# RP-06 blind replica — RESULT

Built from `diagnostics/research/2026-12_rp06_post_trade_METHOD.md` only (plus the #242 and #244 METHOD docs for
beta, cluster and ATR13w). The engine script and the study's output folder were not opened. Nothing from `nq/` was imported.
Code: `replica.py`. Numbers: `replica_results.json`.

Inputs: `results/issued_calls.json` as_of 2026-11-27, 22 EXITED rows. Price cache `C:/ns-techm/data/ohlcv.pkl`,
sha256 `523aca00…db59152`, 2025-01-30..2026-11-27. Midcap 150 TRI csv to 2026-11-13; every exit is on or before
2026-10-26. PIT clusters: the last month-end is 2026-06-29, so every call uses that snapshot.

## Headline

| quantity | replica |
|---|---|
| n closed calls | 22 |
| 2x2: good process / good outcome | 1 (SAIL) |
| 2x2: good process / bad outcome | 20 |
| 2x2: bad process / good outcome | 0 |
| 2x2: bad process / bad outcome | 1 (MANAPPURAM, score 3) |
| average process score | 4.455 (date-gated zone variant: 4.545) |
| pass rate P1 zone | 0.545 (date-gated variant 0.636) |
| pass rate P2 size | 1.000 |
| pass rate P3 stop | 0.955 (M&MFIN fails: stop0 324.9 vs card stop 317.6) |
| pass rate P4 exit | 1.000 |
| pass rate P5 slippage | 0.955 (MANAPPURAM fails, see A13) |
| loss share over 21 losing calls (sum R = −30.48): market | 0.703 |
| cluster | −0.041 |
| stock-specific (residual) | −0.146 |
| gap | 0.425 |
| slippage | 0.059 |
| mean designed R | −1.384 |
| mean hybrid R | −0.974 |
| mean excess R | −0.355 |

The 2x2 is the same under every variant tried (A1 zone gate, A3 strict next-session check).

## Ambiguities and how they were resolved

- **A1. Buy zone (P1).** The spec says to use `buy_zone_*` "where the card printed them (cards from 2026-08-12)". But
  HINDALCO and UNIONBANK were issued 2026-08-07 and still carry `buy_zone_*`, and both fills sit above `buy_zone_high`
  and inside `band_*`. Primary: use `buy_zone` wherever it is non-null (P1 = 12/22). Variant: use it only for cards
  issued on or after 2026-08-12 (P1 = 14/22). **This is a coin-flip. Average score is 4.455 vs 4.545; the 2x2 does not
  change.**
- **A2. Rule size (P2).** "entry" in the risk-per-share is read as the fill: risk = fill − stop0, as the spec says
  "at the fill". The 20% notional cap binds on all 22 calls whichever reading is used, so P2 is 22/22 either way.
- **A3. Stop honoured (P3).** Primary: |stop0/stop − 1| ≤ 0.5%, and for stop and stop_part exits, the last weekly
  close strictly before `exit_date` < stop0 (this is the spec's "checked on the price cache" line). Variant: also
  require `exit_date` to be the first session after that week's last session. All 20 stop exits pass both.
- **A4. ADV tier (P5).** The 20-day rupee ADV is mean(Close × Volume) over the 20 sessions strictly before entry,
  computed on the vendor-adjusted cache, in crore (1e7). The spec itself labels the tiering [assumed].
- **A5. Weekly close.** The last session of the ISO week (Mon–Sun). In holiday weeks this can fall on a Thursday
  (2026-10-01).
- **A6. R_slip denominator.** Taken as the spec writes it: card_entry − stop0. The other price terms use fill − stop0.
  Note that `r_multiple` itself is on fill − stop0: for 3MINDIA, (35170 − 35790)/(35790 − 34710) = −0.574, against a
  stored −0.57. The mixed denominators are in the spec, not introduced here, and they feed the residual.
- **A7. Beta "as-of aligned".** The #242 fix is not defined beyond the phrase. Implemented as: the 126 stock sessions
  strictly before entry, with the TRI forward-filled onto the stock's own dates, OLS slope = cov/var on daily returns,
  needing at least 100 returns. All 22 calls have 126.
- **A8. r_mkt window.** The TRI close on the last TRI date strictly before `entry_date`, to the last TRI date strictly
  before `exit_date`.
- **A9. Cluster.** Peers are the snapshot at the latest month-end strictly before entry (2026-06-29 for all), with the
  ticker excluded. The return is the equal-weight mean of close(d1)/close(d0) − 1 over the same two dates as r_mkt.
  Only peers with both closes in the cache are used. USHAMART has 4 peers, BANDHANBNK 8; the rest have 10–50.
- **A10. Hybrid R "entry".** Taken as the fill: hybrid = R × (fill − stop0)/max(fill − stop0, ATR13w).
- **A11. ATR13w.** A simple mean (not Wilder) of the weekly true range over the 13 ISO weeks up to and including the
  week of `issued_date` (the signal week). Wilder smoothing would change hybrid R. This is a choice; the #244 doc does
  not say which.
- **A12. "Losing calls"** = R ≤ 0, the complement of good outcome. In this data that is identical to R < 0: 21 calls,
  SAIL (+0.03) is the only winner.
- **A13. P5 against the adjusted cache.** For MANAPPURAM, fill/open = exit/open = 1.00339. That constant ratio is the
  signature of a later back-adjustment (a dividend) in the vendor cache, not of slippage. P5 fails for it only
  because of artifact check 5. If it passed, MANAPPURAM would score 4 and the 2x2 would become 21 good-process calls:
  1 good outcome / 20 bad outcome / 0 / 0. Every other fill equals the cache open to float precision, which suggests
  the record's fills were taken from that cache.
- **A14. stop_part (SAIL, USHAMART).** Handled as the spec says: stop0 for P3 and R_gap, and the whole exit_price is
  treated as one exit. Both are long holds with large beta-times-market terms (R_mkt −4.4 and −4.9), so the residual is
  +5.7 and +5.2. SAIL is a winner, so it is not in the loss shares. USHAMART is in them, and it alone flips the sign of
  the stock share. Excluding USHAMART, the stock residual summed over the losing calls is 4.456 − 5.198 = −0.742,
  over sum R −29.74, which is a stock share of **+0.025** instead of −0.146 (arithmetic on the per-call table).
- **A15. Exit-reason set.** "pattern/tranche" is read as accepting `pattern`, `tranche` or the literal string. Only
  stop, stop_part and sma_break occur in this data, so the reading does not matter here.
