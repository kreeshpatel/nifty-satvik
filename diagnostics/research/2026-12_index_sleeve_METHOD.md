# Sizing run 2, fund check (RP-08), index-sleeve grid (RP-02), correlations (RP-03), DSR re-score (RP-01) — METHOD

**Committed before any result.** **Class: MEASUREMENT / EXPLORATION.** No rule change, no trial, no screen row, no
sealed read, no live change. **Standing counts: screens 25 · sealed opens 4 · n_trials 3** (unchanged).

**Goal line.** Each item serves the mission in one line:
- **Sizing run 2** (SYS-04): does a risk budget that binds before the 20% cap buy after-tax return at equal drawdown?
- **RP-08 / RP-02 / RP-03**: what the index-fund fallback core and its quality and low-vol diversifiers deliver after
  tax and drawdown. The mission's fallback is "core capital goes into the index fund".
- **RP-01**: how much of the research record survives a lifetime multiple-testing deflation.

**Owner decisions in force (2026-12-02):**
- #244 is merged (42eb670).
- Glossary #245 is merged (4effba9). It reworded the KILL header and added ST-14..16 and RP-01/02/03/08.

**Holdout guard.** Item 1 is a strategy statistic: its prices are cut at 2024-06-30, through
`nq.lab.ensemble.prepare_context`. Items 2–4 use only published index TRIs and fund NAVs, which are not strategy
outputs and not a sealed slice (the precedent is `2026-11-19_static_long_window_alpha.md` Step 0). Item 5 reads
reported numbers only.

**Data, fetched 2026-12-02 before this document** (raw files saved; nothing computed):
- **Daily TRI, 2005-04-01..2026-12-01.** `pipelines/build/fetch_index_tri_long.py`, from the niftyindices
  `getTotalReturnIndexString` endpoint, to `diagnostics/research/benchmarks/tri/long/`. Base and launch dates are
  from each index's factsheet:

  | index | base | launch | months before launch are |
  |---|---|---|---|
  | Midcap150 Momentum 50 | 2005-04-01 | **2022-08-16** | BACK-TESTED |
  | Midcap150 Quality 50 | 2005-04-01 | **2019-10-24** | BACK-TESTED |
  | Low Volatility 50 | 2003-12-31 | **2012-11-19** | BACK-TESTED |
  | Alpha Low-Volatility 30 | 2005-04-01 | **2017-07-10** | BACK-TESTED |
  | Quality Low-Volatility 30 | 2005-04-01 | **2017-07-10** | BACK-TESTED |
  | Alpha Quality Low-Volatility 30 | 2005-04-01 | **2017-07-10** | BACK-TESTED |
  | Midcap 150 | 2005-04-01 | **2016-04-01** | BACK-TESTED |

  "Nifty Midcap150 Low Volatility" **does not exist**: the endpoint has no series under any name tried, and it is
  not among the niftyindices strategy indices.
- **Fund NAVs.** AMFI daily NAVs via the api.mfapi.in mirror (`.cache/rp02_raw/amfi/<code>.json`):
  - Momentum 50: 150902, 150738, 152916.
  - Midcap150 Quality 50: 150428, 150313.
  - Alpha LV 30: 150487, 153086, 152616, and the FOF 149158.
  - Arbitrage: Kotak 119771 and ICICI Pru 120364, both direct-growth from 2013-01.
  - Liquid: HDFC regular-plan growth 100868, from 2006-04-02.
  - No index fund exists for Low Volatility 50, Quality LV 30 or Alpha Quality LV 30 [measured: absent from AMFI
    search].
- **Expense ratios.** AMFI `api/populate-te-rdata-revised` for November 2026, all schemes (`ter_2026-11.bin`, xlsx).
  Direct-plan BER and total TER.
- **AUM: NOT OBTAINED.** AMFI's scheme-wise AUM disclosure could not be reached programmatically. It is reported
  blank; it feeds nothing.
- **Cash-leg proxy before 2013: DEVIATION from the request [assumed].** The 91-day T-bill series was unavailable:
  FRED has no India T-bill series (404 / reset), and RBI DBIE is interactive. The proxy used is HDFC Liquid regular
  NAV return − 0.30%/yr. That is the repo's existing arbitrage proxy (`config/tax_india_fy2627.yaml`:
  `liquid_minus: 0.003`).
  - The liquid NAV starts 2006-04-02, so **the RP-02 window starts at the 2006-04 month-end, not 2005-04**.
  - 2013-02 onward, the cash leg is the Kotak arbitrage direct NAV.

---

