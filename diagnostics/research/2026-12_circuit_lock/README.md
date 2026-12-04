# Circuit-lock realism (IDEA-33) — results

**Class: MEASUREMENT.** No trial counter moves, there is no screen row, and no engine or live code changed.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** This serves ROADMAP System 7 (Execution: price-limit checks) and the mission's "proven by a forward
record". It asks whether the swing book's R or CAGR, or 0001's CAGR, rest on fills that a price-band lock made
impossible.

**Method.** [`METHOD.md`](METHOD.md), committed before any outcome (commit 9026b10).

**Scripts.**
- `pipelines/diagnostics/circuit_lock_2026_12.py`: the lock flags.
- `pipelines/diagnostics/diag_circuit_lock_2026_12.py`: the study.
- Run with `NQ_PR_DIR=<checkout>/.cache/bhavcopy/raw` for the 2017–18 PR-zip prices.

## Answer in four lines

- **Swing, uncapped live config, entries 2019-01..2024-06:**
  - 1 of 218 stop exits and 0 of 508 entries fell on a fully locked session.
  - Deferring that exit costs **−1.48R** of +249.61R total.
- **Swing, capped ₹10L live book, 2019-01..2024-06:**
  - **0 locked exits, 0 locked entries**.
  - CAGR is unchanged at 23.02%.
- **Live/paper record since 2026-07-24:**
  - **0** of 39 issued-call fills, 22 exits, 11 paper fills and 6 paper exits were on a locked session, under either
    definition.
- **0001, 2017-01..2026-06:**
  - 2 sells and 2 buys hit a fully locked session.
  - Deferring them moves CAGR **21.73% → 21.49% (−0.24pp)** and Sharpe **1.130 → 1.119**.

## 1. Lock definition and its check against NSE's own list

The definitions are in METHOD §1:
- **FULL:** high == low == close, with close/prev_close − 1 within 0.1pp of ±2/5/10/20%.
- **OPEN:** open == low or open == high, at a band.

Raw prices come from the exchange bhavcopy, 2019 onward, and the NSE PR zips (Pd files) for 2017–18.

| flags 2019-01..2026-12 (EQ/BE/BZ, one row per symbol-day) | L-FULL | U-FULL | L-OPEN | U-OPEN |
|---|---|---|---|---|
| count [measured, `locks.json`] | 18,331 | 20,676 | 40,782 | 72,448 |
| EQ-series flags on NSE's band-hitter list, same side [measured] | **96.7%** (n 3,295) | **98.5%** (n 6,664) | 46.5% | 37.3% |
| inferred band = NSE band_pct, where NSE lists one [measured] | 97.7% | 95.6% | 76.3% | 56.7% |

- **FULL is a good detector on EQ names** [measured]. About 97–99% of its flags appear on NSE's own list.
  - Its misses against the list are mainly 2%-band BE names after 2023. NSE's band-hitter file appears to leave those
    out [inferred].
- **OPEN is noisy.** Only about 40% of its EQ flags are confirmed by NSE. An F&O name has no band, so an open that
  lands exactly −2% or −5% and holds as the day's low looks like a "lock" [inferred].
  - As declared in the METHOD, OPEN is an upper-bound sensitivity, never the headline.
- **PR zip vs bhavcopy, 2019-H1 overlap:** identical flag counts on 202,149 matched rows, on all four flags
  [measured, `locks.json: pr_vs_bhavcopy_2019H1`].

## 2. How the engines treat a locked session today (code facts)

- **Swing exit.**
  - A stop is decided at the weekly close (`scripts/run_bhanushali_weekly_rank.py:1131-1132` scaled exit,
    `:1184-1185` otherwise). It fills at the next session's open, `px = s["o"][i]` (`:874-876`).
  - There is no lock check. A locked open is filled at the locked price.
- **Swing entry.**
  - Fills at the session open (`:1297-1325`, `en = opn` at `:1364`).
  - The only lock check is the live `pretrade_refusal` upper-lock rule (`:1361`, `nq/data/surveillance.py:207-211`).
    It is effective from **2026-12-07**, so no backtest here and no live fill so far was subject to it.
- **0001.** Every trade fills at the session open (`nq/engine/rebalance_book.py:249`), with no lock check.
  - The persistent targets (`:245`) would retry a trade that did not fill.

All [measured] by reading the code at this branch's base, 7ac6e35.

## 3. Counts on locked sessions

