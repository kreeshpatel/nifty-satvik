# nifty-satvik — Research plan (living)

*Created 2026-12-02 from the deep-research report "Strategy Diagnosis: Momentum and Quality Index Sleeves Under a 25% Drawdown Cap". Companions: `claude/mind-map.md` (structure, ids), `claude/record.md` (dated decisions, PR ledger).*

## How to use this file
- Every task has a stable id `RP-xx`. Never renumber; mark `dropped` instead of deleting.
- Status: **TODO** · **IN PROGRESS** · **DONE** · **BLOCKED** · **DROPPED** · **JAN** (decision at January review).
- Evidence grades: **[strong]** · **[mixed]** · **[weak]** · **[untested]**. Tag **(US)** when the evidence is not Indian.
- Hard rules still apply: research freeze to 2027-01-01 (engineering and measurement only), no live change without the owner's explicit go-ahead, no trial without pre-registration, counts screens 25 · sealed opens 4 · n_trials 3.
- Update protocol: change only the rows affected, add a line to the change log at the bottom, and mirror decisions in `claude/record.md`.

---

## 1. Diagnosis — problem → root cause → fix

| # | Measured problem (repo) | Root cause (literature) | Fix | Grade | Task |
|---|---|---|---|---|---|
| D1 | No proven edge (swing entries ~random p 0.09/0.13; 0001 alpha +1.49%/yr t 0.44; blend lost 28/28 windows) | Backtests overstate: anomalies lose ~26% out of sample and ~58% after publication (McLean–Pontiff 2016); with 141 trials the best backtest is selected for luck (Deflated Sharpe, Bailey–López de Prado 2014) | Deflate every Sharpe for all trials, require t > 3, haircut backtest alpha ~50%, prefer factors already replicated in India | [strong] | RP-01, RP-10 |
| D2 | Everything is momentum (books 0.59–0.85 corr to TRI) | Swing and in-house momentum load on the same factor; momentum index vs Midcap 150 calendar-year corr 0.90–0.98 | Own momentum via the index fund; add factors with independent Indian evidence (quality, low beta); expect only partial diversification | [strong] diagnosis, [mixed] benefit size | RP-02, RP-03 |
| D3 | Friction > edge (tax ~4.5pp + costs ~3pp) | High turnover, STCG 20%, small edge | Fund wrappers (internal churn not taxed to the investor), hold > 12 months, annual rebalance, use the ₹1.25L LTCG exemption, harvest losses before 31 March | [strong] (mechanical) | RP-04, OWN |
| D4 | Stop overshoot (avg loss −1.45R vs −1R) | Weekly-close stops on gappy midcaps; stops only add value when returns trend, under a random walk they lower expected return (Kaminski–Lo 2014) | Budget expected loss at the realised 1.45R, floor stop distance with ATR (hybrid R), cap portfolio heat | [mixed] | RP-05 |
| D5 | Fixed ₹2L notional, rupee risk varies ~7x | Sizing ignores volatility / stop distance | Risk-based sizing on hybrid R inside any discretionary sleeve | [mixed–strong] | RP-05, RP-06 |
| D6 | Small, path-dependent samples (38 calls; Sharpe 1.03–1.70 by start date) | 38 trades cannot separate skill from luck | Minimum track-record length, block bootstrap, judge factors not individual trades | [strong] | RP-10 |
| D7 | Data (vendor errors, pre-2019 survivorship, XBRL only from 2018) | Survivorship and vendor errors inflate backtests | Use published index TRI series and IIMA survivorship-corrected factor data for factor-level decisions | [strong] | RP-07 |

---

## 2. Target design (PROPOSED — nothing adopted; January review decides)

| Sleeve | Implementation | Indicative weight | Evidence | Role |
|---|---|---|---|---|
| A. Momentum | Nifty Midcap150 Momentum 50 index fund | 20–25% | [strong] premium in India; TRI 22.37% CAGR since 2005 base, but −72.5% max DD (2008–09); index launched Aug 2022, earlier data is back-test | The benchmark exposure itself |
| B. Quality / low-vol | Midcap150 Quality 50 (or a low-vol / quality-low-vol) index fund; in-house quality + low-vol + veto version on paper only | 15–25% | [strong] quality (IIMA QMJ alpha 0.92%/month, long-only 0.69%/month, passes HLZ t > 3, low churn); [mixed] low-vol/BAB; Quality 50 still fell ~−58% in 2008 and its 5-yr TRI CAGR is only 7.29% | Diversifier and drawdown softener |
| Ballast | Arbitrage fund (same as the 60/40 baseline) | 50–65% | Mechanical | Sets total equity exposure to meet the DD cap |
| C. Information engine | 0153 company engine + insider/pledge signals | **0% live**; paper only; ≤10% if it ever passes | [weak–mixed]; repo F0128 already found PEAD momentum-entangled and absent in liquid names | Only possible source of true alpha, highest overfitting risk |

