# Circuit-lock realism (IDEA-33) — METHOD

**Committed before any outcome is computed.** **Class: MEASUREMENT.** No trial counter moves, there is no screen row and
no pre-registration, and no engine or live code changes. Every counterfactual runs on a patched in-memory copy or
through an existing engine hook. **Standing counts: screens 25 · sealed opens 4 · n_trials 3** (from
`diagnostics/research/n_trials.json` and `diagnostics/research/label_screen_ledger.md`).

**Goal line.** This serves ROADMAP System 7 (Execution: price-limit checks) and the mission's "proven by a forward
record rather than a backtest". It measures how much of the swing book's R and CAGR, and 0001's CAGR, come from fills
that could not have happened because the stock was locked at its price band.

**Prior work, cited and narrowed.** `diagnostics/research/2026-11-18_robust_sizing.md` §F5
(`pipelines/diagnostics/explore_circuit_lock_real_bands.py`) moved EXITS only. It used NSE's lower band-hitter list,
an older capped swing book (67 trades) and 0001's exits (13 of 2,951 moved). Its result was Sharpe 1.130 → 1.123 and
CAGR 21.73 → 21.67%. This study adds four things: (a) ENTRIES at upper locks, (b) the uncapped ledger and the live
config, (c) the live/paper record, and (d) 0001's BUYS. It also uses a price-based lock definition, cross-checked
against NSE's own band-hitter list.

## 1. Lock definition

**Data.**
- Bhavcopy (no band column) has prev_close, open, high, low and close.
- 2019-01-01..2026-12-03: `data/bhavcopy.parquet` (series EQ, BE, BZ).
- 2017-01-01..2018-12-31, for 0001 only: the NSE PR zips, `.cache/bhavcopy/raw/pr_YYYYMMDD.zip → PdDDMMYY.csv`
  (PREV_CL_PR, OPEN/HIGH/LOW/CLOSE_PRICE; series EQ/BE/BZ).
- When a symbol has more than one series on a date, EQ is used first, then BE, then BZ.
- Prices are raw (unadjusted). Both the band and prev_close are on NSE's ex-date-adjusted basis, which is the basis NSE
  uses for its band.
- Tickers are matched to bhavcopy symbols as-is, plus the `data/delisted_alias_map.json` renames (old → new, within
  valid_until), as F5 did.

**Primary — full-session lock (FULL).** Bands B = {2, 5, 10, 20}%. Write r = close / prev_close − 1.
- **Lower lock (L-FULL):** high == low == close (equal to the tick, |Δ| < 0.005), and |r − (−b)| ≤ 0.1pp for some b
  in B.
- **Upper lock (U-FULL):** the same, with +b.
- In both cases the whole session printed one price at the band, so the other side had no counterparty.

**Alternative, declared now — open lock (OPEN).**
- The engines fill at the session OPEN. A session can open locked and trade later, so for an open fill the open's
  state is what matters.
- **L-OPEN:** open == low, and open / prev_close − 1 within 0.1pp of −b.
- **U-OPEN:** open == high, and the same within 0.1pp of +b.
- U-OPEN is the live refusal rule (`nq/data/surveillance.py:207-211`: open == high, open ≥ upper band × (1 − 0.001)),
  with the band inferred from the price ratio instead of the NSE band list.
- FULL ⊂ OPEN. OPEN is reported as a sensitivity (an upper bound on the effect), never as the headline.

**Validation of the detector (data, not tuning).**
- Each FULL/OPEN flag on 2019-01-01..2026-12-01 is checked against NSE's own band-hitter list
  (`data/nse_bands/band_hitters.parquet`, side L/H). Reported: the share of flags that NSE lists on the same side.
- Where the NSE band file has the stock (`sec_list_bands.parquet`, from 2019-12-30), the share whose inferred b equals
  NSE's band_pct is also reported.
- Nothing is tuned on this check.

**Known limits.**
- The tick rounding of the band price can exceed 0.1pp for a stock under about ₹50. Locks there can be missed.
- F&O names have no band and cannot lock in this sense. The detector should not flag them; any F&O flag is reported.
- Market-wide halts (2020-03-13, 2020-03-23) are not stock locks.

## 2. Universes and windows