| book | stop exits on L-FULL | all exits on L-FULL | entries on U-FULL | OPEN sensitivity (exits / entries) |
|---|---|---|---|---|
| **S-file**: committed `all_trades_uncapped.csv`, entries 2019-01..2024-06, 558 rows | **0 / 249** | 0 | **0 / 558** | 1 / 1 |
| **S-unc**: live config, uncapped, 508 trades | **1 / 218** (AUBANK, stop_part, 2020-03-23) | 1 | **0 / 508** | 3 / 1 |
| **S-cap**: live ₹10L book, 80 trades | **0 / 32** | 0 | **0 / 80** | 1 / 0 |
| **Live**: issued calls (39 fills, 22 exits, 20 stops) | **0** | 0 | **0** | 0 / 0 |
| **Live**: ₹10L paper book (11 fills, 6 exits) | **0** | 0 | **0** | 0 / 0 |
| **0001**: 2,951 sell rows, 2017–26 | **2** (BOMDYEING 2018-10-01, AUBANK 2020-05-04; rebalance exits, it has no stops) | 2 | **2** buys (TTML 2022-01-03, BCG 2022-07-01) | 4 / 5 |

Sources (all [measured]):
- Swing: `swing_file.json`, `swing_engine.json → counts_window`, `locked_trades_*_base.csv`.
- Live: `live_record.json`.
- 0001: `o0001.json`, `o0001_locked_*.csv`.

Notes on the table:
- The 12 unfilled issued calls had 0 upper-locked sessions in their buy windows.
- The one S-file OPEN exit is VBL on 2020-03-23, a market-wide-halt day: it opened −20.0% and traded up to 609.
  So the only non-zero OPEN case in the file is a halt, not a stock lock (METHOD §1 limit) [measured, replica].
- Outside the swing window: BOMDYEING (entered 2018-08-07) was locked at its lower band on 13 sessions from
  2018-09-24. It is in the 2017-start uncapped run, but its entry predates the window.

## 4. Counterfactual effect

The rules are in METHOD §4:
- A lower-locked queued sell fills at the open of the first later session that is not locked.
- A buy on an upper-locked session is refused for that session, and the order stays live.

**Anchors, all reproduced first** [measured, `swing_engine.json: anchors`, `o0001.json: anchor`]:
- S-unc pre-guard: 655 trades (expected 655).
- S-cap: 80 trades and a pre-tax CAGR of 23.02% (expected 80 / 23.02).
- 0001: 21.73% / 1.130 (expected 21.73 / 1.130).
- S-file: 558 rows, ΣR −266.57.
- An S-file re-simulation under the file's config matches **523/523** closed-by-cut trades on R within 0.01.
- Every patched engine copy with an always-false predicate reproduced its base exactly (`inert_ok` true for all four
  books).

| book | metric | base | CF-both (headline) | Δ | CF-both-strict | CF-both-OPEN (upper bound) |
|---|---|---|---|---|---|---|
| S-unc, entries 2019-01..2024-06 | total R (closed + 84 open at cut, marked) | 249.61 | 248.13 | **−1.48R** (AUBANK −1.75 → −3.23R) | −2.73R | −2.12R |
| S-file (analytic re-price) | total R | −266.57 | −266.57 | **0** (no locked exit) | 0 | +1.31R (VBL, halt day) |
| S-file-sim (file config, re-simulated) | total R, window | −279.48 | −279.48 | **0** | 0 | +3.24R |
| S-cap, NAV 2019-01-01..2024-06-28 | CAGR / Sharpe / MaxDD | 23.02% / 1.166 / −40.5% | identical | **0** | 0 | +4.16pp / +0.158 / +1.3pp |
| 0001, 2017-01..2026-06 | CAGR / Sharpe / MaxDD | 21.73% / 1.130 / −37.17% | 21.49% / 1.119 / −37.16% | **−0.24pp / −0.011** | n/a | −0.17pp / −0.008 |

All [measured]: `swing_engine.json`, `swing_file.json`, `o0001.json`.

Reading the table:
- **0001 split.** Sells only: −0.24pp. Buys only: −0.12pp. Both together: −0.24pp. Path effects make the parts
  non-additive.
- **Why the S-file ΣR is negative.** It is dominated by one degenerate-stop trade, VBL 2019-05-06 at −650.92R, which is
  the ₹0.05-risk class the live `MIN_STOP_DISTANCE` guard now refuses. It does not touch a lock.
- **The S-cap OPEN gain** comes from two events:
  - deferring VBL's sma_break exit off the 2020-03-23 halt-day open, into the next day's rebound;
  - refusing UJJIVAN on 2019-12-02, an OPEN-only flag.
  - It shows that the OPEN definition is noise for this book, not a realism cost [inferred].
