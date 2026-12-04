# Clean-room rebuild of study 0001 (cross-sectional midcap momentum)

Built only from `C:/ns-s1/forward/specs/0001.md`. I did not read or import anything under `nq/`, `pipelines/`,
`scripts/`, `config.py`, `tests/` or `research/0001-xsec-momentum/`, and I did not open the spec's `file:line`
references. Data was read with pandas, pickle and json only. Unpickling needed no repo class.
This is a measurement. Nothing is committed.

## Inputs
- Prices: `C:/nifty-satvik/data/ohlcv.pkl` (710 tickers), then `ohlcv_backfill.pkl` (89 tickers, none overlapping
  the pin), then `delisted_alias_map.json` (17 aliases).
- Membership: `C:/nifty-satvik/data/nifty500_membership.csv` (880 rows, 813 tickers). See A1.
- Window 2017-01-01..2026-06-30. Panel sessions run from 2017-01-02 to 2026-06-29 (2348 sessions). Capital ₹10,00,000.

## Method (in the order of the spec)
1. Merge pin, backfill and aliases. Drop tickers with no membership period (813 left).
2. Compute per-ticker features on the full history: tv, adv20 (min 10), turnover63 median (min 31), bars (1-based
   row count), circuit_frac (126, min 63), membership flag, the four screens, eligibility, sigma, MR12 and MR6.
   Then cut to the window.
3. Size band: rank turnover63 descending among eligible names, `method="first"`. MID is rank in (100, 250].
4. Z-scores per date over all eligible names with a finite MR. WAZ = 0.5·Z12 + 0.5·Z6. NMS as in the spec.
5. Rankable set: the 561 tickers that were ever MID in the window keep all their price rows. rank = NMS where the
   name is eligible, MID and finite.
6. Book, each session in this order:
   - (if armed) stale bookkeeping;
   - build orders at the open against the standing target weights, using the previous close's equity;
   - fill sells, then buys with a uniform cash scale;
   - mark to market at the close;
   - if the session is a rebalance date, compute new target weights after the close and arm the book.
   `armed` is never reset, so the book re-trades daily (spec deviation 1).
7. Metrics from the closing equity curve over every panel session.

## Results
| metric | value |
|---|---|
| CAGR | 22.05% |
| Sharpe (ddof 0, √252, rf 0) | 1.143 |
| MaxDD | −37.26% |
| sell-fill rows (n_trades) | 2953 (928 exits, 2024 trims, 1 stale) |
| buy fills | 3116 |
| end equity | ₹66,22,039 |
| first session holding positions | 2018-02-01 |
| rebalances | 113 |

## Ambiguities and how I read them
- **A1. Membership file.** Three non-`_rebuilt` CSVs exist: `nifty500_membership.csv`, `_v2.csv` and `_naive.csv`.
  I used `nifty500_membership.csv`, the literal "default" name. It is byte-identical to `_v2.csv`, so only `_naive`
  (497 rows) would differ. The spec names `load_membership()` "default file" without a path.
- **A2. Alias `valid_until`.** I read the truncation as inclusive: dates up to and including `valid_until` are kept
  (TATAMOTORS ≤ 2025-09-30). The old symbol's series is the successor's full series, not limited to the old name's
  membership window. Membership then gates eligibility. Both symbols can be eligible on the same date with the same
  prices. I saw no simultaneous co-holding (MERCK→PGHL was a same-day switch), but the spec does not forbid it.
- **A3. "Panel".** Read as the union of dates on which any ever-MID ticker has a price row inside the window. Month-end
  rebalance dates come from that union. A Sunday Muhurat session (2019-10-27) is a session.
- **A4. Which day's ADV** feeds the participation cap and the slippage tier. The spec does not say. I used the
  `adv_rupees_20d` value on today's row. That value includes today's close × volume, a same-day look-ahead at the
  open. The alternative is the previous session's value. **Coin-flip.**
- **A5. circuit_frac with a NaN pct_change** (first row): counted as 0 (not a hit) and counted toward min_periods.
- **A6. NaN circuit_frac** (fewer than 63 rows): `not (NaN ≥ 0.20)` is True, so circuit_ok passes. The spec's rule
  "NaN counts as False" is applied to the final combined flag. hist_ok (bars ≥ 252) makes this moot in practice.
