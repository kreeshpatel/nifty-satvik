# E1 isolation rerun: clean-room swing book, comparison fix and vendor-price isolation

**Goal line.** This serves mission verification rule 3 (independent re-derivation of the live swing book). It
separates the *data* share of the clean-room/engine gap from the *spec* share. It changes nothing live and
spends no trials.

**Result: both runs still FAIL the pre-stated pass mark** (≥95% of trades identical; CAGR within 1pp).

| run | prices | identical % | entry-match % | R-book CAGR clean / engine | gap | pass? |
|---|---|---:|---:|---:|---:|---|
| 1. comparison fix | bhavcopy + clean-room CA factors | **27.3%** (142/520) | **53.8%** (280/520) | 64.2% / 58.0% | **+6.2pp** | FAIL / FAIL |
| 2. isolation | engine's `data/ohlcv.pkl` (vendor, back-adjusted) | **35.6%** (171/480) | **70.8%** (340/480) | 59.5% / 58.0% | **+1.4pp** | FAIL / FAIL (close) |

Both rows are [measured], `comparison_summary.json`. Window: entries 2020-04-01..2024-06-30, P2-exit +
discipline, clean-room Grade A = top 5 by CRS, v2 membership. 2021-03-01 sensitivity: run 1 55.1/28.7,
run 2 75.1/38.3 (entry/identical).

---

## 1. Method (unchanged except the price source)