| book | source | window | sealed rule |
|---|---|---|---|
| **S-file:** uncapped swing ledger as committed | `research/substrate/tv_review/all_trades_uncapped.csv` (`pipelines/report/export_all_trades.py:46-48`: A-only + LIVE_DISCIPLINE + **P2_EXIT**, no fill guard) | entries 2019-01-01..2024-06-30 | rows with entry_date > 2024-06-30 are dropped before anything is read |
| **S-unc:** uncapped swing, live config, re-simulated | `nq.lab.runs.engine_kwargs({})` (LIVE_DISCIPLINE + LIVE_EXIT = config P + LIVE_STALENESS + guard_v1), `uncapped=True`, Grade A, PIT membership, demerger events, `nq.lab.ensemble.prepare_context()` (prices cut at 2024-06-30, asserted), start 2017-01-01 | totals over entries 2019-01-01..2024-06-30 | cut universe |
| **S-cap:** capped ₹10L live book | same kwargs, capped, start 2019-01-01 | NAV 2019-01-01..2024-06-30 | cut universe |
| **Live record** | `results/issued_calls.json` rows (issued from 2026-07-24; the signal ledger the cards follow) and `results/paper_trades_10l.jsonl` (the ₹10L paper book's closed trades) | all rows, through the bhavcopy end 2026-12-03 | not sealed |
| **0001** | `pipelines/research/run_0001_xsec_momentum.py` (MID band, top-30, buffer 1.5, monthly ranks, every session re-trades toward the targets) on `nq/engine/rebalance_book.py` | 2017-01-01..2026-06-30 | not under the sealed rule |

**Why S-file and S-unc both appear.** The task names the committed uncapped ledger. That file uses the P2 exit, not the
live config-P exit, and it has no fill guard. S-unc is the same idea under the live config.

## 3. How the engines fill today (code facts, recorded before any count)

- **Swing exits.** A stop is decided at the weekly close: `wc <= p["stop"]` →
  `p["pending"]` (`scripts/run_bhanushali_weekly_rank.py:1131-1132` for the scaled exit, `:1184-1185` otherwise).
  - The pending sell fills at the NEXT session's open, `px = s["o"][i]` (`:874-876`), whatever that session's state.
  - There is no lock check. A full exit's R is `realized_r + frac_left × (px − en) / risk0` (`:909-911`).
  - Pattern and half tranches fill at the same place (`:877-901`).
- **Swing entries.**
  - The in-range fill is at the session open, `opn = s["o"][i]` (`:1295-1325`, `en = opn` at `:1364`).
  - The only lock check is the `pretrade_refusal` hook (`:1361`). It is the live rule from 2026-12-07
    (`models/bhanushali_weekly/config.json: live_pretrade_refusal.effective`), so it never fires in any backtest window
    here.
  - The order stays live for the rest of the entry window.
- **0001.**
  - Every trade fills at the session open, `px = float(bar["open"])` (`nq/engine/rebalance_book.py:249`). There is no
    lock check.
  - Targets persist until the next rebalance. A name with no quote is retried next session (`:245`).

## 4. Counterfactual rules (fixed now)

- **CF-exit (swing).** A queued sell (any pending kind: full, part, half) whose fill session is L-FULL is not filled.
  - It is retried at each later session's open, and fills at the open of the first later session that is not L-FULL.
  - Implementation: a patched in-memory copy of the engine module. One source insertion before `px = s["o"][i]` at
    `:876`: `if _LOCK_EXIT(t, d): continue`. It skips that position's processing for the locked day.
  - On a locked session high == low, so the only other daily logic that could run is the weekly-close block on a
    locked Friday. Skipping it is a known simplification, counted and reported.
- **CF-exit-strict** (the task's literal wording, "the first later session whose low is above the lower band").
  - Once deferred, a session also does not fill if NSE lists the stock on that day's lower band-hitter list. Such a
    session touched the band.
  - Swing only, 2019 onward, where the list exists.
- **CF-entry (swing).** A buy on a U-FULL session is refused for that session, through the existing
  `pretrade_refusal` hook (`:1361`, no patch).
  - The order stays live, as under the live per-session rule, and may fill at a later window session.
- **CF-both** = CF-exit + CF-entry: the headline arm. **CF-both-OPEN** = the same with L-OPEN / U-OPEN: the sensitivity.
- **0001.**
  - A patched in-memory copy of `rebalance_book`, one insertion before `plans.append` (`:282`): skip a sell (delta < 0)
    on an L-FULL session and a buy (delta > 0) on a U-FULL session.
  - The persistent target retries it next session (the engine's own retry, `:245`).
  - Arms: base, CF-sell, CF-buy, CF-both, CF-both-OPEN.
- **Analytic check on S-file** (no re-simulation). Each S-file exit on an L-FULL session is re-priced at the adjusted
  open (`data/ohlcv.pkl` via the corrected universe) of the first later non-L-FULL session:
  - ΔR = w × (open_new − exit_px) / (entry − stop), with w = 0.5 for a `*_half` reason (P2 half-book) and 1 otherwise.
  - S-file entries on U-FULL sessions are counted only; re-timing them needs the engine.

## 5. Metrics (with source)

- **Swing R** = the ledger R the engine books (`run_bhanushali_weekly_rank.py:909-911`). Trades open at the cut are
  marked at the last close (`:1512-1518`).
  - **Total R** = Σ R over trades with entry in 2019-01-01..2024-06-30, closed plus open-at-cut (convention:
    marked-at-cut). The open-at-cut count is reported beside it.
- **Capped book.** CAGR = (NAV_end / NAV_start)^(365.25 / days) − 1 (`:1540`); Sharpe = mean / sd × √252 of daily NAV
  returns (`:1541`); MaxDD (`:1542`). All over the run's NAV 2019-01-01..2024-06-30.
- **0001.** `nq/engine/portfolio.py:384-385` (CAGR on elapsed_years, Sharpe × √252), via `bt["metrics"]`.
- **Counts.**
  - Stop exits = exits whose reason starts with `stop`.
  - All open-filled exits on a locked session are reported beside them.
  - Entries = fills on a U-FULL session.
  - 0001 = sell rows (from `trades`) and buy fills (logged by the hook in the base run) on a locked session.
- **Overlapping samples.** None of these are statistical estimates. Each is a deterministic difference between two
  runs of one path, so there are no confidence intervals and no overlapping-window problem. Trades overlap in time;
  totals are reported, not tests.

## 6. Anchors (rule 4) — stop if any fails

- **S-file:** the loaded rows with entry in the window. The count and Σ R are printed and must equal the file.
  - A diagnostic, not a stop condition: a re-simulation under the file's config on the lab context (P2_EXIT +
    LIVE_DISCIPLINE, A-only, no guard, cut universe). Its match rate to the file is reported on (ticker, entry_date)
    and on R within 0.01, over entries in the window that exit on or before the cut.
  - The lab context adds LIVE_PREP and the demerger events, which the export did not use, so an exact match is not
    expected.
  - If the match is at least 95%, the CF arms are also run on that config ("S-file-sim").
- **S-unc:** start 2017-01-01, uncapped, live config: **655** trades (`2026-12_fill_vs_stop.md:52`).
- **S-cap:** start 2019-01-01, live config: **80 trades, pre-tax CAGR 23.02%**
  (`2026-12_card_stop_backtest/card_stop_backtest.json`, 2019_2024 engine).
- **0001:** **CAGR 21.73% / Sharpe 1.130**.
- **Patch inertness:** each patched copy with an always-False lock predicate must reproduce its baseline exactly.

## 7. Artifact checks to answer

1. **Detector false negatives/positives.** Compared with NSE's band-hitter list; tick-rounding misses for low-priced
   names.
2. **Adjusted vs raw prices.** Locks are found on raw bhavcopy; fills are priced on the engine's adjusted series. The
   ratio is preserved except at a corporate-action date.
3. **Single path.** One backtest path per arm. Path dependence through cash (capped book) can make a small trade change
   move the CAGR more than its R.
4. **Open-at-cut.** Trades open at 2024-06-30 are marked, not closed.
5. **Skipped weekly block on a locked Friday** (CF-exit patch): counted.
6. **Symbol mismatches.** Unmatched (ticker, date) pairs are counted. Unmatched means "not locked", which biases the
   count down.
7. **2017-18 for 0001** uses the PR-zip prices: a different file from the same exchange. The overlap days are
   cross-checked if the PR zips exist for 2019.

## 8. Re-derivation (rule 3)

- A fresh `blind-replica`, given this METHOD only, recomputes the lock counts for S-file (stop exits and entries in the
  window) and for the live record, and the S-file analytic ΔR.
- Counts must agree exactly; ΔR within 5% relative.
- The engine counterfactuals are re-runs of the production engine and are not re-derived independently. This is
  stated in the report.