## 1. Sizing run 2 — ADDED AFTER FIRST LOOK (owner option 2, 2026-12-02)

It counts toward multiplicity as 3 added configurations, measurement only.

**Configs** (the patched engine of `diag_sizing_cluster_2026_12.py`, hooks as before):
- `cap_bf100`, `cap_bf125`, `cap_bf150`: hybrid R unit, a **fixed** budget B = 1.00%, 1.25% or 1.50% of sizing
  equity, the 20% notional cap kept, the 5% ADV cap, **no cluster cap** (ST-15 parks it).
- The notional cap is **not** raised.
- Same 20 paired paths as #244, against `cap_a` from #244 (cached).

**Idle cash in the arbitrage leg.** Daily book return r'_t = r_t + c_{t−1} × a_t.
- c is the cash share of equity at the prior close (position log for the base path; for the other paths,
  1 − Σnotional/equity is not logged, so c is the base path's cash share on that date for the same config
  [assumed]).
- a_t is the Kotak arbitrage direct NAV daily return. The same treatment applies to `cap_a`.

**After tax.**
- The book: `nq.runner.research.after_tax_curve` (STCG 20%, calendar-year) on the trades.
- The arbitrage leg: 12.5% on its annual gain [assumed: equity-taxed units held > 12 months; the ₹1.25L exemption is
  ignored].
- After-tax daily return = book after-tax return + c × a × (1 − 0.125).

