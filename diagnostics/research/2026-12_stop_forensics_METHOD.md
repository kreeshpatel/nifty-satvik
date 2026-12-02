# Stop-loss forensics, 2026-12 — METHOD (written and committed before any result)

**Class: MEASUREMENT.** No rule change, no trial, no screen row, no sealed read, nothing adoptable. **Standing counts:
screens 25 · sealed opens 4 · n_trials 3** (session brief, from `diagnostics/research/n_trials.json` and
`diagnostics/research/label_screen_ledger.md`; this study changes none of them).

**Goal line.** Roadmap System 6 (Risk manager: stop design) and System 3 inputs, P1 measurement: find out why trades
get stopped, so the January review can pre-register any stop or entry hypothesis against a measured cause rather than
an anecdote. This moves the system toward the mission by showing whether the stop losses that eat the swing book's
risk-adjusted return come from something a rule could reach.

**Not used:** the banked 0116/0117 context/label parquet (`research/substrate/context_windows.parquet`). Every
backtest trade here comes from a fresh engine replay. Using that parquet would be screen #26.
**Holdout guard:** the backtest parts read prices cut at 2024-06-30 (`nq.lab.runs.CUT`, asserted by
`cut_universe` / `prepare_context`). The script also aborts if any backtest exit falls after the cut.

Script: `pipelines/diagnostics/diag_stop_forensics_2026_12.py` (the line numbers below refer to it).

---

## 1. Data

| set | source | what |
|---|---|---|
| **A live** | `results/attribution_ledger.csv` (call records, bought on/after 2026-07-01) + `results/paper_trades_10l.jsonl` (Rs 10L book) | Every call record with state closed or open. A record is **funded** if the Rs 10L book holds the same (ticker, entry date). Rs 10L rows marked `exit_unknown` are counted and listed, never imputed. Prices: the live cron's OHLCV cache (path and sha256 recorded in the JSON), Midcap150 TRI to its last committed date. |
| **B_unc backtest (powered)** | `nq.lab.runs.replay({"uncapped": True})`, fresh run, checked equal to `lab_cache/837c4624…` | Every Grade-A fill the engine makes on 2019-01-01..2024-06-28 with no seat cap. This is the set the tests run on. |
| **B_cap backtest (live book)** | `nq.lab.runs.replay({})`, fresh run, checked equal to `lab_cache/4009e76e…` | The capped live book (₹10L, 20% notional cap, PIT membership). Described only; too few trades to test. |
| **C placebo** | stress suite `SwingControls.build("N2", k)` (`explore_stress_suite.py`), seeds k = 0..9, run on the **B_unc config** | Random entries (a random ticker and week, a random CRS so Grade-A is a random top-5) with **swing's own exits** and the engine unchanged. Seeded exactly as the suite seeds N2. |

**Two scope notes, both fixed before any run.**
- *N4 is not usable as the placebo.* N4 (`2026-11-19_stress_suite.md`, Harness Step B) has random entries **and random
  exits**, with stops, tranches and SMA exits all disabled. It contains no stopped trade, so it cannot be compared
  stop-for-stop. The placebo the request describes ("random entry, same exit") is **N2**.
- *The stress-suite cache is absent and never held trades.* `.cache/stress_suite/` is not on this machine. In any case
  `run_swing` stored only NAV, trade count and stop count per seed, not ledgers. So the N2 trades are **regenerated**
  from the committed generator. They run on the B_unc config, not the suite's capped config, so that placebo and
  backtest go through the same seat rule. 10 seeds rather than 100, for runtime. Seeds share one market history (as
  the suite says), so they are not independent; the bootstrap below is clustered on entry week across seeds.

**Groups** (`group_of`, line 282):
- **S stopped**: exit reason `stop` or `stop_part` (a full stop, or a stop after a partial book).
- **W winner**: a closed, non-stop exit with R > 0.
- **O other**: a closed, non-stop exit with R ≤ 0, e.g. an SMA-break loser. Reported, not in the S/W contrast.
- **E open**: `eos` (backtest, open at the cut) or open (live). Excluded from all R statistics.