- **Correction to the premise of the request.** The original comparison did **not** filter the engine file
  on `grade=='A'`. `compare.load_engine` drops only rows with entry > 2024-06-30. Run 1 therefore compares
  against all 419 engine rows in the window (of the file's 971 rows, 713 have entry ≤ 2024-06-30), exactly
  as before. Rerunning it reproduced the original ledger **byte-identically** (sha `729a3502…`, the same
  hash frozen in the original audit) and gave the same numbers. The "fix" changes nothing because the
  defect was not present. A20 (`grade` = first-session fill) stands as a finding about the file, not about
  this comparison.
- **Still blind:** no engine, lab, metrics, pipeline or test code was read. `data/ohlcv.pkl` was read with
  `pickle.load` (sha `f8625a8f…`, the `dataset-pin-20260701` pin; 710 tickers, 2017-01-02..2026-06-29). No
  `nq/` import.
- **Run 2 changes only the loader** (`load_daily_vendor` in `swing_clean_room.py`). It uses vendor
  Open/High/Low/Close as-is (already adjusted for dividends, splits and bonuses), applies no clean-room CA
  factors, and computes turnover as Close×Volume. Ticker-to-canonical mapping is the same alias map. Signals,
  ranking, fills, stops, exits and R are the same frozen code as the original audit.
- **Freeze order:** the four new ledgers were hashed at 21:59:34 (`FROZEN_BEFORE_COMPARISON.sha256`) before
  any comparison ran.
- **Aggregate (identical on both sides):** equal-risk R-book. Each trade risks 1% of a fixed notional;
  yearly return = 1% × ΣR of trades exiting that year; CAGR is geometric. It is a construct, not a strategy
  return. The engine file has no equity curve.

## 2. Mismatch causes (`mismatches.csv`, column `run`)

| bucket | run 1 (bhavcopy) | run 2 (vendor) |
|---|---:|---:|
| **spec ambiguity, total** | **150** | **216** |
|  A19 half-fill price | 79 | 126 |
|  A15 ext-cap rollover | 40 | 47 |
|  A16 blow-off / wk20 arming | 28 | 40 |
|  A10b 52-week count | 3 | 3 |
| **data difference**, total | 173 | 63 |
|  …dividends / CA / price margins (signal fails by a hair, top-5 shifts, stop/trail/R moved by dividends) | 173 | 0 |
|  …universe: engine trades a name absent from `ohlcv.pkl` (backfill names: ISEC, THYROCARE, RELCAPITAL, ALLCARGO, …) | — | 20 |
|  …universe (inferred): engine top-5 drops a clean-room rank-4/5 name; consistent with extra backfill signals ahead of it | — | 43 |
| data difference, unverifiable (engine never trades the name 2017–2024H1: BEL, LTM, UPL, BOSCHLTD, …) | 20 | 10 |
| knock-on (name held by an upstream mismatch) | 28 | 20 |
| clean-room bug (PNBHOUSING rights issue not adjusted) | 1 | 0 |
| unresolved | 6 | 0 |
| **total mismatch rows** | **378** | **309** |

**What the isolation shows [measured].** On the engine's own prices:
- every engine trade's signal is reproduced: engine-only "no clean-room signal" goes from 34 to 0, and
  engine-only rank differences from 54 to 0;
- every residual R or exit gap on a matched pair is one of the four spec rules;
- every remaining unmatched trade is a universe gap (the backfill names) or a knock-on from one.

The run-1 data bucket (173) was entirely the price source.

**The remaining failure is spec plus universe, not data:**
- The four spec rules account for 216 of 309 rows.
- 63 more come from the engine ledger using a universe larger than `ohlcv.pkl` [inferred]: 20 engine trades
  are in names not in the pin at all. I read only `ohlcv.pkl`, as instructed. Adding `ohlcv_backfill.pkl`
  is the obvious next isolation step.

## 3. Spec-ambiguity rules: the two readings

| rule | clean-room reading (from the written spec) | engine reading (inferred from its ledger) | evidence |
|---|---|---|---|
| **A19** half at +2R | sell half at the **next Monday open** after a weekly close ≥ entry+2R (REPRODUCE §3.6; RULES_SPEC §5 "every exit … filled at the NEXT MONDAY'S OPEN") | half booked at **exactly entry+2R** (STRATEGY §6 "when price reaches entry+2R, sell half") | with the half repriced at 2R, R matches the engine to 2dp on most pairs |
| **A15** 20% extension cap | the first in-range open over the cap **kills the trade** (RULES_SPEC §3 "skip the trade entirely") | the over-cap day is skipped and a **later in-range open under the cap fills** (ADR 0009 "skip any fill priced >20%") | all 47 engine-only fill gaps in run 2 are later-day fills after an over-cap day |
| **A16** blow-off / wk20 arming | MFE from **intraweek highs** since entry; "new high" = week high above all prior daily highs since entry | arms later / less often: consistent with **close-based MFE** and/or a different new-high reference | 40 matched pairs where the clean room exits earlier on blow-off or wk20 |
| **A10b** 52-week backstop | first weekly close ≥ 364 calendar days after the fill | exits **one week earlier** (counts the entry week as week 1) | 3/3 cases differ by exactly 7 days |

**Counterfactual, not run [inferred]:** resolving A19 alone would turn up to 126 more run-2 pairs
identical, putting the ceiling near (171+126)/480 ≈ 62%. Adding A15, A16 and the backfill universe is what
the rest would need. This was **not** run: tuning the clean room to the engine's readings would make it an
expensive way of agreeing.

## 4. Other numbers [measured]

| | run 1 | run 2 | engine |
|---|---:|---:|---:|
| trades in window | 381 | 401 | 419 |
| total R (gross, closed) | 358.3 | 404.1 | 391.1 |
| mean R | 0.940 | 1.008 | 0.933 |
| clean capital book CAGR / Sharpe / MaxDD (₹10L, 2020-03..2024-06) | 22.2% / 1.07 / −33.7% | 29.1% / 1.38 / −27.1% | no equity curve in file |

R-book by exit year (ΣR, run 2 vs engine): 2020 67.0 vs 67.7 · 2021 55.7 vs 62.7 · 2022 14.8 vs 12.8 ·
2023 134.4 vs 133.7 · 2024 129.8 vs 112.0 · 2025 2.4 vs 2.3. Run 2's higher mean R is in the direction
A19 predicts (Monday-open halves are worth about +0.3R each on this book).

Run 2 also independently reproduces the anchors' VMART trade: entered 2019-05-06 with risk 0.0074% of entry,
outside the window, −650.9R here against −389.8R in the anchor. Same mechanism; the size differs with the
exit fill.

## 5. Ways this could still be an artifact

1. **Universe.** The engine ledger includes names absent from `ohlcv.pkl`, so the "isolation" is
   price-isolated but not universe-isolated. *Not ruled out; 63 rows.*
2. **The engine file is a July-2026 export** with its own filters: 10 names never appear in it, even though
   they are on the same prices here. *Not ruled out.*
3. **Variant and membership choices** carried over from the first audit (P2_disc_A, v2). The ALL-grade
   variants match far worse (14% entry), which confirms the engine ledger is an A-only book.
4. **The R-book CAGR** is sensitive to tiny-risk trades. *Not ruled out;* treat the +1.4pp as indicative.

## 6. Files

`swing_clean_room.py` (frozen audit code + vendor loader, E1-only variant list) · `compare.py` ·
`diagnose.py` · `classify.py` · `finalize.py` · `trades_P2_disc_{A,ALL}_v2_{bhav,vendor}.csv` ·
`FROZEN_BEFORE_COMPARISON.sha256` · `comparison_summary.json` (+ `_raw`) · `mismatches.csv` (both runs;
`spec_rule`, `reading_clean`, `reading_engine` columns) · `mismatches_{bhav,vendor}.csv` ·
`diagnosis_{bhav,vendor}.csv` · `equity_*`, `run_summary_*`. No raw price data is stored here.

## Addendum (lead-quant item 4, 2026-12-04): the all-grades uncapped list

**Question.** The E1 primary comparison is already uncapped: no cash and no seat limit on either side. Both ledgers
still apply the Grade-A top-5 rank, so an entry missed on one side can move which names reach the top 5. Both also hold
one position per name. To separate rule differences from that cascade, the comparison is repeated on **every signal**
(all grades, uncapped) on the engine's own vendor prices.

**Inputs.**
- Clean room: `trades_P2_disc_ALL_v2_vendor.csv`, from the same frozen run.
- Engine: `pipelines/report/export_all_trades.py all`, the all-grades uncapped ledger.
  - The engine file is kept outside the repo. Its sealed rows (entries after 2024-06-30) are dropped on load by `compare.py`.
- Window, key and identity definition: unchanged from `compare.py`.
- Script: `compare_allgrades.py`. Output: `comparison_allgrades.json` [measured].

| list | union | entry match | identical | identical among common entries |
|---|---|---|---|---|
| Grade A (E1 primary) | 480 | 70.8% | 35.6% (171) | 50.3% (171/340) |
| **all grades, uncapped** | 1,291 | **89.2%** | **48.4%** (625) | **54.3%** (625/1,152) |

**Reading.**
- **The rank cascade explains most of the entry gap.** Without the top-5 filter, entry agreement rises from 71% to 89%.
  The remaining 11% is mainly the universe (backfill names) and per-name blocking [inferred].
- **Exits are a rule difference, not a cascade.** Among trades both engines entered on the same day, only about half
  are identical under either list. These mismatches resolve to the A19/A16/A10b rules in `forward/specs/swing_live.md`,
  chiefly the +2R tranche filled as a resting limit [inferred from the E1 cause tags].
