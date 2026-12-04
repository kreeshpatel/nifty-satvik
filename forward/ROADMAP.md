# Nifty Satvik — roadmap (the living plan)

**How to use this file.** Every task's goal line names the roadmap item it serves, and the PR that does the work updates
that item's status here, in the same PR. Status: **TODO** · **IN PROGRESS** · **DONE** · **BLOCKED**. Links are to the PRs
that moved the item. Created 2026-11-30 from the owner's plan; statuses filled from PRs #209–#232 (merged) and #225 (open).

The mission, the verification rules and the live-change go-ahead rule are in [`CLAUDE.md`](../CLAUDE.md). Nothing here
changes live behaviour by being written down: each live change still needs the owner's explicit go-ahead.

---

## Systems

| # | system | scope | status | PRs |
|---|---|---|---|---|
| 1 | **Data platform** | exchange-first prices, corporate-action engine, XBRL, events, membership, surveillance, benchmarks, calendar, two-source checks, freshness alarms | **IN PROGRESS** | NSE XBRL results [#217](https://github.com/kreeshpatel/nifty-satvik/pull/217); Phase 0 panels and events [#218](https://github.com/kreeshpatel/nifty-satvik/pull/218), [#219](https://github.com/kreeshpatel/nifty-satvik/pull/219); readiness audit v2 [#213](https://github.com/kreeshpatel/nifty-satvik/pull/213); stop record [#216](https://github.com/kreeshpatel/nifty-satvik/pull/216), [#223](https://github.com/kreeshpatel/nifty-satvik/pull/223); bhavcopy feed and CA engine (shadow) [#225](https://github.com/kreeshpatel/nifty-satvik/pull/225); GENUINE_MOVE release live [#226](https://github.com/kreeshpatel/nifty-satvik/pull/226), [#227](https://github.com/kreeshpatel/nifty-satvik/pull/227); APLAPOLLO review [#224](https://github.com/kreeshpatel/nifty-satvik/pull/224) |
| 2 | **Research lab** | measurement harness, replicas, artifact checks, the exploration lane | **IN PROGRESS** | research record [#220](https://github.com/kreeshpatel/nifty-satvik/pull/220); sizing/stop stress [#211](https://github.com/kreeshpatel/nifty-satvik/pull/211); robustness and diversification [#231](https://github.com/kreeshpatel/nifty-satvik/pull/231); renamed-ticker check in verify-before-report [#230](https://github.com/kreeshpatel/nifty-satvik/pull/230); exploration-lane draft in the January pack [#221](https://github.com/kreeshpatel/nifty-satvik/pull/221) |
| 3 | **Alpha model** | company engine 0153 (L1 earnings trend, L5 crash risk, L2/L3 surprise and seasonality, L4 spill-over) | **IN PROGRESS** (Phase 0 done; pre-registration awaits signature in January) | [#218](https://github.com/kreeshpatel/nifty-satvik/pull/218), [#219](https://github.com/kreeshpatel/nifty-satvik/pull/219), [#221](https://github.com/kreeshpatel/nifty-satvik/pull/221) |
| 4 | **Sizing engine** | size = min(risk budget / stop distance, 20% notional cap, liquidity cap, cluster headroom) × confidence in edge | **TODO** | measurement inputs: [#211](https://github.com/kreeshpatel/nifty-satvik/pull/211), [#231](https://github.com/kreeshpatel/nifty-satvik/pull/231) |
| 5 | **Portfolio constructor** | 20–30 names, cluster/sector caps, hysteresis, tax-aware selling, arbitrage cash | **TODO** | tax inputs: [#212](https://github.com/kreeshpatel/nifty-satvik/pull/212), [#214](https://github.com/kreeshpatel/nifty-satvik/pull/214), [#215](https://github.com/kreeshpatel/nifty-satvik/pull/215); 60/40 forward record [#219](https://github.com/kreeshpatel/nifty-satvik/pull/219) |
| 6 | **Risk manager** | minimum stop distance in ATR, gap-risk budget, drawdown governor 0154, exposure share by p95 drawdown | **IN PROGRESS** (degenerate-stop guard live; stop forensics measured 2026-12: no stop or entry feature separates the book's stops from a random-entry placebo) | [#209](https://github.com/kreeshpatel/nifty-satvik/pull/209), [#210](https://github.com/kreeshpatel/nifty-satvik/pull/210); stop forensics `diagnostics/research/2026-12_stop_forensics.md` (this PR) |
| 7 | **Execution** | buy-zone orders, pre-trade surveillance / T2T / price-limit checks, broker API with fill capture, slippage tracking | **IN PROGRESS** (pre-trade refusals live from 2026-12-07) | pre-trade census [#236](https://github.com/kreeshpatel/nifty-satvik/pull/236); refusals GSM / LT-ASM ≥ II / BE-BZ / upper-limit lock, fail-open AMBER (prod-override, this PR) |
| 8 | **Accounting & tax** | lot-level tax, statutory charges, trade-accounting standard, after-tax NAV | **IN PROGRESS** | tax lot engine [#212](https://github.com/kreeshpatel/nifty-satvik/pull/212); trade-accounting standard and ₹10L book [#229](https://github.com/kreeshpatel/nifty-satvik/pull/229); issued-calls record [#222](https://github.com/kreeshpatel/nifty-satvik/pull/222), [#232](https://github.com/kreeshpatel/nifty-satvik/pull/232) |
| 9 | **Monitoring** | cloud scheduling, no laptop dependency, scan health | **IN PROGRESS** (scan health exists; some scheduled checks still run on the laptop) | committed-output check [#223](https://github.com/kreeshpatel/nifty-satvik/pull/223); stop-record health line [#216](https://github.com/kreeshpatel/nifty-satvik/pull/216) |
| 10 | **Governance** | owner approval enforced by branch protection / CODEOWNERS, one orchestrating session, zero tolerated red tests | **IN PROGRESS** — main has **no required status checks** because the ruleset cannot exempt GitHub Actions (personal repo, API 422) and the cron workflows commit to main; **force-push and deletion are blocked** (ruleset 21766360) | live-change go-ahead rule [#228](https://github.com/kreeshpatel/nifty-satvik/pull/228) |
| 11 | **Member product & compliance** | the SEBI Research Analyst question with a lawyer before any paid calls | **TODO** (owner) | Research and portfolio pages [#229](https://github.com/kreeshpatel/nifty-satvik/pull/229), [#232](https://github.com/kreeshpatel/nifty-satvik/pull/232) |

---

## Build track — the complete model, one component at a time (owner, 2026-12-03)

Each component runs in SHADOW first and earns a 26-week shadow record before any capital decision. No live behaviour
changes without the owner's named go-ahead.

| # | component | status | PRs / notes |
|---|---|---|---|
| 1 | **Sizing engine (SYS-04)**: hybrid-R unit, 1% risk budget, 20% notional, 2% liquidity, 6% heat; gap stress report-only | **SHADOW, live from merge.** **SYS-04 L4 26-week shadow clock started 2026-12-03** (merge of #261); first scan carrying the fields 2026-12-05; earliest L4 read 2027-06-02 | `nq/risk/sizing.py`; owner-only `standalone_size_*` (per call, heat OFF) and `book_size_fills` (Rs 10L book, heat ON against its actual open positions); gap stress on the stock's recorded price band, 20% fallback flagged; `diagnostics/research/2026-12_sizing_shadow.md` |
| 2 | **Daily end-of-day risk scan (IDEA-28)**: report-only; per-position P&L, hybrid R, excess vs Midcap 150, stop distance; book heat, largest name and cluster; RED/AMBER/GREEN flags; one GitHub issue on RED | **LIVE (report-only)**: #262 merged 2026-12-03 (9163123); first Actions run 2026-12-03 RED (APLAPOLLO; book heat 8.10%), issue #263 opened. **From Actions, NSE board meetings and the CA API are unreachable** (results calendar and corporate actions data-missing on every row); bhavcopy and the surveillance record are reachable | `scripts/eod_risk_scan.py`; `.github/workflows/cron-eod-risk-scan.yml`, chained to cron-surveillance (19:00 IST) with a 19:45 IST backstop; exchange bhavcopy marks primary, vendor a flagged fallback; data-missing once per source at book level; `results/daily_risk_scan.json`; owner page "Risk scan" tab via `/api/admin/risk-scan`; feed swap to the NSE archive host (PR-zip bm/bc, TRI on niftyindices `/BackPage/`) [#266](https://github.com/kreeshpatel/nifty-satvik/pull/266) MERGED 2026-12-04 (9d186e4); two-source CA hold release [#274](https://github.com/kreeshpatel/nifty-satvik/pull/274): original and revised rules both FAIL 0-wrong (the bc file misses some splits/bonuses); not merged, no live switch; confirm-or-exit rule (A, shadow line on the owner page, branch feat/ca-confirm-or-exit): FAILS 0-crashes-held, 39 (11 in Nifty 500), all An-only confirmations, vs www 1,004; the owner keeps the www rule (2026-12-04); Fly fetcher for the www.nseindia.com APIs [#269](https://github.com/kreeshpatel/nifty-satvik/pull/269) IN REVIEW, [unverified] |
| 3 | **Core allocator paper book, PROVISIONAL (design D1)**: 20% Midcap150 Momentum 50 (150738) + 20% Midcap 150 (147622) + 60% arbitrage (119771), Rs 10L paper; annual or 35-45% drift rebalance; FIFO per-lot tax | **MERGED, PAPER** ([#264](https://github.com/kreeshpatel/nifty-satvik/pull/264), 29552a8, 2026-12-04 UTC; AMFI cross-check of mfapi NAVs, >0.01% → AMFI and flagged). Book starts at the first NAV after its first Actions run (first scheduled run 2026-12-04 19:30 IST) | `scripts/core_paper_book.py`; second job of `cron-eod-risk-scan`; `results/core_paper_book.json`; owner page "Core book" tab via `/api/admin/core-book`; `diagnostics/research/2026-12_core_paper_book.md` |
| 4 | Formula library + point-in-time store | **MERGED stage 1** ([#268](https://github.com/kreeshpatel/nifty-satvik/pull/268), d50545b, 2026-12-04; library only, no live switch). `library.beta` is the beta standard (owner 2026-12-04); beta126 consumers listed in `diagnostics/research/2026-12_usage_lists/`, not yet switched | `nq/formulas/library.py`; parity vs every existing implementation `diagnostics/research/2026-12_formula_parity.md`; [#268](https://github.com/kreeshpatel/nifty-satvik/pull/268) |
| 5 | Pre-trade grade in shadow | TODO | |
| 6 | 0153 L1 harness | TODO | waits for the 0153 signature (RP-23). Price basis fixed (owner 2026-12-04): split/bonus-adjusted exchange prices, not dividend-adjusted, dividends as cash (CLAUDE.md; register row 28). Swing rule = live code (`forward/specs/swing_live.md`); 0001 rule `forward/specs/0001.md` (#271 merged 636ef51); CA factor record corrected in [#272](https://github.com/kreeshpatel/nifty-satvik/pull/272) (MERGED 2026-12-04, 9407cbe; record-date guard, 4 demergers) |

## P0 — now

| item | owner of the action | status | PRs / notes |
|---|---|---|---|
| SEBI Research Analyst question to a lawyer | owner | **TODO** | needed before any paid calls (system 11) |
| Branch protection + CODEOWNERS on live paths | owner (repo settings) + Claude | **IN PROGRESS** | 2026-12-02: no force-push / no deletion on main (ruleset 21766360, active); "Allow GitHub Actions to create PRs" ON. Required status checks NOT applied: a personal repo cannot exempt GitHub Actions from a ruleset (API 422), so the five cron workflows that commit to main would be blocked. Options in *Branch-protection settings* below |
| Fix the 3 failing `test_scheduler_health` tests | Claude | **DONE** (not reproduced) | 2026-11-30: `tests/test_scheduler_health.py` + `_runlog.py` 20/20 pass on main, on `data/membership-rebuild` and on #225; both pin `now_utc` (2026-07-30) and inject `fetch`. CI `pytest -v` has no deselect or known-failures list, and main CI is green. The one locally red test was `test_skills_mirror` (stale gitignored `.claude/skills` mirror), fixed by `python scripts/register_skills.py` |
| Confirm pre-trade checks refuse ASM/GSM, trade-to-trade and price-limit-locked names | Claude | **DONE (report)**; refusals **DONE** (owner-approved live change 2026-12-02, effective 2026-12-07) | none of (i) ASM/GSM, (ii) T2T/BE, (iii) upper-limit lock is checked before entry; (iv) a CA hold only exists on a held name. Census of the 39 call-record fills 2026-07-27..11-23: 0 ASM, 0 T2T, 0 locked (3 touched the upper band, none locked), GSM unmeasured, 0 CA holds at entry. `pipelines/diagnostics/pretrade_checks_census.py` |
| Move scheduled checks off the laptop | Claude + owner | **IN PROGRESS** | TECHM confirm in Actions ([#236](https://github.com/kreeshpatel/nifty-satvik/pull/236)); daily surveillance feed in Actions ([#238](https://github.com/kreeshpatel/nifty-satvik/pull/238)); Fly deploy + Monday research scout workflows in [#239](https://github.com/kreeshpatel/nifty-satvik/pull/239) (open; deploy needs the owner's FLY_API_TOKEN secret) |

### Branch-protection settings (written 2026-11-30, not applied)

Target, on `main` (Settings → Branches, or a ruleset):
- Require a pull request before merging; require review from Code Owners (`.github/CODEOWNERS`); dismiss stale approvals.
- Required status checks: `Tests (Python 3.12, Ubuntu)` and `Backend tests (Python 3.12, Ubuntu)`; require branches up to date.
- Block force pushes and deletion.

Status 2026-12-02 (owner decision 3: required checks, no force-push, no deletion, Actions may push, no review):
- Applied: no force-push and no deletion (ruleset `main: no force-push, no deletion`, active).
- Applied: Settings → Actions → General → "Allow GitHub Actions to create and approve pull requests" ON.
- NOT applied: required status checks. Creating the ruleset with the GitHub Actions app as a bypass actor returns
  HTTP 422 "Actor GitHub Actions integration must be part of the ruleset source or owner organization": on a personal
  repository the GITHUB_TOKEN cannot be exempted, so the scheduled commits to main (scanner, monitor, forward wall,
  intraday scan, judge, surveillance) would be rejected and the Saturday book would stop publishing.
- Ways to get both: (a) move the repository into a free GitHub organization (then the Actions app can be a bypass
  actor); (b) give the cron workflows a deploy key with write access and add that deploy key as the bypass actor;
  (c) have the crons push to a `results` branch instead of main. Each is an owner choice.

## P1 — before January

| item | status | PRs / notes |
|---|---|---|
| PIT Nifty 500 membership rebuild 2017-01..present (System 1) | **IN PROGRESS** (rebuilt file merged as data only [#237](https://github.com/kreeshpatel/nifty-satvik/pull/237); no engine or study switched — owner decision) | 500–501 members every month-end; 2017–18 member-months changed 2,203; 2016–18 exchange backfill, CA-adjusted, [#240](https://github.com/kreeshpatel/nifty-satvik/pull/240) (open): coverage 91.7% → 99.8%, 2017 crash base rate 5.77% rebuilt vs 5.99% current |
| Exchange prices as the primary source (own plan; live-behaviour decision) | **TODO** | bhavcopy feed in [#225](https://github.com/kreeshpatel/nifty-satvik/pull/225); vendor vs exchange: only TECHM was > 1% off in 2026-11-17..27 |
| Corporate-action engine: 4 clean shadow weeks | **IN PROGRESS** | [#225](https://github.com/kreeshpatel/nifty-satvik/pull/225) merged in SHADOW mode 2026-11-30 (replay recall 99.64%, 0 false auto-applies; PROVISIONAL off); shadow week 1 = the 2026-12-05 scan, auto only on the owner's word at the January review; GENUINE_MOVE release live [#226](https://github.com/kreeshpatel/nifty-satvik/pull/226) + [#227](https://github.com/kreeshpatel/nifty-satvik/pull/227); TECHM 1:1 bonus confirmed and restated [#235](https://github.com/kreeshpatel/nifty-satvik/pull/235) |
| Sizing-gap measurement: risk-based vs fixed ₹2L on existing books, incl. finding 0131's trade-off | **DONE (measurement)** | `diagnostics/research/2026-12_sizing_cluster.md`: at matched average risk under the 20% notional cap, hybrid-R sizing is today's sizing (uncapped identical; capped ΔSharpe −0.008 without the cluster cap); sizing run 2 (fixed 1.0–1.5% budget, `2026-12_index_sleeve.md`): +0.22 Sharpe at equal p95 at 1.0% (non-monotone; January decision); inputs [#211](https://github.com/kreeshpatel/nifty-satvik/pull/211), [#231](https://github.com/kreeshpatel/nifty-satvik/pull/231) |
| After-tax by design (RP-04, SYS-08) | **DONE (measurement), merged as research record ([#250](https://github.com/kreeshpatel/nifty-satvik/pull/250))** | `diagnostics/research/2026-12_rp04_after_tax.md` (+ addendum): 2017–26 after tax D1 fund core 11.94% (p95 24.7 on 2006–26: meets −25%, 2008 replay −35%), D2 10.71%, D3 0001 17.84%; D4 swing 2019–24 18.28%; at D1's risk 0001 −2.1pp [−5.0, +0.8], swing −5.6pp [−11.1, −1.0]; no tax lever ≥ 0.5pp/yr with reliable value (decision H) |
| Card prints the engine fill band (owner 2026-12-03) | **WITHDRAWN (owner, 2026-12-03)**; [#251](https://github.com/kreeshpatel/nifty-satvik/pull/251) closed unmerged | the 2026-11-30 card rule stands: the signal-week band low can sit below the stop (J&K Bank 145.25 < 149.75); fill-vs-stop measurement follows |
| RP-09 repo inventory, stage 1 (report only) | **DONE (report only), [#252](https://github.com/kreeshpatel/nifty-satvik/pull/252)**; no stage-2 move or delete before lead-quant review and owner sign-off at the January review | 727 Python files: 147 live, 108 library, 196 test, 208 reproduction, 68 orphan candidates; report-only CI job |
| Post-trade grade of closed issued calls (RP-06, SYS-12) | **DONE (record), merged ([#249](https://github.com/kreeshpatel/nifty-satvik/pull/249))** | `diagnostics/research/2026-12_rp06_post_trade.md`: 20/22 good process, bad outcome; avg score 4.45; loss 70% market, 42% gap, stock ≈ 0; card zone vs record band inconsistency queued |
| Index-sleeve frontier, weekly scale (RP-02 / 02b / 02c) | **DONE — line closed (owner, 2026-12-02)**; PRs [#246](https://github.com/kreeshpatel/nifty-satvik/pull/246), [#247](https://github.com/kreeshpatel/nifty-satvik/pull/247); recommendations E–G in `forward/drafts/2027-01/decisions.md` | `diagnostics/research/2026-12_rp02b_weekly.md`, `2026-12_rp02c_blocks.md`. Frontier at −25% weekly p95: 12.0% (block 8), 11.65% (block 26), 10.7% (block 52); outer-bootstrap ±7pp; Momentum 50 leads Midcap 150 unless its back-test is haircut ≥ 3.65 pp/yr (live gap −6.0 over 4.3y); 480 configurations; January weights to be pre-registered |
| Cluster-concentration measurement with the PIT peer clusters | **DONE (measurement)** | `diagnostics/research/2026-12_sizing_cluster.md`: no backtest concentration penalty; ₹10L book never ≥ 3 per cluster; cap bounds non-monotone (1: +0.21, 2: −0.15, 3: +0.03 Sharpe); clusters from [#218](https://github.com/kreeshpatel/nifty-satvik/pull/218) |
| Stop-loss forensics: why stops happen, live tally, stopped vs winners vs N2 placebo (System 6, System 3 inputs) | **DONE (measurement)** | `diagnostics/research/2026-12_stop_forensics.md`; 0 of 15 features a candidate; live: market 16 · gap 9 · stock 5 · noise 3 of 33; blind replica agrees |
| January review pack: one plain-English dossier for the owner (2026-12-03) | **DONE (docs)**, this PR | `forward/drafts/2027-01/review_dossier.md`: page-1 summary in 10 points, then 13 decisions, each with options, evidence and what to write; RP-20..RP-25 not defined anywhere in the repo, owner to supply |
| Hybrid R as the primary measure on the Research page and in issued_calls.json (owner 2026-12-03) | **IN REVIEW**, [#257](https://github.com/kreeshpatel/nifty-satvik/pull/257), not merged: owner approves | display only; rows byte-identical except 5 new fields; headline closed −1.471R designed → −1.053R hybrid, all −0.475R → −0.292R |
| Hybrid R reconciliation: designed / hybrid, gross / net, closed / open / all (owner 2026-12-03) | **IN REVIEW**, PR on `docs/rp-definitions`, not merged | `diagnostics/research/2026-12_hybrid_reconciliation/`; on the Research page from the next scan; RP-06 −0.351 = designed-gross basis, #257 headline −0.32 = net basis over 27 calls |
| RP-20..RP-26 definitions and January decision list (owner 2026-12-03) | **IN REVIEW**, same PR | `forward/ID_GLOSSARY.md`; review pack now 13 decisions incl. one stop rule everywhere |
| Card/record stop vs engine stop over the whole book (measurement) | **DONE (measurement), [#259](https://github.com/kreeshpatel/nifty-satvik/pull/259)**, not merged | 2017-24 card better, 2019-24 engine better; 20-path ensemble inside path noise; blind replica matches |
| TRI feed, holiday calendar 2027, dividends automated | **IN PROGRESS** | holiday calendar: NSE had not published 2027 on 2026-11-28; scan health goes AMBER from 2026-12-01 |

## P2 — January to March (pre-registered)

| item | status | PRs / notes |
|---|---|---|
| Company engine L1, L5, L2/L3, L4 | **BLOCKED** (pre-registration 0153 awaits the owner's signature at the January review) | [#218](https://github.com/kreeshpatel/nifty-satvik/pull/218), [#221](https://github.com/kreeshpatel/nifty-satvik/pull/221) |
| Sizing engine and drawdown governor as trials | **TODO** | |
| Fill-band and minimum-stop questions | **IN PROGRESS**: fill-vs-stop measured; guard PR [#253](https://github.com/kreeshpatel/nifty-satvik/pull/253) open, owner go-ahead required (live tightening) | `diagnostics/research/2026-12_fill_vs_stop.md`: live 0 of 39 fills at or below the card stop, 17 below the card entry; backtest 4 of 655 at or below the stop (2020–21 crash gaps); fills below the card entry have a median of −0.63R vs +0.39R inside the zone; the capped-book guard effect is path noise (+2.6 / −11.4pp CAGR by window); the minimum-stop question is still TODO. Stop-definition record (`2026-12_stop_definition.md`): live, card and engine stops are equal on 35 of 39 calls and 0 exits differ (cut at the exit date); backtest, the stops differ on 247 of 651 fills and 39–43 of 655 initial-stop exits would differ. Card/record stop definition is a January decision |
| Statutory charges into the engine | **TODO** | |

## P3 — before real money

| item | status | PRs / notes |
|---|---|---|
| Broker integration with fill capture | **TODO** | system 7 |
| 26 weeks of paper on the final design | **TODO** | |
| After-tax comparison vs 60/40 at a quarterly review | **IN PROGRESS** (the 60/40 forward record has run since 2026-11-27) | [#219](https://github.com/kreeshpatel/nifty-satvik/pull/219), [#221](https://github.com/kreeshpatel/nifty-satvik/pull/221) |