**Equal p95.**
- For each pair ((a), b_x), the 20-path median 156-week p95 drawdown (as in #244) is computed for both.
- The book with the **higher** p95 is scaled: r″ = k·r′ + (1 − k)·a_t·(1 − 0.125). k ∈ (0, 1] is found by bisection
  so that its 20-path median p95 equals the other's, using the same bootstrap seeds.
- Then compared on the 20 paths: after-tax CAGR and Sharpe, median and 5–95%, and the paired difference.

**Also reported** (base path):
- the share of fills where the **budget** binds, i.e. B × E / R_unit < 20% notional and < ADV cap;
- mean positions, idle cash, fills skipped for cash.

## 2. RP-08 fund check

One row per fund:
- AMFI code, name, inception (first NAV), AUM (blank);
- direct-plan BER and total TER (AMFI, November 2026);
- **annual tracking difference**: calendar-year fund NAV return − TRI return, over full years after inception, plus
  the annualised difference over the common period;
- **tracking error**: annualised std of daily (fund − TRI) returns on common dates.

Arbitrage funds have no TRI in hand (the Nifty 50 Arbitrage index was not fetched), so TD and TE are n/a; their
CAGR is shown.

**Feed to RP-02:**
- The index TD is the median, across that index's funds, of the annualised TD.
- Where no fund exists (LV50, QLV30, AQLV30), it is the median TD of all equity index funds in the table [assumed].
- The arbitrage leg uses its actual NAV, so no TD is applied.

## 3. RP-02 index-sleeve grid — EXPLORATORY

The January choice of weights will be pre-registered.

**Series.**
- Month-end TRI levels, 2006-04..2026-11 (the last full month).
- Equity fund monthly return = TRI return − TD/12.
- Cash/arbitrage monthly return as in §0.

**Grid.**
- A = Midcap150 Momentum 50.
- B is each of Midcap150 Quality 50, Low Volatility 50, Alpha LV 30, Quality LV 30 and Alpha Quality LV 30: one table
  per B.
- Equity share e ∈ {0.30, 0.35, …, 1.00} (15 values).
- A:B split ∈ {100:0, 75:25, 50:50, 25:75, 0:100}.
- The rest is in arbitrage.
- **Distinct cells: 15 × (1 + 4 × 5) = 315** (the 100:0 column is shared by all B tables).

**Simulator** (lot level, ₹20L start, the FULL stage):
- Bought at the 2006-04 month-end. **Annual rebalance at each March month-end**, back to targets.
- Every buy opens a FIFO lot; every sale consumes FIFO lots.
- A gain is long-term if the lot is held > 365 days (12.5% on the FY's net LTCG above ₹1,25,000), else short-term
  (20%).
- Set-off: STCL against STCG, then LTCG; LTCL against LTCG only. Unused losses carry forward 8 years.
- No tax inside funds. The arbitrage leg is taxed as equity.
- The FY's tax is paid at the March rebalance out of the portfolio before re-targeting.
- Terminal: all lots are sold at the last month-end and that FY's tax is paid. **After-tax CAGR = liquidation
  value.** The monthly mark-to-market NAV after taxes paid feeds the risk numbers.

**Risk.**
- **p95 of the worst 36-month drawdown**: stationary block bootstrap of the cell's monthly after-tax MTM returns,
  mean block 12 months, 10,000 paths of 36 months. The max drawdown of each path; p95 across paths. The same random
  indices are used for every cell.
- **Replays**: the worst drawdown of the MTM NAV inside 2008-01..2009-03, 2020-01..2020-06 and 2024-09..2026-06,
  measured from the window's first value.

**Outputs.**
- (i) For each cap, **p95 ≤ 25 / 35 / 50%**: the highest after-tax CAGR cell per B table and overall, with its replay
  drawdowns.
- (ii) Return per extra point of drawdown between caps: ΔCAGR / Δp95 of the best cells.
- (iii) **Anchor**: 60/40 Momentum 50 / arbitrage in this same model, on 2017-01..2026-06.
  - Target: ST-01's ~14.97% / p95 ~24.2%, within 0.3pp, or explained.
  - Neither ST-01 figure appears in any committed artifact [measured, repo search]. The nearest committed result is
    `2026-11-19_static_long_window_alpha` 60/40: 15.64% / 23.99%. It uses daily data, weekly 156-week p95, block 8,
    and a 31-March re-weight. Both comparisons are reported.

## 4. RP-03 correlations

- **Rolling 36-month Pearson correlation** of monthly TRI returns for every pair of the seven indices: full-period
  value, rolling median, minimum and maximum.
- **Correlation of daily returns inside the windows** 2008-01..2009-03, 2018-01..2018-12, 2020-01..2020-06 and
  2024-09..2026-06, for Momentum 50 against each other index.
- One chart (PNG): rolling 36-month correlation of Momentum 50 against each B and against Midcap 150.

## 5. RP-01 deflated-Sharpe re-score

**Candidates.** Every file in `research/findings/` (94) and every pre-registration in
`diagnostics/research/preregistry/` (111) without a finding.

**Extraction** (rule fixed here, done by a sub-agent reading each file into
`2026-12_index_sleeve/rp01_extraction.csv`):
- the candidate's own annualised Sharpe and the baseline Sharpe, as reported;
- the evaluation window (start, end) and the return frequency;
- any reported alpha t-statistic;
- the line it came from.

A file with no candidate Sharpe is listed as **not scorable** with the reason. Nothing is imputed.

**Scoring** (`nq.validation.dsr.deflated_sharpe_ratio`):
- The per-period Sharpe is SR_annual / √252 for daily data (weekly √52, monthly √12). n_obs = periods in the window.
- Skew 0 and kurtosis 3 unless reported [assumed].
- `sharpe_variance` is the cross-candidate variance of the per-period Sharpes [assumed].
- Lifetime trial counts:
  - **ledger** `lifetime_n_trials()` = **141** (138 pre-reset + 3);
  - ledger family-level 80 (77 + 3);
  - **file count** 111 pre-registrations.
- **Pass**: DSR > 0.95 at N = 141.
- **t > 3 flag**: the reported alpha t if present, else SR_annual × √years.
- **50% decay haircut**: SR_h = baseline + 0.5 × (candidate − baseline), with DSR re-scored. Where no baseline is
  reported, SR_h = 0.5 × candidate.
- Headline: the count passing at N = 141, at N = 80 and at N = 111, before and after the haircut.

## 6. Artifact checks to answer (rule 2)

1. **Back-tested index history.** Most of each index's history pre-dates its launch. Results are split pre / post
   launch where it matters, and the factor index windows are flagged.
2. **The cash proxy** before 2013 (a liquid regular plan − 0.3%).
3. **Unknown TD for indices without funds.**
4. **One grid searched over 315 cells, then the max picked.** This is exploratory, and the winner is optimistic by
   selection.
5. **Monthly vs weekly risk metric**, against the anchor.
6. **RP-01 extraction ambiguity** (which Sharpe is "the candidate's").
7. **Sizing run 2's cash share on non-base paths** is borrowed from the base path.
8. **Bootstrap common random numbers** make cell comparisons sharper than independent draws would.

## 7. Replica (rule 3)

A fresh `blind-replica` gets this document and the raw files, not the scripts. It recomputes the headline numbers:
- RP-02: the 60/40 anchor and the best cell at each cap (CAGR, p95, replays);
- the RP-08 TD and TE for the Momentum 50 funds;
- RP-03: the crash-window correlations;
- sizing run 2: k and the equal-p95 CAGR and Sharpe;
- RP-01: the pass counts, from the extraction CSV.

A difference above 5% relative on a decision-driving number is reconciled before reporting.