**Degenerate stops** (stop distance under 0.5% of entry, the live guard's `MIN_STOP_DISTANCE`) are excluded from every
R-based number and every test, and counted. In B_unc this is VMART 2019-05-06, R −389.75.

## 2. Anchors (rule 4), checked before any result; the script aborts on a mismatch

- B_cap: Sharpe **1.025**, MaxDD **−40.1%** (the live-book replay of record, `nq/lab/runs.py::replay` docstring).
- B_unc: total R, filtered (degenerate excluded), marked-at-cut (eos included) = **650.2R**, which is the "live A"
  anchor in CLAUDE.md. The unfiltered total (260.44R) is reported beside it.

## 3. Per-trade columns (every trade in A, B, C)

Notation: e is the entry session, x the exit-fill session, `entry` the entry fill, `stop0` the initial stop,
risk = entry − stop0. C_t, O_t, H_t, L_t are the trade's own daily bars. TRI is the Nifty Midcap 150 TRI daily close.

1. **Market vs stock.** β is the OLS slope of daily close-to-close stock returns on TRI returns over the 126 sessions
   before e, needing at least 100 (`beta_at`, line 113). Peers are the ticker's PIT cluster in
   `data/peer_clusters.parquet` at the latest month-end strictly before e, the ticker itself excluded
   (`cluster_peers`, 132). The cluster return is the equal-weight mean of peers' close ratio (`peer_ret`, 144).
   - *Holding window* (post-mortem table): from the close before e to the close before x.
     - r_trade = exit_px/entry − 1.
     - market part m = β·TRI return.
     - cluster part c = cluster return − TRI return.
     - idio = r_trade − m − c.
     - share explained (losses only) = clip((m + c)/r_trade, 0, 1) (line 244).
   - *Fixed window, for the tests*, because holding windows differ by group (stopped trades are short):
     - `mkt20_beta` = β × TRI return from the close before e to e + 19 sessions.
     - `clx20` = cluster return − TRI return over the same window (lines 228–229).
2. **Entry quality.** The signal week is the ISO week before the entry window's first day: the engine's own
   `entry_win` for B and C, the bought date for A. Let s_end be its last session and s_first its first.
   - `sig_day_ret` = C[s_end]/C[s_end−1] − 1.
   - `sig_week_ret` = C[s_end]/C[s_first−1] − 1.
   - `dist_44d` = C[s_end]/mean(C over the 44 sessions ending s_end) − 1. This is the **44-day** average as asked.
     The setup line itself is the 44-week SMA.
   - `mon_gap` = O[s_end+1]/C[s_end] − 1 (lines 198–201).
   - Fill location: the zone is the signal-week low..high, the engine's band. `zone_pos` = (entry − lo)/(hi − lo),
     and `fill_loc` is inside, below or above (line 207). The engine fills only strictly inside the band, so in B and
     C `fill_loc` is always "inside". The categorical is therefore live description only, and **`zone_pos` (where
     inside the band) is what gets tested**. For A, the card's own zone (`buy_zone_low` = entry on most cards) is a
     different object; it is kept as a column and not used.
3. **Stop geometry.** `stop_pct` = risk/entry (line 182). `stop_atr` = risk/ATR63, where ATR63 is the simple mean of
   the daily true range over the 63 sessions before e (line 215).
4. **Gap-through** (S only). `gap_r` = max(0, stop level at exit − exit_px)/risk (line 277).
   - Stop level at exit = the last `stop_ratchet` `stop_after` in the engine's event log, else stop0.
   - Live has no ratchet stream for call records, so stop0 is used; the ledger's own `beyond_stop_r` is kept beside it.
   - The engine stop triggers on a weekly close and fills at the next open, so gap-through is mostly that week's slide
     plus the Monday gap.
5. **Events.** All windows are [e, e+19 sessions] for the tests (`ev_*20`), and [e, x] for the post-mortem (`ev_*_hold`):
   - results broadcast: `first_tradable_session` in `data/events_results.parquet`;
   - corporate action: an ex-date in the demerger register, the demerger list or the post-harvest addendum
     (`data/corporate_actions_*`);
   - surveillance stage change: the ASM/GSM stage on any effective date in the window differs from the stage in force
     at e (`data/asm_events.parquet`, `surv_change`, 164);
   - price-limit hit: any row for the symbol in `data/nse_bands/band_hitters.parquet` (either side).
6. **Concentration** (S only; `concentration`, 470). The number of other stopped trades in the same book, and the same
   seed for C, whose exit falls in the same ISO week, and how many of those share the trade's PIT cluster.
   Descriptive.
7. **Regime at entry**, from TRI at the session before e (lines 268–271).
   - `reg_dd252` = close / max(last 252 closes) − 1.
   - Trend state: up if close > SMA50 > SMA200, down if close < SMA50 < SMA200, else mixed.
   - The test uses `reg_trend_up` (1 = up).
8. **Speed.** `sessions` = sessions from e to x. MAE/MFE in R come from the daily lows/highs from e to the session
   before x, plus the exit fill (line 249). Also sessions to the first daily low at or below stop0. Descriptive only:
   for a stopped trade, MAE ≤ −1R by construction, so comparing it against winners is a tautology (and 0117 already
   showed the post-entry path does not identify stops in flight).

## 4. Analysis — the test, fixed now

**Test family: 15 features.** `mkt20_beta`, `clx20`, `sig_day_ret`, `sig_week_ret`, `dist_44d`, `zone_pos`,
`mon_gap`, `stop_pct`, `stop_atr`, `ev_results20`, `ev_ca20`, `ev_surv20`, `ev_limit20`, `reg_dd252`, `reg_trend_up`.
These are the request's eight families, restricted to quantities defined for both stopped trades and winners on a
common window. Gap-through, concentration, speed and MAE/MFE are defined only for stops, or are tautological, so they
are described and not tested. **30 tests: 15 features × 2 contrasts.**

For each feature, on B_unc and C with degenerate stops excluded (`comparison_table`, 382):
- **Δ_SW** = mean(f | S) − mean(f | W) in B_unc. Binary features are rates.
- **DiD** = Δ_SW(B_unc) − Δ_SW(C). This asks whether stopped and winning trades differ by more than random entries
  through the same exits make them differ.
- Reported, not gating: mean(f | S, B_unc) − mean(f | S, C), and Δ_SW in C on its own.
- **CIs**: a cluster bootstrap, 2,000 resamples, seed 20261202, resampling entry ISO weeks with replacement
  (`_boot_diff`, 348). B and C are resampled independently. C's weeks pool all seeds.
- p-values: two-sided, from the bootstrap sign share with a +1 correction (`_p`, 366).
- **Holm** across all 30 p-values jointly (`holm`, 373).

**A feature is a CANDIDATE flaw only if** all of these hold:
- the 95% CI of Δ_SW (B_unc) excludes 0;
- the 95% CI of DiD excludes 0;
- the two have the same sign;
- both Holm-adjusted p < 0.05.

Otherwise it is not a candidate, however large the live description looks. **Live (A) is description only**: medians
by group, no test (one closed live winner).

**Owner hypothesis.** Terciles of `sig_day_ret` and of `sig_week_ret` (`tercile_table`, 418):
- Tercile edges come from the B_unc closed, non-degenerate trades. The same edges are applied to C, B_cap and A.
- Reported per tercile: n, mean net R, stop rate, ΣR.
- T3 − T1 differences in mean R and in stop rate get week-cluster bootstrap CIs.
- These are 4 extra tests, Holm-adjusted among themselves, and stated as such.

**Hindsight bounds — labelled HINDSIGHT, not a rule** (`hindsight_bound`, 445). For each candidate, and for the two
owner-hypothesis features whatever their test result:
- "Avoid the flaw" means: drop every closed B_unc trade in the feature's worst tercile. The worst tercile is the top
  one if Δ_SW > 0, the bottom one otherwise.
- R saved = −ΣR of those trades, by entry year, plus the number of years with a positive sign.
- The same cut is applied to C, as the mechanical baseline.
- Dropping a tercile also drops its winners, so the bound can be negative.

## 5. Failure-mode tally for live stops — the rule, fixed before looking (`tally`, 457)

Applied **in this order**; the first rule that fires is the dominant cause, and every rule that fires is listed as a
flag:
1. **market**: share explained by market + cluster over the holding window > 0.60;
2. **stop inside noise**: stop distance < 1.0 × ATR63;
3. **gap**: gap-through > 0.30R;
4. otherwise **stock-specific**.

The same rule is applied to B_unc, B_cap and C stops, so the live mix can be read against the backtest's and the
placebo's. A results broadcast, corporate action or surveillance change inside the trade is shown in the owner table
as a note, never as a cause, because the rule above does not name it.

## 6. Ways the result could be an artifact of the method (rule 2), to be answered in the report

1. **Window length.** Stopped trades are short, so holding-window market and event exposure is not comparable to
   winners'. Mitigation: the tests use fixed 20-session windows.
2. **Mechanical exit coupling.** A tight stop stops more often for any entry. Mitigation: the DiD against the
   placebo, which has the same exits.
3. **Overlapping and dependent trades.** Many trades share a week, and placebo seeds share one history. Mitigation:
   the entry-week cluster bootstrap.
4. **Degenerate-R outliers.** Mitigation: the 0.5% floor, counted.
5. **Open trades at the cut** biasing R. Mitigation: E is excluded from R statistics.
6. **Survivorship and PIT.** Membership is PIT in the engine. Clusters are PIT (month-end before entry). The event
   files are PIT-stamped (first tradable session, effective date).
7. **Uncapped vs live seats.** B_unc is not the funded book. B_cap is described beside it.
8. **Live price vendor.** The live OHLCV cache is vendor-adjusted, so live returns can differ from fills by dividend
   adjustments. Trade returns use the ledger's own fills.

## 7. Replica (rule 3)

A fresh `blind-replica` sub-agent gets this document and the per-trade input ledgers (fills and groups only, no
features), and recomputes the comparison table from the raw price and event files without reading the script. Both
numbers are reported. A difference above 5% relative on any decision-driving number (Δ_SW, DiD, CI edges for a
candidate, the live tally) stops the report until reconciled.

## 8. Prior findings any hypothesis must beat (cite and narrow)

- 0104 ext_cap tighten;
- 0105 hard stop (ΔSharpe −0.477);
- 0106 widen stop (−0.347);
- 0109 disaster floor (−0.071);
- 0117 post-entry (hindsight-only: whipsaw and false touch not identifiable at stop time);
- 0147 stop forensics (beyond-stop slippage is 37% of tracker loss, −0.05R on the funded book).

Each candidate, if any, is listed for January pre-registration with its economic reason and the prior it collides with.
**No rule change is proposed.**
