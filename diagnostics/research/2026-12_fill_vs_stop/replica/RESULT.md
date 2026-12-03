# Fill versus stop — BLIND REPLICA result

Spec: `diagnostics/research/2026-12_fill_vs_stop_METHOD.md` (35cd32a). I did not read the original implementation
(`pipelines/diagnostics/diag_fill_vs_stop_2026_12.py`) or its outputs. Code: `replica.py`. Numbers: `replica_results.json`.
`R94.backtest` is called directly, with no `replay()` call, so `lab_runs.jsonl` and `lab_cache` were not written.
The data is cut at 2024-06-30 with `nq.lab.runs.cut_universe`, and the last bar seen was 2024-06-28.
**Class: MEASUREMENT. No trial counter moved. Standing counts are quoted from the METHOD header, not re-read:
screens 25 · sealed opens 4 · n_trials 3.**

## Anchor
Capped live config, start 2019-01-01:
- CAGR **20.467%**
- Sharpe **1.0248**
- MaxDD −40.11%
- 77 trades

This matches 20.47% / 1.025. The RP-04 after-tax anchor (18.28%) was **not** recomputed, because it was not in the replica brief.

## 1. Live record (`results/issued_calls.json`, as_of 2026-11-27, 51 rows)

| quantity | value |
|---|---|
| filled (FILLED + EXITED) | 39 (17 + 22) |
| zones a / i / ii / iii | 2 / 20 / 17 / **0** |
| fills below card entry (ii + iii) | **17** |
| fills at or below card stop (iii) | **0** |
| calls with stop > band_low, all 51 | **8** (MCX, TECHM, ACE, BALRAMCHIN filled; FINCABLES, IIFL, KALYANKJIL not filled; J&KBANK window open) |
| … among filled | **4** |
| pre-D5 raw-low cards (stop == band_low although 0.9 × entry > band_low) | 1, M&MFIN 2026-07-24, filled |

Mean R by zone (closed rows use r_multiple, open rows use r_now):

| zone | mean R | n |
|---|---|---|
| a | −1.180 | 2 |
| i | −0.312 | 20 |
| ii | −0.813 | 17 |
| iii | n/a | 0 |

Hybrid R for the live rows was **skipped**. ATR13 for 2026 fills needs 2026 price bars, and I did not read any data past 2024-06-30.

## 2. Capped 2019-24 (G0), 77 ledger fills

The primary rule compares exact floats: the card is rebuilt from unrounded adjusted prices and the fill is the exact open.

| quantity | value |
|---|---|
| zones a / i / ii / iii | 0 / 36 / 39 / **2** |
| below card entry | **41** |
| at or below card stop | **2**: RELCAPITAL 2021-03-18 (R −1.727, stop exit), ALKYLAMINE 2020-03-23 (R +29.719) |
| card stop > band_low | **36** |

Mean ledger R by zone:

| zone | mean R | n | mean hybrid R (own ATR13) |
|---|---|---|---|
| i | 1.641 | 36 | 1.469 |
| ii | 0.313 | 39 | 0.351 |
| iii | 13.996 | 2 | 5.730 |

Rounding both the card and the fill to 2 dp gives identical zone and stop counts on this run.

## 3. Uncapped 2019-24, 526 Grade-A fills

| quantity | exact (primary) | both 2 dp |
|---|---|---|
| zones a / i / ii / iii | 3 / 275 / 244 / 4 | 3 / 286 / 233 / 4 |
| below card entry | **248** | 237 |
| at or below card stop | **4** | 4 |
| card stop > band_low | **202** | 202 |

The 4 zone-(iii) fills are RATNAMANI 2020-03-19 (−0.971), RELCAPITAL 2021-03-18 (−1.727), ALKYLAMINE 2020-03-23
(+29.719) and TRENT 2020-07-01 (+3.075).

Mean R by zone (exact rule):

| zone | mean R | n | mean hybrid R |
|---|---|---|---|
| a | 1.941 | 3 | 1.249 |
| i | 1.519 | 275 | 1.368 |
| ii | **−0.792** | 244 | 0.776 |
| iii | 7.524 | 4 | 3.282 |

The zone (ii) mean is driven by VMART 2019-05-06 at R −389.751, which has a ₹0.05 risk basis. Without VMART, the zone (ii) mean is
+0.808 (n 243).

## 4. G1 guard on the capped 2019 run (refuse when open ≤ card stop)

| quantity | value |
|---|---|
| distinct (ticker, window) refused at least once | **11** |
| refused sessions | 21 |
| CAGR | **23.02%** (G0 20.47%) |
| Sharpe | 1.166 |
| MaxDD | −40.51% |
| trades | 80 |

Only 2 of the 11 refused windows were G0 fills: ALKYLAMINE and RELCAPITAL, the same two as zone (iii). The hook runs
before the cash check, so the other 9 are candidates the capped book would not have funded anyway. Those 9 are ATGL
2020-02, FINEORG, INDOSTAR ×2, MAPMYINDIA, RATNAMANI, RTNINDIA, SUDARSCHEM and TRENT.

Removing the +29.7R ALKYLAMINE trade still *raises* CAGR. That is path dependence, not an edge: 28 G0 trades vanish and
31 new trades appear. Rounding the card to 2 dp gives the same result (11 windows, 23.02%).

## Ambiguities and how I resolved them

1. **Rounding and precision.** The cron prints the card entry and stop at 2 dp. Backtest prices are unrounded adjusted
   floats. I used exact floats as the primary rule and 2 dp throughout as a sensitivity. This is **load-bearing for
   count 3**:
   - comparing a 2 dp-rounded stop with the raw band_low gives **55** capped / **362** uncapped;
   - comparing consistently, either both exact or both rounded, gives **36** / **202**.

   VMART is an example: the rounded stop 676.69 is above the raw low 676.6887 only because of rounding.
   The rounding choice also moves uncapped zones i/ii, by 11 fills. **27 uncapped fills open within ½ paisa of the
   prior close**, which is exactly the card entry, so the i/ii boundary there is decided by float noise. A third mix,
   exact open against the rounded entry, gives 267/252.
2. **Count 3 in the backtest covers ledger fills only**, not every signal. The spec says "calls" for the live record,
   and the backtest analogue I chose is fills.
3. **The "refused fills" count for G1.** I counted distinct (ticker, window) pairs refused at least once (11). Refused
   G0 fills number 2, and refused sessions number 21. The METHOD does not say which of these it means.
4. **band_low in the backtest** is the `entry_win` lo (`_stop_arr`). That equals the week low for touch-origin signals, but the
   card uses `wlow`. I did not check origin by origin whether they differ.
5. **The live zone uses the printed `stop`**, as the spec says, and not `stop0`. The two differ only for the pre-D5 M&MFIN row
   (324.9 against 317.6), and that row is in zone i either way.
6. **Hybrid R.** I used my own implementation of the cited ATR13 definition, with NaN in the first week, and the ledger `stop0` and
   2 dp fill. This is reported for the backtest only.
7. **Card entry in the backtest** is the close at `entry_win key − 1`. That is the last session of the signal week; any
   holiday or Saturday session is used as-is.

## Required statements
- **Live:** no fill at or below the card stop has happened, 0 of 39.
- **Backtest:** 2 capped and 4 uncapped fills were at or below the stop.
- **Engine treatment, measured:** in every zone (iii) ledger row, `stop0` is the band low (for example RELCAPITAL: fill 11.60,
  card stop 12.20, stop0 10.50). The engine re-derives the stop as max(lo, 0.9 × fill). It neither stops out
  instantly nor excludes the fill.
