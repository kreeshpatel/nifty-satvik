# Blind replica — 2026-12 stop forensics (interpretations)

Built from `diagnostics/research/2026-12_stop_forensics_METHOD.md` §1, §3, §4, §5 and the fills CSVs only.
Code: `replica.py`. Output: `replica_results.json`, per-trade `replica_trades_{A,B,C}.csv`. Not committed.
Anchor check: B_unc filtered total R = 650.19 (spec 650.2), unfiltered 260.44. Degenerate: B 1 (VMART 2019-05-06),
C 574, A 0.

Interpretations I had to make where the spec is ambiguous (each could move a number):

1. **Session indexing.** e = first bar of the trade's own ticker on/after `entry_date`; x = first bar on/after
   `exit_date`. "Close before e" = bar e−1; "close before x" = bar x−1.
2. **β window.** 126 daily returns ending at bar e−1 (uses closes e−127..e−1). TRI sampled as-of each stock date, so
   TRI returns span the same date pairs as the stock's. OLS slope = cov/var, ddof=1. Needs ≥100 finite pairs.
3. **Fixed 20-session window.** From close at bar e−1 to close at bar e+19 (the spec's "e + 19 sessions").
   If bar e+19 is beyond the price data, `mkt20_beta`/`clx20` are NaN (not truncated). TRI as-of.
4. **Cluster return.** Peers = cluster members at the latest `month_end` strictly before e, self excluded. Each
   peer's close ratio needs an exact bar on both window dates in the same price file (no as-of fill for peers);
   peers with no bars are dropped; equal-weight mean of the rest. NaN if no peer survives.
   Backtest peers read the backtest price pickle; live peers read the live cache.
5. **Event windows.** [bar e, bar min(e+19, last bar)] inclusive, calendar-date comparison. Events truncated at the
   last bar of the price file (so the backtest never sees post-cut events).
6. **Corporate actions.** Union of all three files, all `kind`s in the post-harvest addendum (bonus included).
7. **Surveillance change.** Stage in force at e = stage of the latest `eff_date` strictly before e (0 if none).
   Fires if any `eff_date` in the window carries a stage different from that. Stage 0 treated as a stage.
8. **Band hitters.** Any row for the symbol in the window, any series, either side.
9. **Signal week.** Monday of win0's ISO week minus 7 days, through the following Sunday; sessions = the ticker's
   own bars in that range. `sig_day_ret` uses bar s_end−1 (may fall in the previous week if s_end is the week's
   first bar). `dist_44d` mean includes C[s_end]. `mon_gap` uses bar s_end+1, whatever its weekday.
10. **Zone.** lo/hi = min Low / max High over the signal-week bars. 1 B trade and 18 C trades print `zone_pos`
    a hair outside [0,1] (|err| < 0.0013): 2-dp rounding of the fill. Kept as computed.
11. **ATR63.** True range on bars e−63..e−1, TR uses the previous close; simple mean. Needs e ≥ 64.
12. **Regime.** TRI rows strictly before entry_date; dd252 = last / max(last 252 incl. last) − 1; SMA50, SMA200
    include the last close; requires ≥200 rows.
13. **Share explained.** Computed only when r_trade < 0 and m, c finite; else the market rule does not fire.
    r_trade = exit_px/entry − 1 even for `stop_part` (R includes the partial; r_trade does not).
14. **Gap.** `gap_r` uses the `stop_exit` column as given (equals stop0 in every A and B row).
15. **Tally.** Applied to group S non-degenerate (includes `stop_part`, incl. SAIL with R = +0.03).
16. **Means.** NaN features dropped per feature per group. Binary features as 0/1 means.
17. **Bootstrap.** Clusters = ISO (year, week) of `entry_date`; C pools seeds into one week set. B and C resampled
    independently; DiD replicate = B replicate − C replicate. Percentile 95% CI. Own seed 73312026 (not the spec's).
    p = 2·min((#≤0 + 1)/(n+1), (#≥0 + 1)/(n+1)), capped at 1. Holm over the 30 p-values.
18. **Terciles.** Edges = numpy linear quantiles 1/3, 2/3 of B_unc closed (S/W/O) non-degenerate values. Bins:
    T1 ≤ q1 < T2 ≤ q2 < T3. Stop rate = share of S among closed. T3−T1 CIs on the same week bootstrap.