**Vetoes for every sleeve (exclusions, not alpha):** GSM/ASM names (NSE study: GSM entry −3 to −5% vs controls) [strong-ish]; rising promoter pledge or invocation, post-2016 [mixed].

**Correction to the report (Claude, 2026-12-02):** the report says ~45% equity "is at the edge of −25%". Its own arithmetic (25% × −72.5% + 20% × −58.5% ≈ −30%, ballast flat) shows a 2008-style coincident crash would **break** the cap at 45%. Our mission uses the **p95 block-bootstrap** drawdown, not the worst historical crash, and the repo's 60/40 already measured p95 DD 24.2% at 60% equity. So the weights must come from our own bootstrap (RP-02), reported both ways: p95 bootstrap and 2008 replay.

**Expected outcome (report's projection, not a measurement):** ~13–17% after tax, p95 DD ~−22% to −28%. This beats the ~15% 60/40 baseline only by a slim, uncertain margin. **35% CAGR is incompatible with the −25% cap** at these index drawdowns.

---

## 3. What changed versus our earlier brainstorm (mind map)

| Earlier idea | Research verdict | Change |
|---|---|---|
| STRAT-A own the momentum fund | Supported [strong] | Keep |
| STRAT-B in-house quality + low-vol sleeve | Supported, but default to the **index fund**; in-house only as paper challenger | Changed: index fund first |
| STRAT-C information engine as a live sleeve | [weak–mixed]; SUE + insider buying may double-count (insider purchases pre-empt the news, Brochet–Lee–Srinivasan 2017); signals live in small illiquid names | Changed: paper only, ≤10% if it passes |
| IDEA-19 crash-state momentum scaling | In-sample gains mostly fail out of sample net of costs (Cederburg et al. 2020; DeMiguel et al. 2024); redeeming fund units triggers 20% STCG | Changed: use only to direct new cash and the annual rebalance |
| ERC / inverse-vol sleeve weighting | Sleeves ~0.8 correlated, benefit small, adds estimation error | Changed: fixed pre-stated weights, annual rebalance |
| IDEA-27 trade grader | No evidence it adds return | Changed: hygiene only, ≤10 min/week |
| IDEA-26 hybrid R, SYS-04 sizing | Sensible, practitioner evidence only [weak]; makes risk measurable, creates no alpha | Keep for any discretionary book |
| Weekly pullback swing | Entries random; fits Kaminski–Lo | Recommend drop (owner decision at January) |
| IDEA-15/17 option skew, pledge veto | Pledge as exclusion supported post-2016 [mixed]; skew US-only | Keep pledge veto; skew stays a research question |

---

## 4. To-do backlog

### Now — allowed under the freeze (engineering / measurement, 0 trials)
| id | Task | Why | Done when | Status |
|---|---|---|---|---|
| RP-01 | Re-score every past and planned candidate on Deflated Sharpe with the full trial count (141 + current), t > 3 rule and a 50% decay haircut; one table | D1: makes "is there any edge" a single honest number | Table in repo with method and artifact list | DONE (#246; mind map ST-19) |
| RP-02 | Block-bootstrap (long blocks, 156-week horizon) the p95 drawdown and after-tax CAGR of A/B/arbitrage mixes on monthly TRI from 2005 (Momentum 50, Quality 50, Low Vol 50, Quality-Low-Vol, Midcap 150), grid of equity share **30–100%** and A:B split; also a 2008 and 2020 replay. Report the best after-tax CAGR reachable at each drawdown cap **−25%, −35%, −50%** (owner asked 2026-12-02 about accepting −50%) | Sets the weights and prices the drawdown cap; **the single most important open question** | Grid table + a 'return bought per extra point of drawdown' table at the three caps | DONE (#246 monthly; #247 weekly RP-02b/c, ST-22) |
| RP-03 | Rolling 36-month correlation of Momentum 50 vs Quality 50 vs Low Vol TRIs, with drawdown-period correlation (2008, 2018, 2020, 2024–26) | Checks how much diversification B really gives | Chart + table | DONE (#246, #247; ST-18) |
| RP-04 | After-tax model of each design: fund wrapper vs in-house book, holding > 12 months, annual rebalance, ₹1.25L LTCG reset, March loss harvesting | D3: quantifies the tax advantage of funds | Waterfall per design | DONE (#250, corrected tax engine + addendum; ST-23) |
| RP-05 | Hybrid R + sizing tests L1–L4 (SYS-04) on the existing books; expected loss budgeted at realised 1.45R; portfolio heat cap | D4/D5 for any discretionary book that survives | SYS-04 test plan passed, report | IN PROGRESS (L3 replay runs 1-2 done #244, #246; L4 shadow clock from 2026-12-03, #261; earliest read 2027-06-02) |
| RP-06 | Post-trade grade of the 38 closed calls (process vs outcome, luck vs skill) | D6: honest read of the call record | Table + 2×2 | DONE (#249; ST-24) |
| RP-07 | Build a factor-level data set: index TRI series (niftyindices), IIMA survivorship-corrected factor returns; PIT store per IDEA-12 | D7 | Data in store with source + fetch date | TODO (feed probes #265, #267: niftyindices TRI reachable; no factor data store built yet) |
| RP-09 | Repo clean-up stage 1 (see `claude/system-blueprint.md` §4): inventory every Python file into live / library / test / reproduction / archive; add a report-only CI orphan check; `git mv` pure reproduction scripts beside their findings or into `archive/`; no live path moves; tests and goldens unchanged | Clean system instead of ~360 orphan scripts beside live code | Inventory table + orphan check in CI (report-only) + green tests | IN PROGRESS (inventory + report-only orphan CI job done, #252; the git mv moves wait for January sign-off) |
| RP-08 | Tracking-error check of candidate index funds (Momentum 50, Quality 50, low-vol) — expense ratio, tracking error, AUM | A/B implementation | Fund comparison table | DONE (#246, #247; ST-21) |

### January review — owner decisions
| id | Decision | Recommendation | Status |
|---|---|---|---|
| RP-20 | Adopt A + B index sleeves with arbitrage ballast, weights from RP-02 | Yes, if RP-02 meets p95 ≤ 25% and beats 60/40 after tax | JAN |
| RP-21 | Drop the weekly pullback swing system (keep code and record) | Drop | JAN |
| RP-22 | In-house momentum (0001) and blend → paper challengers only | Yes | JAN |
| RP-23 | Sleeve C stays paper; sign 0153 with the kill test in §5 | Yes | JAN |
| RP-24 | Lower the aspiration from 35% CAGR to the mission's after-tax beat of the index / 60/40 | Yes | JAN |
| RP-25 | GSM/ASM and pledge-rise vetoes on every sleeve | Yes (already live for GSM/ASM entries) | JAN |
| RP-26 | Drawdown cap: keep −25% or move to −35% / −50% (owner raised −50% with a 40–50%/yr aim, 2026-12-02) | Decide from RP-02's table. Claude's view: −50% buys roughly the momentum index's own return (~22% pre-tax since 2005, before decay), not 40–50%; the index itself fell −72.5% in 2008–09, so even a 100% equity book can breach −50%. A higher cap changes the mission in CLAUDE.md and the 60/40 fallback test | JAN |

### P2 research (pre-registered, after January)
| id | Task | Status |
|---|---|---|
| RP-30 | In-house quality + low-vol + veto challenger vs the Quality 50 index fund (24-month paper) | TODO |
| RP-31 | Pledge-rise + GSM exclusion on the Quality 50 universe, survivorship-clean, post-2016 | TODO |
| RP-32 | Insider purchases × size × liquidity on PIT data from 2015: any effect in names with ₹5 cr+ daily turnover? | TODO |
| RP-33 | Nifty 50 / Midcap 150 **exclusion** rebound (+4–7% at 60–240 days in Nifty 50 studies) tested on midcaps with LTCG-aware holding | TODO |
| RP-34 | 0153 company engine L1/L5 under the §5 kill test | TODO |
| RP-36 | **Model weighting by market and by stock (owner idea 2026-12-02), safe version only.** (a) Sleeve weights fixed and pre-stated, rebalanced yearly; market conditions may tilt only NEW cash, within ±10pp of the fixed weight, by one pre-registered rule (no regime switching: KILL-09). (b) Per-stock model choice is NOT allowed. Measure model fit by stock GROUP (sector cluster, size, liquidity, volatility bucket) with ≥ 100 trades per cell, shrink each group's grade toward the all-stock average (partial pooling), and accept a group-specific choice only if it beats the equal-weight average of models out of sample and passes a placebo (shuffled stock labels). Default answer = equal-weight average of the surviving models | TODO |
| RP-35 | **Hybrid investor sleeve (owner idea 2026-12-02): quality at a discount, 12-month+ hold.** Screen = quality composite (profitability, payout, low debt, low accruals, Piotroski F-score) + discount (earnings / free-cash-flow yield vs the stock's own history and sector) + improving fundamentals (L1 earnings trend, quality *increases*) + vetoes (GSM/ASM, pledge rise, hype/lottery names in hot markets). Minimum hold 12 months + 1 day (LTCG 12.5% not STCG 20%) unless the thesis breaks on information (IDEA-02). Benchmark: Nifty500 Multifactor MQVLv 50 / Alpha-Quality-Value-Low-Vol 30 / Midcap150 Quality 50 index; if an index fund already does it, prefer the fund. Kill: 24-month paper after tax must beat the best of those indices with p95 DD no worse. Not a repeat of F0007 (value/quality IC inside momentum trades at 63 days); a standalone 12-month question | TODO |
| RP-37 | Stop floor (trade review 2026-12-25): stop = max(card stop, 1.0x weekly ATR13), size by 1% hybrid-R budget; live 30 of 49 stops inside 1 ATR, 11 fast stop-outs lost Rs 1.72L; permutation p ~0.29, not proven; check backtest, pre-register in January. | DONE (no-go) 2026-12-25: tight stops stop out faster but no proven extra loss; a stop-out costs ~1.3R hybrid (`diagnostics/research/2026-12_rp37_stop_floor/RESULTS.md`). Draft 0155 unsigned, revived only if the swing book is kept (RP-21) |

### Owner actions
| id | Action | Status |
|---|---|---|
| RP-40 | CA: confirm MF rebalancing is not taxable to the investor, LTCG-reset practice, loss harvesting and any anti-avoidance view (no explicit wash-sale rule per retail sources) — merge with OWN-02 | TODO |
| RP-41 | SEBI Research Analyst question (OWN-01) before any paid calls | TODO |

---

## 5. Pre-stated kill tests
- **A (momentum fund):** no alpha test (it is the benchmark). Switch fund if tracking error > 1%/yr.
- **B index:** if rolling 3-year return trails the Midcap 150 TRI by > 5%/yr **and** downside capture > 90%, move to a low-vol index alternative.
- **B in-house challenger:** after 24 months, killed if after-tax net return is below the Quality 50 index fund or its p95 DD is worse.
- **C information engine:** live only if deflated Sharpe > 0 at 95% across all variants tried, t > 3, and a 12-month paper record beating the Momentum 50 TRI after modelled 20% STCG and 0.5% round-trip costs; otherwise dropped permanently.
- **Strategy-family rule:** reject any family with PBO > ~35% on its parameter grid.
- **Model-weighting rule (RP-36):** any estimated weighting or per-group model choice must beat the simple equal-weight average out of sample, after costs and tax, and survive the shuffled-label placebo; otherwise equal weight stands.
- **Do not build:** "best model for each stock" chosen from that stock's own history (too few trades per stock; models × stocks comparisons make a fluke winner almost certain).

---

## 6. Open research questions (keep researching)
1. Exact equity share and A:B split for p95 DD ≤ 25% (RP-02).
2. Momentum–quality correlation inside crashes (RP-03).
3. Does any India-specific edge survive costs: F&O ban, bulk/block deals, delivery %, SIP flow seasonality, buybacks? All **[untested]** after costs in Indian literature.
4. Is there a quality signal that beats the Quality 50 index (e.g. "quality increases" rather than levels, per Investment Analysts Journal 2021)?
5. Does option IV skew predict crashes in Indian F&O stocks (only US evidence so far)?
6. Index-exclusion rebound in midcaps (RP-33).
7. Do 'upcoming developments' (capex, orders, capacity) carry drift after announcement in midcaps, or are they priced at once as the repo found for tender awards (KILL-15)? Indian capex studies show only an announcement-day reaction for large projects.

---

## 7. Evidence register (key sources)
| Topic | Source | Grade |
|---|---|---|
| Post-publication decay | McLean & Pontiff, J. Finance 2016; Chen & Zimmermann 2022 | [strong] (US / global) |
| Overfitting | Bailey & López de Prado, Deflated Sharpe 2014; Bailey, Borwein, López de Prado & Zhu, PBO | [strong] |
| Replication | Jensen, Kelly & Pedersen, J. Finance 2023 (EM replication lower due to short samples) | [strong] (global) |
| Indian factors, survivorship-corrected | Agarwalla, Jacob & Varma, IIMA (SSRN 2334482) | [strong] India |
| Quality in India | Jacob, Pradeep & Varma, IIMA WP 2022-11-01 | [strong] India |
| Quality counter-evidence | Investment Analysts Journal 50(3) 2021; S&P DJI Indian factor premia | [mixed] India |
| Low vol / BAB India | Joshipura & Joshipura 2016; Agarwalla et al. BAB; Pacific-Basin FJ 2022 ("mild for India") | [mixed] India |
| Momentum index | niftyindices factsheets (30 Nov 2026), Science of Momentum whitepaper (Apr 2026) | [strong] data; pre-2022 back-test |
| Vol-managed portfolios | Barroso & Santa-Clara 2015; Daniel & Moskowitz 2016; Cederburg et al. JFE 2020; DeMiguel et al. JF 2024; Singh et al. 2022 (India) | [mixed] |
| Stops | Kaminski & Lo, J. Financial Markets 2014 | [strong] theory, [mixed] empirics |
| Tax efficiency of styles | Israel & Moskowitz, AQR 2012 | [mixed] (US) |
| Pledging | Chauhan, Mishra & Spahr, FM 2021; Kalia 2024; Shruti, Ghosh & Thenmozhi (SSRN 5592738) | [mixed] India |
| Surveillance | Aggarwal, Bhatia & Zaveri, NSE white paper | [strong-ish] India |
| Insider trading | Brochet, Lee & Srinivasan 2017; Krishnan & Rangan 2015; Aziz 2026 | [mixed] India |
| PEAD India | Theoretical Economics Letters 2018; Gupta & Dhusia; repo F0128 (binding) | [mixed] |
| Index inclusion | Chhatwani (Nifty 50, 2000–2016) | [mixed] India |

Secondary / vendor numbers (GitHub recomputations, fund-house decks, vendor blogs) are indicative only and must be re-derived from niftyindices TRI data before use (RP-07).

---

## Change log
- 2026-12-26 — January decision pack written (`forward/owner/january-2027-review.md`); RP rows unchanged and still JAN.
- 2026-12-25 — Owner: RP-37 to DONE (no-go). 0155 stays an unsigned draft, off the January signing list unless the swing book is kept (RP-21); if revived: cap at 10%, 4 test runs (counter 3→7), sealed open only after a pass. Use 1.3R per stop-out in future sizing budgets.
- 2026-12-25 — RP-37 status to IN PROGRESS: trade review measured; draft pre-registration 0155 (unsigned) for January.
- 2026-12-25 — Owner: RP-37 (stop floor, from the 2026-12-25 trade review) added as TODO, worded as the owner gave it. No other row changed.
- 2026-12-17 — Status column brought up to date by Claude Code from `record.md`, `forward/SESSION_LOG.md` and `forward/ROADMAP.md`: RP-01, 02, 03, 04, 06, 08 DONE; RP-05 and RP-09 IN PROGRESS; RP-07 stays TODO with its evidence noted. No other column changed (this change-log line is the only other addition); January decisions (RP-20..26), P2 tasks (RP-30..36) and owner actions (RP-40, 41) unchanged.
- 2026-12-02 — Compiled everything into `claude/system-blueprint.md`; added RP-09 (repo clean-up stage 1).
- 2026-12-02 — Owner idea (weight models by market trend; choose the best model per stock) added as RP-36 in a safe form: fixed weights + new-cash tilt, group-level grading with shrinkage, equal-weight default. Per-stock best-model selection logged as do-not-build.
- 2026-12-02 — Owner idea added as RP-35 (hybrid investor: quality at a discount, 12-month+ hold) and open question 7 (catalyst drift).
- 2026-12-02 — Owner raised accepting a −50% drawdown for a 40–50%/yr aim: RP-02 widened to equity 30–100% and caps −25/−35/−50; RP-26 added for the January decision. Merged stop-forensics result (#242, ST-13: stop losses are mostly beta) as support for D4/D5 and for dropping swing (RP-21).
- 2026-12-02 — File created from the deep-research report; diagnosis D1–D7, target design, backlog RP-01..RP-41, kill tests, open questions. Claude correction added on the report's 45%-equity drawdown arithmetic.
