# Fault register

**Purpose.** One row for every error found in this programme's code, data, method or reports, from #209
(2026-11-17) on. The register looks for common-mode errors: the same kind of mistake made twice by the same process.
It is not there to assign blame. **Every future correction gets a row here, in the same PR that makes the correction**
(CLAUDE.md, owner 2026-12-03).

**Columns.**
- **found**: the date the error was found.
- **what**: the error and the result it produced.
- **made by**: the process that made it (engine code, research harness, a session's report, a data feed, a hook bypass).
- **caught by**: how it was caught.
- **rounds**: how many review rounds or reports the error survived before it was caught. 0 means it was caught
  before it was reported.
- **results touched**: what changed because of the error.
- **fixed in**: the PR or commit that fixed it.

**Sources for the back-fill.** These are `forward/SESSION_LOG.md` (the CORRECTION, FINDING and EXCEPTION entries),
the bodies of PRs #202–#268 (the "Correction" sections), and this session's work. Rows are [measured] from those
records unless they are marked otherwise. The "rounds" values are [inferred] from the record of when each claim was
first made.

| # | found | what | made by | caught by | rounds | results touched | fixed in |
|---|---|---|---|---|---|---|---|
| 1 | 2026-11-17 | Decay study used **cumulative** forward returns, which inherit the ranker's own trend. The "no decay / no half-life" result was an artifact. | research harness (method) | artifact audit / re-derivation | 1 (first PR version) | the decay verdict, withdrawn | #206 (marginal IC replaces it) |
| 2 | 2026-11-17 | The 650.2R / 260.44R gap was explained as open-at-cut marking. It is one trade with ₹0.05 risk. Both the session's explanation and the independent reconstruction were wrong. | session report + re-derivation agent | trade-level reconciliation | 2 | anchor convention text | #207 |
| 3 | 2026-11-17 | `run_bhanushali_cron.py --no-download` raised `KeyError: 'quarantined'`. Had it not crashed, it would have overwritten the published `data_quarantine.json` with an empty record. | engine code (offline path) | dry run for #209 | 0 | none (caught before any offline live run) | #210 (c415c9a) |
| 4 | 2026-11-29 | #219 close-out said the long-window 60/40 study used a modelled liquid fund. It used the real arbitrage-fund average. | session report | cash-leg reconciliation | 1 | close-out text only; numbers unchanged | #221 (85ca4e4) |
| 5 | 2026-11-29 | GENUINE_MOVE back-test claimed "0 of 3,573" releases were real CAs. NSE lists events under the **current** ticker, so renamed tickers (HEG→HEGAM demerger) were missed: a live release could have released a real demerger. | engine code (symbol join) | renamed-ticker check | 2 (#225, #226 descriptions) | #225/#226 descriptions corrected; live release logic | #227 (be90956); standing check #230 |
| 6 | 2026-11-30 | WIP commit 16eeb27 made with `--no-verify`. No nq/ or config.py file was touched, so the depgraph had nothing to regenerate. | session (hook bypass) | owner review | 1 | none measured | owner rule 2026-12-02 (CLAUDE.md) |
| 7 | 2026-11-30 | `test_skills_mirror` red locally: the gitignored skills mirror was stale. Reported as "3 failing test_scheduler_health tests", which did not reproduce. | local environment | re-run on main and branches | 1 | none | `python scripts/register_skills.py` (no commit) |
| 8 | 2026-11-30 | TECHM dry run on a **stale** local OHLCV cache was not representative: the series held only November bars. | session (method) | fresh-download dry run | 0 | none | SESSION_LOG 2026-11-30 |
| 9 | 2026-12-02 | `ca_engine.parse_announcement` raises `ValueError` on subjects with a doubled decimal point ("Rs 0..30"). Live callers catch it, giving shadow AMBER and no release. | engine code (parser) | 2016–18 backfill (#240) | 0 | none live (fail-safe) | **OPEN**: live change, waits for the owner |
| 10 | 2026-12-02 | RP-02b: block 26 described as looser than block 8. On 2006–26 the 60/40 p95 *rises* with block length. The "5-seed interval" was grid quantisation, not uncertainty. | research harness / report | RP-02c addendum | 1 | RP-02b text superseded in part | #247 (07f0038) |
| 11 | 2026-12-02 | #247 replica gap: the terminal liquidation week was included in the risk series. | research harness | blind replica differencing | 0 | none (reconciled before report) | #247 |
| 12 | 2026-12-02 | History guard's open-ticker read ignored `--state-dir`, so scratch runs read the live state. | engine code | Saturday pre-flight dry run | 0 | none (normal-run results identical) | #248 (2094566) |
| 13 | 2026-12-03 | RP-04 tax engine (D2–D4) skipped an FY's tax whenever 31 March was not a trading day. D3 19.62 → 17.84, D4 18.59 → 18.28, D2 11.88 → 10.71. | research harness | replica of D4 STCG split | 1 | RP-04 after-tax table | RP-04 addendum (SESSION_LOG 12-03) |
| 14 | 2026-12-03 | −0.29R hybrid figure quoted in #258 for #257 came from a local scan re-run on a different price cache. On the committed record it is −0.32R. | session report (uncommitted input) | reconciliation table | 1 | #257/#258 quoted figure | #260 (049e7b2) |
| 15 | 2026-12-03 | #251 card band reversal: proposed printing the engine fill band, which reversed the 11-30 rule. | session proposal | owner review | 1 | none (closed unmerged) | #251 closed; decisions.md (I) |
| 16 | 2026-12-03 | EOD risk scan read TECHM's 1:1 bonus (ex 2026-11-30) as a −53% loss and a false RED. | engine code (new scan) | first dry run of #262 | 0 | none (fixed before merge: CA restatement → AMBER) | #262 (9163123) |
| 17 | 2026-12-03 | Feed diagnosis said niftyindices TRI was blind from Actions. Only the EOD scan's `/Backpage.aspx/` endpoint returns HTML; the weekly scan's `/BackPage/` endpoint returns JSON. | session report + probe design (tested one endpoint) | probe rerun 47250120765 | 1 (#266 first draft) | feed table; EOD scan endpoint | #266 (correction section); #267 probe |
| 18 | 2026-12-03 | Probe test keyed responses on URL only, so a second POST to the same URL broke it. | test code | CI on #267 | 0 | none | #267 (18b3b9d) |
| 19 | 2026-12-04 | Formula parity harness compared 0 rows for ATR13: column names differed across frames. | research harness | zero-row count noticed | 0 | none (fixed before report) | #268 |
| 20 | 2026-12-04 | `risk_features.beta126` divides a pairwise covariance by the index variance over **all** rows of the window, so it mixes two samples where the stock has missing days (20,451 rows). | engine code (definition) | formula-library parity | — (latent since written) | research features that read beta126 [not yet checked] | **OPEN**: owner decision (#268 switch-over table) |
| 21 | 2026-12-04 | Fly fetcher draft: BSE fallback called every time, and a 403 never reached the 10-minute stop (bounded by max_tries instead). | engine code (new fetcher) | mocked-HTTP tests | 0 | none | feat/fly-bom-feeds before PR |
| 22 | 2026-12-04 | `grade` column of `research/substrate/tv_review/all_trades_uncapped.csv` marks a fill on the entry window's first session (`pipelines/report/export_all_trades.py:67-71`); every row is Grade A (971/971). **Confirmed** 2026-12-04. | export code (column semantics) | clean-room replica E1; confirmed by `pipelines/diagnostics/grade_column_audit_2026_12.py` | — (latent since 2026-07-17) | none of #242/#244/#246/#250/#254/#256/#259 or the 655 count (all use `grade_a_entries`); only the E1 comparison, which dropped 162 Grade-A trades | `diagnostics/research/2026-12_grade_column/README.md`; exporter label to be renamed in an owner-approved PR |
| 23 | 2026-12-04 | `corporate_actions_demerger_register.csv` says "complete from 2019" but omits PEL 2022, NIITLTD 2023, GFLLIMITED 2019, SUVEN 2020. | data register | clean-room replica E1 | — (latent) | trades in those names around the ex-dates [not checked] | **OPEN** |
| 24 | 2026-12-04 | Written spec vs engine: RULES_SPEC §3 skips a trade whose Monday open is > 20% above the SMA, the engine fills a later open that week; §3.6/§5 price the +2R half at next Monday's open, the engine books exactly entry + 2R; §8 says prices are not dividend-adjusted, the ledger's vendor prices are. | spec documents (drift from code) | clean-room replica E1 | — (latent) | the spec, not the record (which side is right is an owner call) | **OPEN**: update the spec or the engine |
| 25 | 2026-12-04 | Vendor (yfinance) repeats the prior close on whole-market dates (2025-03-18: 610 names; 2024-01-15: 86) and prints one-day non-official closes (175 days); 4 split/bonus adjustments land one session early. | data vendor | E2 data audit | — (latent) | every backtest reading `data/ohlcv.pkl` on those days [not measured] | **OPEN** (E2 report) |
| 26 | 2026-12-04 | CA engine PROVISIONAL gap test would call the 2020-03-23 crash a 1:5 bonus for BRIGADE, HAL, ONGC (vendor factor ≈ 1). | engine rule | E2 data audit | — (latent; PROVISIONAL runs only with no announcement source) | none live (shadow) | **OPEN**: owner decision with dossier decision 10 |
| 27 | 2026-12-04 | Grade-column report draft claimed the E1 comparison filtered the engine ledger on `grade=='A'` (162 trades dropped). It did not: the grep hit `swing_clean_room.py:412`, the clean room's filter on its **own** signals. | session report (grep read without its context) | E1 rerun (ledger re-hash identical) | 0 (corrected before the final report) | none | `diagnostics/research/2026-12_grade_column/README.md` correction |
| 28 | 2026-12-04 | Price basis of the current swing engine: signals, stops and fills run on yfinance prices back-adjusted for **dividends** as well as splits/bonuses (E1: 173 mismatches; E2). Owner standard (2026-12-04): split/bonus-adjusted exchange prices, not dividend-adjusted, dividends credited as cash on the ex-date. | engine data choice | E1 / E2 | — (latent) | every swing backtest on `data/ohlcv.pkl` | **OPEN**: standard in CLAUDE.md; engine conformed in an owner-approved PR |
| 29 | 2026-12-04 | `docs/references/plausibility_anchors.md:130` said the 0001 anchor (21.73% / 1.130 / −37.17%) is **not reproducible in-process**. It is: `run_0001_xsec_momentum.py` run in-process on the pin gave 21.73 / 1.130 / −37.17 and 2,951 sell rows (owner item E). | reference doc (stale caveat) | E clean-room comparison | — | none (the caveat only discouraged reproduction) | **FIXED**: anchor row reworded in the same PR |
| 30 | 2026-12-04 | `nq/data/genuine_move.fetch_bc_rows` parses the exchange bc file with `pd.read_csv`; the file's last column (PURPOSE) is unquoted and can hold a comma (TCS, PR 11-10-2019: `INT DIV-RS 5, SPL DIV-RS …`), which raises a tokenizer error. In `live_releases` the error is caught and **no hold is released that week** (fail-safe direction). | engine parser | F bc-cache build | — (latent) | live GENUINE_MOVE release: a missed release, never a wrong one [inferred] | **OPEN until F's live switch**: folded into F's parser `nq.data.ca_release.parse_bc`, with a test (lead quant 2026-12-04: no separate live fix) |
| 31 | 2026-12-04 | Study 0001's book re-trades toward equal weight **every session**, not monthly: `armed` is set at the first rebalance and never reset (`nq/engine/rebalance_book.py:202,220,430`), while the pre-registration says monthly. Measured: 311 vs 158 trades/yr, costs 2.12 vs 1.81 pp/yr, pre-tax 21.73% vs 21.64%, after tax 17.84% vs 17.93% (`diagnostics/research/2026-12_0001_monthly_rebalance/`). The paper record runs the as-coded version. | engine rule vs pre-registration | clean-room 0001 spec (E) | — | 0001 anchor, RP-04 D3, `forward/records/xsec_momentum_0001.csv`, 70/30 blend record (all as coded; effect ≈ 0.1 pp) | **OPEN**: owner decision; no code change |

## What repeats

- **Session reports quoting a number from an uncommitted or unrepresentative input** (rows 8, 14). The rule
  "reproduce-before-trust" already covers this; both were caught within one round.
- **Symbol and identity joins** (row 5) and **calendar edge cases** (rows 13, and the W-FRI vs ISO-week difference in
  #268) are the main engine-side kinds. Both stay silent until a specific event exposes them.
- **Testing one variant and generalising** (rows 1, 17): one endpoint, one return definition.
- Of 31 rows, **9 were caught before any report (rounds 0)**. None is known to have reached live money [inferred from the
  "results touched" column]. Nine are still open (rows 9, 20, 23–26, 28, 30, 31); rows 22–31 come from the independent audit and its follow-up.
