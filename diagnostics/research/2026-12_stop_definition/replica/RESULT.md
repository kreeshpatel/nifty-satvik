# Stop-definition — blind replica

The replica was written from `diagnostics/research/2026-12_stop_definition_METHOD.md` (0eb0858) and from the code that method cites. It did not read the original diagnostic or its outputs. Script: `replica.py`. Numbers: `replica_results.json`, which includes per-call and per-fill rows.

## Inputs
- **Live:** `results/issued_calls.json`, as_of 2026-11-27, 39 FILLED+EXITED rows. Prices come from `C:/ns-techm/data/ohlcv.pkl`, sha256 `523aca00cea6a2b14caa59f09f5f6b386607f79b94ffc05005c64b97ddb59152`, truncated at as_of.
- **Backtest:** `R94.backtest` was called directly, mirroring `nq.lab.runs.replay`:
  - cut universe, last bar 2024-06-28;
  - `engine_kwargs({})`, because the lab config has no `fill_guard` key;
  - start 2017-01-01, uncapped=True;
  - Grade-A, `load_membership()`, demerger events;
  - `no_fill_at_or_below_stop` absent, which defaults to False.
  - Result: 655 ledger fills, entries 2017-01-30..2024-06-27.
  - Self-check: max(lo, open×0.9) reproduces the ledger `stop0` on all 655 fills.
  - Self-check: live S_r reproduces the record's `stop0` on all 39 calls.

## Results (primary convention: the exit week counted as its full ISO-week last close)

| | live S_c | live S_r | bt S_c (655) | bt S_r (655) | bt S_c excl. 4 | bt S_r excl. 4 |
|---|---|---|---|---|---|---|
| S_x > S_e | 3 | 3 | 150 | 150 | 146 | 146 |
| S_x < S_e | 1 | 0 | 97 | 0 | 97 | 0 |
| equal (±0.01) | 35 | 36 | 408 | 505 | 408 | 505 |
| median \|Δ\| % fill (all) | 0 | 0 | 0 | 0 | 0 | 0 |
| p90 \|Δ\| % fill (all) | 0.034 | 0 | 1.931 | 1.663 | 1.892 | 1.550 |
| median \|Δ\| R (all) | 0 | 0 | 0 | 0 | 0 | 0 |
| p90 \|Δ\| R (all) | 0.0034 | 0 | 0.193 | 0.167 | 0.189 | 0.155 |
| median / p90 \|Δ\| %, non-equal only | 1.711 / 2.210 | 1.401 / 2.113 | 0.773 / 4.753 | 1.400 / 5.906 | 0.740 / 4.462 | 1.229 / 5.555 |
| median / p90 \|Δ\| R, non-equal only | 0.171 / 0.221 | 0.140 / 0.211 | 0.078 / 0.475 | 0.140 / 0.600 | 0.077 / 0.455 | 0.123 / 0.556 |
| exits differ (h_e ≠ h_c) | 1 | 0 | 43 | 35 | 40 | 32 |
| — S_x hit first or only | 0 | 0 | 35 | 35 | 32 | 32 |
| — S_e hit first or only | 1 | 0 | 8 | 0 | 8 | 0 |
| — S_x hit only, in the window | 0 | 0 | 12 | 12 | 11 | 11 |
| — S_e hit only, in the window | 1 | 0 | 4 | 0 | 4 | 0 |

**Live.** 35 of the 39 calls have card stop = band_low (pre-D5 cards). There are 0 fills at or below the card stop. The single live exit difference is M&MFIN (fill 361.00, S_c 317.60, S_e 324.90). Its only engine-stop close is the Friday of the exit week, which falls *after* the 2026-09-28 exit.

**Backtest fills at or below the card stop (4):**

| fill | S_c | S_e | h_e | h_c |
|---|---|---|---|---|
| RATNAMANI 2020-03-19 | 746.27 vs fill 682.34 | 614.69 | 1 | 0 |
| RELCAPITAL 2021-03-18 | 12.195 vs fill 11.60 | 10.50 | 4 | 0 |
| ALKYLAMINE 2020-03-23 | 438.19 vs fill 430.95 | 400.28 | none | none |
| TRENT 2020-07-01 | 614.87 vs fill 611.23 | 554.58 | none | 3 |

## Sensitivity (ambiguity A3): the exit week truncated at the exit date
Exits that differ change as follows:
- live S_c: 1 → **0**;
- backtest S_c: 43 → **39** (31 card-first, 8 engine-first; only-hit 8 / 4);
- backtest S_r: 35 → **31**.

The other counts are unchanged.

## Ambiguities resolved
- **A1.** Live S_e = max(`band_low`, fill×0.9), with `band_low` taken from issued_calls as the engine's lo. *Assumed.*
- **A2.** Backtest fill = the exact daily open on the entry date. It is not the 2-dp ledger `entry`; the two agree within 0.006.
- **A3.** Exit-week close = the full ISO week's last close, as the spec words it. That close can come after the actual exit date, because the engine exits at the next open. **Load-bearing:** it changes the exit-differ counts (see the sensitivity above).
- **A4.** Weekly closes are computed from daily `Close`:
  - backtest: the cut universe;
  - live: the cache, truncated at as_of.
  - The entry week is included. Open live calls run through as_of's ISO week.
- **A5.** "Exit differs":
  - h_e ≠ h_c, with None ≠ an integer.
  - Direction = which stop's first hit is earlier, or which is the only one hit.
  - "Hit only in window" = one is hit and the other is not.
- **A6.** Medians are taken over all n, equal pairs included. They are therefore 0 everywhere, because more than half the pairs are equal. Non-equal-only medians are given beside them. *The spec does not say which; this is a coin-flip.*
- **A7.** The 4 fills with fill ≤ S_c are included in the 655 and also reported excluded. R stays defined for them, since the denominator is fill − S_e > 0.
- **A8.** Equality uses |Δ| ≤ ₹0.01. The hit test uses exact `<=`.
