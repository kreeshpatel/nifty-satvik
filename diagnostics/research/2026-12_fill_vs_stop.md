# Fill versus stop — can the book buy at or below the card's stop?

**Class: MEASUREMENT.** Method: [`2026-12_fill_vs_stop_METHOD.md`](2026-12_fill_vs_stop_METHOD.md), committed 35cd32a before any
compute. No trial counter moves. No sealed read: the backtest uses the cut universe, last bar 2024-06-28. **Standing
counts: screens 25 · sealed opens 4 · n_trials 3.**

Code: `pipelines/diagnostics/diag_fill_vs_stop_2026_12.py`. Outputs: `2026-12_fill_vs_stop/` (`fill_vs_stop.json`,
`uncapped_g1_diff.json`, per-fill CSVs, `live_calls.csv`). Blind replica: `2026-12_fill_vs_stop/replica/`.

**Goal line.** This serves ROADMAP P2 "Fill-band and minimum-stop questions". It checks whether the live book can open
a position that starts already stopped out, which bears on the −25% drawdown limit and on the integrity of the
forward record.

## Anchors (rule 4)

| anchor | expected | reproduced |
|---|---|---|
| live-config capped book 2019-24, CAGR / Sharpe | 20.47% / 1.025 (lab cache `{}`) | **20.47% / 1.025** [measured] |
| RP-04 D4 after tax (base branch) | 18.28% | **18.28%** [measured] |

## 1. Live record (`results/issued_calls.json`, as of 2026-11-27, 51 rows)

| measure | value |
|---|---|
| filled calls (FILLED + EXITED) | 39 |
| **fills below card entry** | **17** |
| **fills at or below card stop** | **0** |
| **calls where stop > band_low** (a fill below the stop was possible) | **8 of 51** (4 of them filled: MCX, TECHM, ACE, BALRAMCHIN) |

[measured, `fill_vs_stop.json` `live`]

| zone | n | mean R | mean hybrid R |
|---|---|---|---|
| (a) above the card zone | 2 | −1.18 | −1.18 |
| (i) inside the card zone | 20 | −0.31 | −0.21 |
| (ii) between stop and card entry | 17 | −0.81 | −0.57 |
| (iii) at or below stop | 0 | — | — |