- **A7. `method="first"` tie order:** column order is alphabetical by ticker.
- **A8. Cross-sectional std for Z:** ddof = 1 (pandas default). The spec does not state it. Z12 and Z6 are each taken
  over the names with that MR finite. WAZ is NaN if either Z is NaN.
- **A9. NaN ADV on a tradeable row:** no participation cap, and the slippage tier is the worst one (0.40%). The spec is
  silent here.
- **A10. "No quote today":** no row for the ticker on that panel date, or open NaN/≤0. Absence is counted only for
  held names while armed. The counter resets on any quoted session. At 10, the name is closed at last mark ×
  (1 − 0.13%) with no slippage, following the spec's formula literally. The stale name keeps its target weight and
  can be re-bought if quotes return.
- **A11. Buy scale with cash ≤ 0, or q rounding to 0:** the buy is skipped. The minimum-trade test is applied before
  scaling only, not again after it.
- **A12. Rank ties:** sorted by rank descending, then ticker alphabetically.
- **A13. Order of carried holdings in `target`:** alphabetical. This matters only if truncation to 45 binds. It
  cannot bind, because the target is entrants plus top-45 holdings and so at most 45 names.
- **A14. Sizing equity:** the previous session's closing equity, including on the first armed session.
- **A15. Trade granularity and P&L.**
  - Each sell fill (full exit, trim, stale) is one row.
  - `entry` is the running average cost per share, including the buy fill's slippage and leg cost.
  - `entry_date` is the first buy of the current open lot.
  - `pnl` = net proceeds − qty × average cost.
  - Positions still open on 2026-06-29 (37 names) have no row. They are in final equity at the close mark.
- **A16. Metrics span.** The equity curve starts on the first panel session (2017-01-02), and the book is flat until
  2018-02-01 because hist_ok and sigma need a year of history. Those ~13 months of zero returns are included in CAGR
  years and in the Sharpe series. The spec says "daily returns of the closing equity curve" and does not say to start
  at the first trade. This choice moves CAGR and Sharpe materially.
- **A17. Slippage threshold** "order notional exceeds 0.5% of ADV" is read as strict `>`. ADV tiers use `≥`.
- **A18. Leg cost on the stale close** is applied, with no slippage (spec formula).

## Spec gaps that did not stop the build but could break a match
- A4 (ADV date) and A16 (metric start date) are the two readings most likely to move the headline numbers.
- The spec does not say whether the Z-score universe includes eligible names whose MR is NaN. They cannot contribute,
  so this is moot.
- No gap stopped the build.

## Comparison against the engine ledger (orchestrating session, after the clean room was frozen)

**Engine side.** `pipelines/research/run_0001_xsec_momentum.py` was run in-process on the same pin. It reproduced the
anchor exactly: CAGR 21.73%, Sharpe 1.130, MaxDD −37.17%, 2,951 sell rows [measured; ledger kept outside the repo].
So the anchor is reproducible in-process on this machine, contrary to `docs/references/plausibility_anchors.md:130`.

**Script.** `compare_engine.py`. Output: `comparison_vs_engine.json`.

| measure | value [measured] |
|---|---|
| positions opened (ticker, first entry date) | 922 of 926 engine positions also opened by the clean room (99.6%) |
| full exits matched on (ticker, exit date) | 893 of 906 (98.6%) |
| sell rows matched on (ticker, entry, exit) | 2,315 of 2,951 (78.4%) |
| sell rows identical (ticker, entry, exit, qty, exit price within 0.5%) | 931 of 2,951 (31.6%) |
| CAGR, clean room vs engine | 22.05% vs 21.73% (**+0.32 pp**) |
| Sharpe | 1.143 vs 1.130 |
| MaxDD | −37.26% vs −37.17% |
| daily equity, median absolute relative difference | 2.31% (max 2.70%) |

**Reading.**
- The two builds agree on what to hold and when to leave.
- They disagree on the size of the daily re-trades: the trim quantities.
- This is consistent with the clean room's two coin-flip readings [inferred]:
  - A4: which day's ADV sets the 5% cap and the slippage tier;
  - the minimum-trade test running before the cash scaling.
- The CAGR gap is within the 5% relative tolerance of verification rule 3 (1.5% relative).
