# Formula library stage 1: parity with every existing implementation (Build track item 4, IDEA-20)

**Goal line.** Several scripts each re-derive the same quantities (weekly bars, ATR, beta, hybrid R, excess
return), with their own windows and conventions. One tested definition per quantity removes a whole class of
silent disagreement between the live book, the risk scan and research. This PR is the library and its parity
evidence only: **no existing implementation is changed, and no live code switches.**

## Method (before results)

- **Library:** `nq/formulas/library.py`.
  - Pure, and vectorised over dates × stocks (wide DataFrames).
  - Every window and parameter is a required keyword; `test_every_parameter_is_required` enforces it.
- **Data:** the vendor OHLCV cache `data/ohlcv.pkl` (adjusted). The universe is the 710 names in the point-in-time
  Nifty 500 membership at any time from 2019 that the cache holds. The window is 2019-01-01..2026-06-29, the cache's
  end.
- **Script:** `pipelines/diagnostics/parity_formula_library_2026_12.py`; results in
  `diagnostics/research/2026-12_formula_parity.json`.
- **Comparison:** each existing implementation is called at **its own parameters**, on its own inputs. A row
  mismatches if the relative or absolute difference exceeds 1e-9, or if exactly one side is NaN.
- **Samples:** per (stock, date) or per trade. They overlap: rolling windows share rows. No inference is drawn,
  only exact-match counts.

## Results [measured, `diagnostics/research/2026-12_formula_parity.json`]

| library function | existing implementation (its parameters) | rows compared | max diff | mismatching rows | cause |
|---|---|---|---|---|---|
| `weekly_candles` O/H/L/C/V | `nq/data/weekly.build_weekly_panel` (ISO week; = `prep_weekly_rank`) | 243,222 | 0 | 0 | — |
| `sma(n=44)` on weekly close | weekly.py `sma44` | 213,767 | 0 | 43 (NaN on one side) | **definition**: the library keeps a week the stock did not trade as NaN, so the 44-week window breaks; weekly.py compresses missing weeks out |
| week label | weekly.py `week_end` | 243,222 | — | 439 | **definition**: the library labels a week by the panel's last trading date, weekly.py by the stock's own last date in that week (values compared on the calendar-week key) |
| `atr(n=14, wilder, first="hl")` daily | `nq/data/indicators.atr` (Pine ta.atr) | 1,127,339 | 3.3e-15 rel | 16,972 (NaN on one side) | **definition**: the repo runs each stock on its own dates (a missing day is skipped); the library runs on the panel's dates and stops the Wilder recursion at a gap (407 names have a gap) |
| `atr(n=13, sma, first="nan")` weekly, last completed week before entry | `scripts/call_metrics.weekly_atr13_at` (#244; the EOD scan calls it) | 749 substrate entries (26 both NaN) | 0 | 0 | — |
| `hybrid_r_unit(atr_mult=1)` | `nq/risk/sizing.r_unit` | 775 | 0 | 0 | — |
| `beta(D, window=126, dimson_lags=0, min_periods=100)` vs EW member return | `nq/data/risk_features.price_features` `beta126` | 805,220 | 0.82 rel | 20,452 | **definition**: 20,451 of the rows are windows where the stock has missing days. The repo divides a pairwise covariance (rows where both exist) by the index variance over **all** rows of the window; rebuilding that definition reproduces the repo exactly (max diff 0.0). The library uses the same rows for both. 1 row is not explained [not investigated] |
| `circuit_lock_loss` | `nq/risk/sizing.gap_stress` circuit leg | 48-point grid | 9e-13 | 0 | — |
| `excess_return` | `scripts/eod_risk_scan` `excess_pct` (scan 2026-12-03) | 23 | 0 | 0 | — |

**No mismatch is a bug in the library.** One existing definition deserves the owner's attention:
`risk_features.beta126` mixes two samples. That biases beta toward zero for a stock with suspended or pre-listing days
inside the window [inferred from the definition]. It is a definition difference, not a crash. Its consumers would
need checking before any switch.

## Artifact check

1. **Same data on both sides.** Both use the same vendor cache, so a data error common to both would not show.
   This is not ruled out; the bhavcopy-vs-vendor audit (E2) covers it separately.
2. **Wide-frame NaNs created by the union index.** Every NaN-only mismatch traces to this: a stock absent on a
   panel date. Ruled in as the stated definition difference, and counted separately from value differences.
3. **The cache ends 2026-06-29.** The last five months are not compared. This does not change a definition check.
4. **The trade sample is the uncapped substrate.** ATR13 and r_unit are compared at substrate entries 2019+ (775),
   not at every week. They match exactly wherever both are defined.

## Proposed switch-overs (later, owner-approved PR; nothing switched here)

| current | proposal | risk |
|---|---|---|
| `call_metrics.weekly_atr13_at` | `atr(weekly_candles(...), n=13, method="sma", first="nan")` | none: exact match |
| `sizing.r_unit` | `hybrid_r_unit` | none: exact match |
| `sizing.gap_stress` circuit leg | `circuit_lock_loss` | none |
| `eod_risk_scan` excess | `excess_return` | none |
| `risk_features.beta126` | `beta(..., dimson_lags=0)` | changes beta where windows have gaps; it feeds research features, so re-run any study that used it |
| `indicators.atr` (daily) | `atr(..., method="wilder")` per stock on its own dates | the library's gap rule differs; decide which is wanted first |
| `weekly.py` sma44 | `sma(weekly close, 44)` | 43 rows differ around non-trading weeks; the live line's convention should be decided first, since the live book uses weekly.py's |

## Week definition

The owner's rule is that a week ends on the last trading day of its calendar week, Monday to Sunday. It **equals**
the repo's ISO-week grouping (`weekly.py`, `prep_weekly_rank`). It **differs** from the `W-FRI` groupings in
`risk_features.fridays`, `research/breadth50` and `research/layer_gate` on a weekend special session: a Saturday
budget day or a Sunday Muhurat session. `test_weekly_candles_keep_a_saturday_session_in_its_own_week_unlike_w_fri`
shows the case.