[measured. Open calls are marked at the record's last close.]

**No live fill has ever been at or below the card stop** [measured].

## 2. Backtest (live swing config: Grade A, PIT membership, LIVE_DISCIPLINE / EXIT / STALENESS, costs on)

### Counts

| run | fills | below card entry | **at or below card stop** | stop > band_low |
|---|---|---|---|---|
| capped ₹10L, 2019-24 | 77 | 41 | **2** | 36 |
| capped ₹10L, 2017-24 (full) | 91 | 52 | **2** | 32 |
| uncapped (every Grade-A fill), 2019-24 | 526 | 248 | **4** | 202 |
| uncapped, 2017-24 (full) | 655 | 322 | **4** | 242 |

[measured]

The 4 fills at or below the stop, all in the 2020–21 crash and its gaps:

| fill | open | card stop | band low | R |
|---|---|---|---|---|
| RATNAMANI 2020-03-19 | 682.34 | 746.27 | 614.69 | −0.97 |
| ALKYLAMINE 2020-03-23 | 430.95 | 438.19 | 400.28 | +29.72 |
| TRENT 2020-07-01 | 611.23 | 614.87 | 554.58 | +3.08 |
| RELCAPITAL 2021-03-18 | 11.60 | 12.20 | 10.50 | −1.73 |

### Mean R by fill zone

Uncapped, 2017-24 (the analogue of the call record):

| zone | n | mean R | median R | mean hybrid R |
|---|---|---|---|---|
| (a) above zone | 4 | +1.22 | −0.46 | +0.70 |
| (i) inside the card zone | 329 | **+1.28** | +0.39 | +1.16 |
| (ii) stop to card entry | 318 | **−0.59** (+0.64 without VMART) | **−0.63** | +0.60 |
| (iii) at or below stop | 4 | +7.52 | +1.05 | +3.28 |

Capped 2019-24:

| zone | n | mean R | mean hybrid R |
|---|---|---|---|
| (i) | 36 | +1.64 | +1.47 |
| (ii) | 39 | +0.31 | +0.35 |
| (iii) | 2 | +14.00 | +5.73 |

[measured. VMART 2019-05-06 is the known degenerate-stop trade (−389.75R) that the live degenerate-stop guard now
refuses. It alone turns zone (ii)'s mean negative. The medians are not affected by it.]

**Reading** [inferred]:
- Fills below the card entry (zone ii) are about half of all fills, live and backtest.
- Their median is negative (−0.63R), against +0.39R inside the zone.
- Live shows the same order, −0.81 vs −0.31, on n = 17 and 20.
- Zone (iii) has 4 trades, which is too few to say anything. They were mostly crash-gap rebounds.

### The book with and without the guard

| run | guard | CAGR | Sharpe | maxDD | **after-tax CAGR** | trades | refused windows |
|---|---|---|---|---|---|---|---|
| 2019-24 | G0 none | 20.47% | 1.025 | −40.1% | **18.28%** | 77 | — |
| 2019-24 | **G1 no fill ≤ stop** | 23.02% | 1.166 | −40.5% | **20.09%** | 80 | 11 |
| 2019-24 | G2 ≤ stop + 0.5×ATR13 (sensitivity only) | 26.92% | 1.194 | −38.7% | 23.88% | 77 | 210 |
| 2017-24 | G0 none | 33.25% | 1.495 | −39.5% | **29.59%** | 91 | — |
| 2017-24 | **G1** | 21.87% | 1.078 | −38.8% | **19.60%** | 98 | 16 |
| 2017-24 | G2 (sensitivity only) | 24.57% | 1.328 | −29.6% | 21.81% | 110 | 280 |

[measured. After tax uses RP-04's `trade_after_tax`, base branch, ₹20L scale.]

**The capped-book differences are path noise, not an effect of the guard** [inferred]:
- G1 refuses only 2 fills the unguarded book actually took.
- Yet the trade set changes by about 30 trades each way, because one refusal reshuffles which names get the cash.
- The sign of the CAGR change flips between the two windows: +2.6pp on 2019-24, −11.4pp on 2017-24.

**The uncapped ledger isolates the trades themselves** (added after first look, §4):
- G1 removes exactly the 4 fills above, with a summed R of +30.1.
- It adds one later fill in the same window: ALKYLAMINE 2020-03-24, +22.2R.
- Nothing else changes.
- Net effect: −7.9R over 655 fills [measured, `uncapped_g1_diff.json`].

### How the engine treats a fill at or below the stop today [measured, code + RELCAPITAL example]

**It neither stops it out at once nor excludes it.** The engine re-derives the stop from the fill as
`max(band low, fill × 0.90)`. RELCAPITAL: fill 11.60, card stop 12.20, engine stop 10.50. The position is held
against a stop the card never printed.

The record's ledger-basis R (`call_metrics.stop0 = max(card stop, fill × 0.90)`) would get a zero or negative risk
basis for such a fill. That has never happened live.

## 3. Artifact checks (rule 2)

1. **The card stop is reconstructed in backtest**, from the signal-week close. The live card uses the scan's last close,
   which is the same on a normal Friday. The replica checked rounding: with 2 dp prices the capped counts are
   unchanged. The uncapped zone (i)/(ii) split moves by 11 of 526 fills, and the zone (iii) count does not change.
   *Partly ruled out.*
2. **Path dependence in the capped book.** Not ruled out. It is the reason the capped CAGR rows are labelled noise
   and the uncapped diff is reported.
3. **Small n.** Zone (iii) is 4 backtest trades and 0 live. Its mean R is descriptive only. *Not ruled out; stated.*
4. **One outlier drives a mean.** VMART −389.75R is a known data defect. Medians and the ex-VMART mean are reported.
   *Ruled out as a driver of the reading.*
5. **Open live calls are marked at the last close.** 17 of the 39 live fills are still open. *Stated.*
6. **Cards printed before D5 used the raw low as the stop**, so a fill below their stop was impossible by construction.
   1 such filled card (M&MFIN). *Immaterial to the counts.*

## 4. Scope changes (rule 5)

- **Added after first look:** the uncapped G0-vs-G1 ledger diff. Reason: the capped-book CAGR change flipped sign
  between windows, so the capped result cannot attribute an effect to the guard. Measurement only; no trial.

## 5. Replica (rule 3)

A fresh `blind-replica` worked from the method alone (`replica/RESULT.md`).

| item | original | replica | Δ |
|---|---|---|---|
| live filled / below entry / ≤ stop / stop > low | 39 / 17 / 0 / 8 (4 filled) | 39 / 17 / 0 / 8 (4 filled) | 0 |
| live mean R a / i / ii | −1.180 / −0.312 / −0.813 | −1.180 / −0.312 / −0.813 | 0 |
| capped 2019-24 zones a/i/ii/iii | 0 / 36 / 39 / 2 | 0 / 36 / 39 / 2 | 0 |
| capped mean R i / ii / iii | 1.641 / 0.313 / 13.996 | 1.641 / 0.313 / 13.996 | 0 |
| uncapped 2019-24 zones | 3 / 275 / 244 / 4 | 3 / 275 / 244 / 4 | 0 |
| uncapped mean R a / i / ii / iii | 1.941 / 1.519 / −0.792 / 7.524 | 1.941 / 1.519 / −0.792 / 7.524 | 0 |
| G1 capped 2019-24 refused windows / CAGR | 11 / 23.02% | 11 / 23.02% | 0 |

Every number agrees exactly [measured]. The replica did not compute live hybrid R, because it would not read
post-2024 bars, and did not recompute the after-tax figures.

## 6. Plain statements

- **A fill at or below the stop has never happened live (0 of 39).** In backtest it happened 4 times in 655 Grade-A
  fills (2017-24), all in the 2020–21 crash and its gaps.
- **The engine today holds such a fill against a lower, re-derived stop.** It is not stopped out and not excluded.
- **The guard is an integrity rule, not a return rule.** Its backtest effect cannot be told from path noise. The few
  refused fills were mostly winners.