- **The uncapped books' NAV/CAGR are not reported.** The uncapped book has no capital limit, so its NAV is meaningless
  (`export_all_trades.py` docstring). Only R is used.

## 5. Artifact check (rule 2)

1. **Detector false negatives.** FULL agrees with NSE's own list on 96.7% / 98.5% of EQ flags. Tick rounding can miss
   a lock on a name under about ₹50. Our books trade index members, mostly far above that. *Mostly ruled out*
   [measured / inferred].
2. **Renamed tickers.** The alias map covers old → new for delisted names only. The replica found 17 S-file pairs
   whose bhavcopy symbol was the pre-rename one, such as COFORGE/NIITTECH and ZYDUSLIFE/CADILAHC. It tested all 17 on
   the old symbols: none is locked under either definition. That check was added after first look, by the replica.
   *Ruled out for S-file* [measured, replica]; *not checked for S-unc, S-cap or 0001* [assumed small].
3. **Missing bhavcopy sessions.** 2019-09-30 is absent from `data/bhavcopy.parquet`. Four S-file pairs fall on it
   and are counted as "not locked". *Not ruled out*; it can only move counts up, by at most 4 [measured, replica].
4. **Adjusted vs raw prices.** Locks are found on raw prices and fills priced on adjusted ones. The ratio holds except
   on a CA date; the VBL check shows the same factor (0.0873) on both days [measured, replica]. *Ruled out for the
   cases found.*
5. **Single path / cash feedback.** One path per arm. The capped book had no locked event under FULL, so path feedback
   cannot enter the headline. 0001's −0.24pp includes path effects from 4 trades. *Not a defect; disclosed.*
6. **Open at the cut.** 84 S-unc and 11 S-cap trades are marked at 2024-06-28, not closed. A lock after the cut is not
   seen. *Disclosed; the sealed rule forbids reading past the cut.*
7. **Skipped weekly block on a locked Friday.** The CF-exit patch skips the day for the deferred position. There were
   2 Friday skips in S-unc, both BOMDYEING 2018, before the window. *Ruled out for the window* [measured, hook logs].
8. **Market-wide halt days.** AUBANK 2020-03-23 is L-FULL on a halt day: a full −10% lock at H=L=C, which is a genuine
   stock-level lock that day. VBL on the same day is OPEN only. *Disclosed; neither changes the headline sign.*

## 6. Re-derivation (rule 3)

A fresh `blind-replica` was given METHOD.md only (`replica/replica_circuit_lock.py`, `replica/replica_results.json`).

**Exact matches:**
- The flag counts L-FULL 18,331, U-FULL 20,676 and L-OPEN 40,782.
- U-OPEN: 72,452 vs 72,448 here, which is 0.006%. These are float boundary cases; the OPEN sensitivity only.
- EQ NSE agreement 96.66% / 98.54%.
- S-file: 558 rows, ΣR −266.57, 249 stop exits, 0 L-FULL exits, 0 U-FULL entries, 1 / 1 OPEN.
- Analytic ΔR: 0 (FULL) and +1.3135 (OPEN) vs +1.313 here.
- Live: all zeros.

**Not re-derived independently:**
- The engine counterfactuals (S-unc −1.48R, 0001 −0.24pp). Both are re-runs of the production engines through a
  hook or an in-memory one-line patch, and each patch was proven inert.
- The replica notes that the headline agreement on S-file is agreement on zeros, which does not exercise the re-pricing
  path except for the one VBL case.

## 7. Prior work

`2026-11-18_robust_sizing.md` §F5 (NSE lower-band list, close within 0.1% of the low) moved 0001's exits:
13 of 2,951, 21.73 → 21.67%.

This study's FULL definition is stricter: high == low == close. It found 2 such sells, but adds buys and a persistent
retry, and gets −0.24pp. That is the same order of magnitude and the same sign. Both say the effect is a few tenths of
a point at most [measured / inferred].

## Owner decisions

None required. This is a record. One option for the January review, with its evidence:

**Lower-lock exit handling in the live card or the engine.**
- (a) Leave as is. Evidence: 0 locked exits in the live record, 0 in the capped backtest, and −1.48R of 249.61R in the
  uncapped book.
- (b) Add an engine flag that defers a lower-locked exit, for realism in research only, cfg-gated. Evidence: 0001's
  −0.24pp CAGR.

A live change would need the owner's named go-ahead. The entry side is already covered by the live upper-lock refusal
from 2026-12-07.
