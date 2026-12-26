# nifty-satvik — Mind map (machine-readable)

## Reading rules for Claude (read first)
- `claude/research-plan.md` is the living, evidence-graded to-do plan (tasks RP-xx) built from the 2026-12-02 deep-research report; where it and `strategy_plan` below disagree, the research plan is newer.
- This file is the program's structure. `claude/record.md` holds the dated log (decisions, PR ledger, open items). The repo's `forward/ROADMAP.md` and `forward/SESSION_LOG.md` are Claude Code's working copies.
- Every node has a stable `id`. Refer to nodes by id (e.g. "SYS-04", "IDEA-03"). Never renumber; retire a node by setting `status: retired`.
- `status` values: `done` · `live` · `shadow` · `in_progress` · `queued` · `designed` · `missing` · `blocked` · `parked` (idea, not a plan) · `killed` · `retired`.
- `evidence` cites findings (`F0104`), PRs (`#225`) or files. Numbers are measured unless marked `[inferred]`/`[assumed]`.
- `depends_on` lists ids that must be done first. `owner: kreesh` means only the owner can act.
- Claude Code cannot read this project; IDs it needs are mirrored in the repo glossary `forward/ID_GLOSSARY.md`. Hard rules that override any idea here: research freeze to 2027-01-01; no live-behaviour change without explicit owner go-ahead; no trial/screen without pre-registration; standing counts screens 25 · sealed opens 4 · n_trials 3; one Claude Code session.
- Update protocol: change only the nodes affected, bump `updated`, and add a line to `claude/record.md`.

```yaml
updated: 2026-12-26
repo: kreeshpatel/nifty-satvik

mission:
  id: MIS-01
  text: >
    Beat the Nifty Midcap150 Momentum 50 TRI on risk-adjusted return after costs
    and Indian tax, over rolling 3-year windows, p95 drawdown no worse than -25%
    (weekly 156-week block bootstrap; block 8 = stricter of 8 and Politis-White
    automatic, per RP-02c addendum), proven by forward record, owner time <= 1 hr/week.
    Otherwise core capital goes to the index/arbitrage mix (60/40 today; weights
    to be re-set at the January review, RP-20/RP-26).
  promotion_gate: "deflated Sharpe at lifetime N (141), N=3 reported beside it (CLAUDE.md, #246)"
  user_goal: >
    An indicator model that selects profitable trades and states the position size.

state:            # measured facts the next decision must respect
  - {id: ST-01, fact: "60/40 index (fund 150738) / arbitrage (119771), 2017-26: ~14.97% after tax with fund drag (15.48-15.75% on TRI), p95 DD 24.2-24.5% weekly block 8 (18.8% monthly). On 2006-26 history the SAME 60/40 has p95 35.9% (block 8) / 40.3% (block 26) and a 2008 replay of -50.5%: the current fallback FAILS the mission's -25% on long history", evidence: ["#221", "forward/drafts/2027-01/decisions.md item 0", "2026-11-20_cash_leg_reconciliation.json", "#247 rp02b.json", "rp02c.json"]}
  - {id: ST-02, fact: "Blend 70/30 best passing point 18.36% after tax vs static 23.25% (2019-24); 0 of 28 rolling windows won", evidence: ["#215"]}
  - {id: ST-03, fact: "0001 full-run net alpha +1.49%/yr, t 0.44; Bonferroni hurdle 3.57 at 141 trials", evidence: ["2026-11-19_0001_full_run_alpha.json"]}
  - {id: ST-04, fact: "Swing entries ~random (permutation p 0.09/0.13); exits carry the excess (N4); Sharpe 1.03-1.70 by start date", evidence: ["stress suite", "#231"]}
  - {id: ST-05, fact: "Call record gross all-calls -0.43R (90% CI -0.89..+0.07), n 38; avg loss -1.45R vs -1R designed", evidence: ["#232", "issued_calls.json"]}
  - {id: ST-06, fact: "Current books 0.59-0.85 correlated with TRI: no diversification available among them", evidence: ["#231"]}
  - {id: ST-07, fact: "Tax ~4.5pp/yr and costs ~3pp/yr on the blend: larger than any edge found", evidence: ["#215 waterfall"]}
  - {id: ST-08, fact: "Every call sized at fixed Rs 2L notional; rupee risk per trade varies ~7x (Rs 3,035-21,823 live) and equals 20% x stop width, because the 20% notional cap binds on ~100% of fills", evidence: ["#229 data check", "#244"]}
  - {id: ST-09, fact: "Pre-2019 membership survivorship: 0 exits 2011-17; rebuilt file merged, not adopted", evidence: ["#233", "#237"]}
  - {id: ST-10, fact: "Post-entry price path carries no forward information: IC(day-10 strength -> subsequent R) -0.029, <=0 in 6/6 years; whipsaw vs false touch indistinguishable at stop time", evidence: [F0117]}
  - {id: ST-11, fact: "Giveback ratchet under live scaled exit: +0.08 R/yr primary, CAGR -1.09pp; scaled exit already books 40% at +2R and 40% on blow-off", evidence: [F0148]}
  - {id: ST-12, fact: "Live stops median 3.76% vs 8.85% historical: losses smaller in money, larger in R (R denominator problem)", evidence: [F0143]}
  - {id: ST-13, fact: "Stop forensics: no stop/entry feature separates stopped trades from winners beyond what random entries with the same exits show (0 of 15, Holm). Live stops: market 16, gap-through 9, stock-specific 5, stop inside noise 3 (of 33); gap-through ~51% of stop loss live vs 47-53% backtest. CORRECTED 2026-12-02: market-driven stops are 48% live but 23% in the backtest, so \"mostly beta\" is a live-regime effect (2026 midcap drawdown), not a property of the book", evidence: ["#242", "2026-12_stop_forensics.json"]}
  - {id: ST-14, fact: "Sizing gap: risk-based sizing at matched average risk collapses onto current sizing (cap binds on 100% of fills); live closed calls designed R -1.21, hybrid R -0.87, excess R vs Midcap150 -0.40 (about two-thirds of the live loss is market)", evidence: ["#244"]}
  - {id: ST-15, fact: "Cluster caps: backtest response irregular (+0.21 / -0.15 / +0.03 Sharpe at caps 1/2/3), weeks with >=3 names in one cluster did +0.48pp better next week [-0.22, +1.16]: path noise, no concentration cost; live: 10 of 33 stops in 5 same-week same-cluster pairs (2026 sell-off)", evidence: ["#244"]}
  - {id: ST-16, fact: "Active share vs Momentum 50: live book 0.929, 0001 target 0.853 (bounds: 40 of 50 weights unpublished). Different names, same momentum factor (corr 0.6-0.85) and no alpha", evidence: ["#244"]}
  - {id: ST-17, status: superseded_by ST-22, fact: "RP-02 MONTHLY-scale frontier 2005-26: 11.0% at -25%, ~12.4% at -35%, ~14.6% at -50%. Kept for history; use ST-22", evidence: ["#246", "rp02.json"]}
  - {id: ST-18, fact: "Quality / low-vol diversifiers add at most ~0.1-0.15pp at the frontier (only at -25%); their post-launch returns ran 1.4-3.8pp/yr below the provider back-tests; in 2008 and 2020 their correlation with Momentum 50 rose to 0.85-0.98 (Quality Low-Vol 30 lowest, 0.75-0.90); no fund tracks the low-vol indices", evidence: ["#246", "#247", "rp03.json", "rp08_funds.csv"]}
  - {id: ST-19, fact: "RP-01: of 123 candidates 51 scorable; 0 pass deflated Sharpe > 0.95 at N = 80/111/141, with or without a 50% haircut; bar = 1.30 annual Sharpe at N = 141; 11 have t > 3; best 0148 DSR 0.80 (non-live book). No candidate in the repo has shown edge after multiple-testing correction", evidence: ["#246", "rp01.json"]}
  - {id: ST-20, fact: "Sizing run 2 (equal p95, added after first look): fixed 1.0% risk budget +0.22 Sharpe [+0.09, +0.59] pre-tax, +5.0pp after-tax CAGR [-1.1, +12.3], 16 of 20 paths; binds 98.6% of fills; 16.5 seats vs 7.1. Non-monotone (1.25%/1.5% weaker): reads as a more-positions effect, not risk equalisation", evidence: ["#246", "sizing2.json"]}
  - {id: ST-21, fact: "Index funds: Momentum 50 funds lag the index 0.58-1.38pp/yr, Quality 50 funds 0.25-0.36pp/yr; Midcap 150 funds ~0.47, Nifty 500 ~0.32, Nifty 50 ~0.36pp/yr median; direct-plan expense 0.43-0.76%", evidence: ["#246", "#247", "rp08_funds.csv"]}
  - {id: ST-22, fact: "RP-02b/c index-sleeve frontier 2006-04..2026-11, WEEKLY 156-week p95, block 8 (headline; Politis-White auto = 3 wk on 60/40, 7 on Momentum 50): after-tax CAGR 12.0% at -25%, 13.9% at -35%, 16.6% at -50%; 2008 replays -35.1% / -49.2% / -65.2%; ~0.17-0.18pp CAGR per extra DD point. Longer blocks give HIGHER p95 on the full window (60/40: 35.9 at 8, 40.3 at 26, 49.2 at 52). Real uncertainty of the frontier level (200 resamples of history): +/-7.0 / 9.1 / 11.2pp, so no weight choice is distinguishable from its neighbours. Head-to-head at equal 25% p95: Momentum 50 11.9%, Midcap 150 10.7%, Nifty 500 9.6%, Nifty 50 9.4%; Momentum 50 ties Midcap 150 at a 3.65pp/yr haircut on its pre-2022-08 provider back-test; its measured excess over Midcap 150 was +5.5pp/yr in back-test vs -0.5pp/yr live (4.3 years, noisy). 480 configurations counted; January weights pre-registered", evidence: ["#247", "rp02b.json", "2026-12_rp02c_blocks/rp02c.json", "blind replica within 5%"]}
  - {id: ST-23, fact: "RP-04 after-tax by design, CORRECTED 2026-12-03 (FY-boundary tax bug fixed): D1 fund core 40% equity (50/50 Mom50+Midcap150) 11.94% (2017-26) / 11.37% (2006-26), weekly p95 block 8 24.7% (2006-26, just passes -25%) / 15.4% (2017-26), 2008 replay -35%; D2 10.71%; D3 0001 17.84%; D4 swing 18.28% (2019-24). Equal exposure vs 100% fund (D0), after-tax gap: 0001 -2.6pp [-12.3, +5.1], swing -11.0pp [-28.0, +2.3]. At D1's risk vs D1: 0001 -2.1pp [-5.0, +0.8], swing -5.6pp [-11.1, -1.0] (significant). Neither in-house book beats the fund after tax. Fund wrapper loses ~1pp/yr to costs+tax, in-house books 3-4pp. Tax levers <=0.5pp/yr, conditional on CA Q5; 30-day-gap figures withdrawn; loss-lot harvest not legal for MF units", evidence: ["#250", "rp04.json", "rp04_addendum.json", "replicas within 5%"]}
  - {id: ST-24, fact: "RP-06 post-trade grade, 22 CLOSED calls (winners still open are excluded, so the sample is loser-heavy): process 4.45/5; 2x2 good-process/bad-outcome 20, good/good 1, bad/bad 1 (MANAPPURAM, vendor price-adjustment artifact); mean R designed -1.38 / hybrid -0.97 / excess -0.36; loss share ~70% market, ~42% gap beyond stop, stock-specific ~0 (sign set by USHAMART alone). 10 of 22 fills outside the card's printed zone (entry-high) but inside the engine's fill band (low-high): card/record inconsistency, not a trading flaw; all-calls (39 filled, open marked at last close, MANAPPURAM and TECHM flagged as data artifacts) mean hybrid R -0.35 vs closed-only -0.97; open calls mean R +0.65", evidence: ["#249", "rp06.json", "replica exact"]}

systems:
  - id: SYS-01
    name: Data platform
    status: in_progress
    parts:
      - {name: exchange bhavcopy feed 2016-present, status: done, evidence: ["#226"]}
      - {name: exchange prices as PRIMARY engine source, status: queued, note: "own plan; live-behaviour decision"}
      - {name: corporate-action engine, status: shadow, evidence: ["#225"], note: "4 shadow weeks from 2026-12-05; auto at January review"}
      - {name: GENUINE_MOVE hold release, status: live, evidence: ["#226", "#227"]}
      - {name: quarterly XBRL results 2018-05 onward, status: done, evidence: ["#217", "#218"]}
      - {name: event panel, PIT fundamentals, peer clusters, risk features, status: done, evidence: ["#218", "#219"]}
      - {name: surveillance and price-band daily feed, status: live, evidence: ["#238"]}
      - {name: TRI, dividends, daily curve automation, status: in_progress, note: "dry run 2026-12-02 passed; first live run 2026-12-05"}
      - {name: membership rebuild 2017-present, status: in_progress, depends_on: ["leaver price backfill, CA-adjusted (#240)"]}
      - {name: 2027 holiday calendar, status: blocked, note: "NSE not published as of 2026-12-02; AMBER from 12-01"}
      - {name: scan --state-dir coverage, status: in_progress, evidence: ["#248"], note: "only leak was the history-guard read; normal run byte-identical"}
  - id: SYS-02
    name: Research lab
    status: done
    parts: [pre-registration, holdout guard, layer-gate harness (0/200 random passes), placebos N1-N4, DSR, block bootstrap (Politis-White auto block), stress suite, blind replicas, hash-seed checks]
  - id: SYS-03
    name: Alpha model (company engine)
    status: designed
    evidence: ["preregistry 0153"]
    layers:
      - {id: L1, what: "earnings-trend forecast", kill: "beat seasonal random walk by >=5% MASE out of sample"}
      - {id: L5, what: "stock-specific crash risk", kill: "AUC >= 0.65, calibrated, improves universe p95 DD"}
      - {id: L2, what: "surprise timing", kill: "t >= 2.6 Holm; survives 0-5 session delay; tradable slice; corr to 0001 < 0.3"}
      - {id: L3, what: "earnings seasonality timing", kill: "same as L2"}
      - {id: L4, what: "early-reporter spill-over", kill: "same; only if clusters stable", order: last}
    depends_on: [owner signature at January review]
  - id: SYS-04
    name: Sizing engine
    status: missing
    target_formula: "size = min(risk_budget / R_unit_hybrid, 20% notional cap, liquidity cap, cluster headroom); R_unit_hybrid = max(entry - stop, pre-stated floor e.g. 1x weekly ATR)"
    test_plan:
      - "L1 rule/property tests: risk <= budget, notional <= 20%, <= set share of ADV, cluster headroom, non-negative, split-proof"
      - "L2 gap stress: stop gaps 2x/3x, lower circuit locked N days; worst loss <= set multiple of budget; book heat and cluster heat caps"
      - "L3 historical replay (P1, allowed now): fixed Rs 2L vs risk-based on existing books; 20-path ensemble; 156-week block-bootstrap p95 DD; seat usage; idle cash; after-tax CAGR"
      - "L4 shadow forward: would-be size beside each live call for 26 weeks, no live change"
    next: "L3 runs 1-2 done (#244, #246; ST-14, ST-20). Parked for the swing book (no edge to size, RP-21 drop). The 1.0% hybrid-R budget is the default sizing to pre-register for any future discretionary sleeve (company engine), not a separate trial"
  - id: SYS-05
    name: Portfolio constructor
    status: designed
    spec: "25 names, equal weight, enter top 25 / exit below 40, monthly rebalance, 1.5pp drift band, sell losses then LT lots, static equity share by p95 DD, arbitrage cash leg"
  - id: SYS-06
    name: Risk manager
    status: in_progress
    parts:
      - {name: pre-trade refusals (GSM, ASM-LT>=2, BE/T2T, upper-locked no-fill), status: live, from: 2026-12-05, note: "dry run 12-02: GSM/ASM/T2T refusals fire on real names, fail-open AMBER works; upper-lock path untested until a fill session"}
      - {name: drawdown governor, status: designed, evidence: ["preregistry 0154"]}
      - {name: stop forensics vs winners and placebo, status: done, evidence: ["#242", ST-13], note: "null: no stop/entry flaw"}
      - {name: cluster-concentration measurement, status: done, evidence: ["#244", ST-15], note: "cluster caps parked for the 5-seat book; revisit only for the 25-name company engine"}
      - {name: minimum stop distance in ATR, status: no-go, evidence: ["2026-12_rp37_stop_floor/RESULTS.md", "preregistry 0155 (unsigned)"], note: "RP-37/SL-10 2026-12-25: 30 of 49 live stops inside 1 ATR, gap inside noise (week-block p 0.42); historical tight share 61%, closed-trade R gap not established; a stop-out costs ~1.3 hybrid R. DONE (no-go) 2026-12-25; 0155 parked unless the swing book is kept (RP-21); use 1.3R per stop-out in sizing budgets"}
      - {name: daily end-of-day position scan (risk only), status: designed, evidence: [IDEA-28]}
  - id: SYS-07
    name: Execution
    status: missing
    parts:
      - {name: broker API with fill capture, status: missing, note: "P3 candidates: Zerodha Kite Connect (paid), DhanHQ, Upstox (owner find 2026-12-04); fundamentals stay on exchange XBRL (free, point-in-time), not Screener/Trendlyne exports. REGULATORY (owner find 2026-12-04, verify against the current SEBI/NSE retail-algo circulars before P3): API orders must come from a whitelisted static IP (Fly app in sin needs a static egress IP or a Mumbai-region VM); order rate below the exchange algo-registration threshold (~10/s; a weekly system is far below); orders sliced as limit orders, never market orders in midcaps"}
      - {name: card buy zone vs engine fill band, status: in_progress, note: "card prints entry-high (2026-11-30 rule, correct); engine/record fill anywhere strictly inside the signal-week band, whose low is ~the stop. 17 of 39 live fills below card entry, 0 below stop. Where the stop sits above the band low (e.g. MCX, TECHM, BALRAMCHIN, J&K Bank) a fill at or below the stop is possible: guard to be measured, then owner decision. #251 (card prints band low) withdrawn: lead-quant error 2026-12-03"}
      - {name: weekly-close stop gap cost ~0.45R per loss, status: live, note: "accepted design cost; ST-13 confirms live matches backtest"}
  - id: SYS-08
    name: Accounting and tax
    status: done
    parts: [trade-accounting standard, tranche writer (live 12-05), statutory charges 0.00307% NSE fee, CA-adjusted lots, after-tax 60/40 forward record, realised-loss panel]
  - id: SYS-09
    name: Monitoring
    status: in_progress
    parts:
      - {name: health report and lifecycle bands, status: live}
      - {name: lifecycle notes file, status: done}
      - {name: TECHM-style checks in Actions, status: done}
      - {name: Fly deploy + Monday scout off the laptop, status: in_progress, evidence: ["#239 open, CI green"], depends_on: ["owner adds FLY_API_TOKEN", "owner merge word"]}
  - id: SYS-10
    name: Governance
    status: in_progress
    parts:
      - {name: CLAUDE.md live-change go-ahead rule, status: done, evidence: ["#228"]}
      - {name: CLAUDE.md DSR promotion gate, status: done, evidence: ["#246"]}
      - {name: no --no-verify rule, status: done, evidence: ["#241"]}
      - {name: branch protection, status: done, note: "no force-push/deletion; no required checks (Actions not exemptable)"}
      - {name: CODEOWNERS, status: done}
      - {name: one Claude Code session + SESSION_LOG, status: done}
      - {name: owner mode (lead-quant plans and reviews; owner docs in forward/owner/, kept by Claude Code), status: done, evidence: ["#309 merged 2c2ecc8"]}
      - {name: commit hooks run in every clone (executable, hooksPath set at session start) + CI mirror on PRs, status: in_progress, evidence: ["#309", "#310 open"], note: "before this, cloud-session commits skipped both hooks; deletions/renames guarded once #310 merges; not a required check until the owner picks a branch-protection option"}
  - id: SYS-11
    name: Member product and compliance
    status: blocked
    parts:
      - {name: Research page (R measures, buy zone, calls), status: done, evidence: ["#222", "#229", "#232"]}
      - {name: owner-only "why each stop happened" table, status: done, evidence: ["#242"]}
      - {name: SEBI Research Analyst question, status: blocked, owner: kreesh}
  - id: SYS-12
    name: Trade grader
    status: designed
    parts:
      - {name: pre-trade grade, evidence: [IDEA-27]}
      - {name: post-trade process vs outcome grade, evidence: [IDEA-27, "#312"], note: "RP-06 on the closed calls; journal on every close merged (#312, 2026-12-21)"}

strategy_plan:   # proposed 2026-12-02 (brainstorm); nothing adopted; January tests decide
  principle: "3 different return sources, low correlation, weighted by risk inside the p95 DD budget; one shared risk layer. ST-22: at -25% the index core earns ~12% after tax with ~+/-7pp uncertainty; quality/low-vol add ~0.1pp"
  sleeves:
    - {id: STRAT-A, name: momentum leg, what: "own Nifty Midcap150 Momentum 50 index fund (cheapest, tax-efficient momentum; ST-16: in-house books are the same factor through different names); in-house momentum (0001/swing) stays a paper challenger and must beat the fund after tax to take capital", evidence: [ST-02, ST-03, ST-04, ST-22], note: "lead-quant view 2026-12-02: equity leg 50/50 Momentum 50 + Midcap 150 is robust to the back-test haircut question (tie at 3.65pp vs live gap ~6pp, noisy); January decision"}
    - {id: STRAT-B, note: "ST-18/ST-22: adds ~0.1pp at the frontier and correlations go to 0.85-0.98 in crashes; weak case for a separate sleeve", name: quality + low-vol defensive sleeve, what: "quality score (profitability, payout, low leverage, accruals, earnings stability) + low volatility/beta; crash veto (pledge rise/invocation, L5, IV skew where F&O); 25 names; semi-annual/annual rebalance to reach LTCG", evidence: [F0107, "IIMA QMJ India"], status: "was the planned post-January candidate"}
    - {id: STRAT-C, name: company/information engine, what: "0153 L1 earnings trend + corroborated surprise (SUE + promoter buying + no pledge rise, IDEA-16) + promoter cluster buying (IDEA-18); must pass F0128 hurdles: liquid slice, corr to momentum < 0.3, no decay", evidence: [F0128, "0153"], risk: "PEAD alone was momentum-entangled and absent in liquid names"}
  shared_risk_layer: [hybrid R sizing (IDEA-26), crash-state exposure scaling + drawdown governor 0154 (IDEA-19), daily EOD risk scan (IDEA-28), trade grader (IDEA-27), idle cash in arbitrage fund]
  swing_pullback: "paper-only challenger (entries ~random, ST-04)"

phases:
  - {id: P0, window: now, items: [SEBI lawyer (owner), branch protection, pre-trade refusals, laptop jobs to Actions], status: in_progress}
  - {id: P1, window: before 2027-01, items: [exchange-primary price plan, CA engine shadow weeks, sizing-gap measurement (done), cluster concentration (done), stop forensics (done #242), index-sleeve frontier (done #247), RP-04 after-tax by design (done #250), RP-06 post-trade grade (done #249), membership backfill, hybrid R reporting, sizing engine tests L1-L4, daily EOD scan (risk only)]}
  - {id: P2, window: 2027-01..03, items: [sign 0153/0154/exploration lane, choose drawdown budget and core weights (pre-registered), company engine layers, sizing engine trial, drawdown governor trial, fill-band/min-stop questions, statutory charges into engine, pre-trade grade skip-rule trial, information-triggered exits trial]}
  - {id: P3, window: before real money, items: [broker integration, 26 weeks paper on final design (exception 2026-12-26: fund core only, index/arbitrage funds, start the month after the CA answers Q6), after-tax vs index core at quarterly review]}

ideas:            # brainstorm parking lot; status parked unless promoted
  - {id: IDEA-01, name: written predictions and self-grading, note: "each call states expected R + spread; weekly calibration"}
  - {id: IDEA-02, name: reason-based stops, note: "exit when the thesis dies (e.g. earnings miss, pledge invocation), not only on price; information-triggered, untested by F0117 (price-path only); must NOT become holding past the stop (KILL-12); data layer: filings reader 7a (#313, merged, report-only, closed RED/AMBER list, method frozen in diagnostics/research/2026-12_filings_reader_METHOD.md) and 7b (filing PDFs, report-only, merged #320 2026-12-25, first run 2026-12-28; method diagnostics/research/2026-12_filings_docs_7b_METHOD.md); an exit on information still needs its own January pre-registration"}
  - {id: IDEA-03, name: meta-labelling, note: "P(success) per candidate -> selection, sizing, state-conditional stop/target/horizon; triple-barrier labels, purged CV, uniqueness weights, monotonic shrunk model, Kalman-updated coefficients, conformal calibration", must_beat: [F0111, F0112, F0004, ST-13]}
  - {id: IDEA-04, name: champion/challenger shadow models}
  - {id: IDEA-05, name: daily analyzer, note: "daily refresh and re-scoring; daily decision limited to entry timing inside the buy window", must_beat: [F0117]}
  - {id: IDEA-06, name: forced-flow calendar, note: "index rebalances, March tax-loss / April rebound, early-month SIP flows, pledge margin calls"}
  - {id: IDEA-07, name: Indian crisis rehearsal, note: "2016 demonetisation, 2018 IL&FS, 2020, 2024-26 midcap drawdown"}
  - {id: IDEA-08, name: abstention, note: "model may say no edge this week"}
  - {id: IDEA-09, name: advisers weighted by forward record}
  - {id: IDEA-10, name: architecture, note: "bitemporal storage, event-sourced ledger, DB serving instead of git JSON, strangler migration; no rewrite, no new language"}
  - {id: IDEA-11, name: signal-day jump hypothesis (owner, 2026-12-01), status: killed, note: "resolved 2026-12-02 by #242: weak signal week stops more (65% vs 39%) but random entries drop the same; mechanical (small candle = close stop); skipping weak terciles cost 31-65R. See KILL-20"}
  - {id: IDEA-12, name: research workbench (2026-12-02), note: "DuckDB PIT store with known_at + as_of(); disclosure feeds (insider PIT Reg 7, SAST/pledges, shareholding, bulk/block, FII/DII); one-command signal report card (IC, event drift, cost+tax, corr to 0001, DSR, registry row); plain-English owner pages. Engineering only under the freeze", depends_on: [IDEA-10]}
  - {id: IDEA-13, name: daily recipe store (2026-12-02), note: "3 floors: raw daily (bhavcopy, F&O bhavcopy, CA events, TRI, T-bill) never edited; adjustment factors stored separately (prices and volume adjusted on read); every derived series (weekly candles, MAs, volume, beta, IV) is a named recipe with parameters, cached by hash and counted by the multiplicity meter. Replaces per-module re-derivation (weekly.py, risk_features beta126, options_oi)", depends_on: [IDEA-12]}
  - {id: IDEA-14, name: parameter-averaged signals, note: "instead of choosing one MA length / lookback, average the signal over a pre-stated grid (e.g. 30-60 week); a plateau, not a peak; removes the tuning trial"}
  - {id: IDEA-15, name: option-implied crash risk for L5, note: "IV skew (OTM put IV - ATM call IV) and call-put IV spread from F&O bhavcopy via Black-Scholes (NSE stock options are European); F&O names only (~200+); liquid strikes only; XZZ 2010 evidence is US", feeds: [L5]}
  - {id: IDEA-16, name: corroborated surprise, note: "SUE top quintile + promoter open-market buy within 30 days + no pledge increase", feeds: [L2]}
  - {id: IDEA-17, name: pledge-rise / invocation crash veto, feeds: [L5]}
  - {id: IDEA-18, name: promoter cluster-buying event sleeve, note: ">= 2 promoter open-market buys in 30 days"}
  - {id: IDEA-19, name: crash-state momentum scaling, note: "Daniel-Moskowitz dynamic momentum; merge with 0154, one pre-registration"}
  - {id: IDEA-20, name: formula library (2026-12-02), note: "one canonical function per concept (candles, MAs, volume, ATR, beta incl. Dimson/weekly, IV, residual return); dates x all stocks in one step; rolling sums / incremental update of the newest row only; computed once by the scan, read by engine, lab and website; each formula has known-answer, no-peek and split-proof tests", depends_on: [IDEA-13]}
  - {id: IDEA-21, name: gap-adjusted expected loss, note: "expected loss = 1R + stock's own historical stop overshoot; size and skip on realistic loss", fixes: [ST-05], status: parked, needs: "January pre-registration (changes trades)"}
  - {id: IDEA-22, name: tax clock, note: "STCG 20% vs LTCG 12.5% after 12 months (Rs 1.25L exemption); near the 12-month mark show how far price can fall before waiting stops paying", fixes: [ST-07], needs: "January pre-registration"}
  - {id: IDEA-23, name: active share vs Momentum 50, note: "0.5 x sum |w_book - w_index|; weekly measurement of how much of the book is a costlier copy of the index", fixes: [ST-06], allowed_now: measurement}
  - {id: IDEA-24, name: excess-R scorecard, note: "each trade judged vs the index over the same days", allowed_now: measurement}
  - {id: IDEA-25, name: net-expectancy gate, note: "(win x p) - (1R + overshoot) x (1-p) - costs - tax; REMOVES negative-EV trades only, never raises size", must_beat: [F0004, F0111, F0112], needs: "January pre-registration"}
  - {id: IDEA-26, name: hybrid R (2026-12-02), note: "R_unit = max(entry - stop, pre-stated floor e.g. 1x weekly ATR); every trade reports designed R, hybrid R (primary), money R (Rs P&L / fixed risk budget), excess R (vs index same days); sizing and grading use the hybrid unit", fixes: [ST-12, ST-08], allowed_now: "reporting/measurement; using it for live sizing is a live change"}
  - {id: IDEA-27, name: trade grader (2026-12-02), note: "PRE-TRADE: 7 factors scored 0/1/2, equal pre-stated weights (setup in buy zone, realistic loss/gap history, cost+liquidity, event risk, crash risk L5, portfolio fit/cluster, index overlap); each grade states win probability, checked by Brier score + reliability diagram; may only SKIP bottom grade, never upsize. POST-TRADE: process score (buy zone, size rule, stop rule, exit rule, slippage) + outcome breakdown (market, sector, stock-specific, gap overshoot, slippage); 2x2 luck vs skill", must_beat: [F0004, F0111, F0112, ST-13], allowed_now: "post-trade grade on closed calls; pre-trade grade in shadow only"}
  - {id: IDEA-28, name: daily end-of-day position scan (2026-12-02), note: "risk job, not a price-based exit: mark to market, open hybrid/excess R, book drawdown; information flags (results within 5 sessions, surveillance stage change, pledge creation/invocation, promoter selling, pending CA); book and cluster heat; owner alert only on RED. Price-path hold/sell decisions already killed (F0117, F0148)", depends_on: [IDEA-26]}
  - {id: IDEA-29, name: residual (idiosyncratic) momentum (owner find 2026-12-04, US playbook adapted), status: parked, note: "rank stocks on momentum of residual returns after regressing on market (Midcap 150), size and sector indices; literature (Blitz-Huij-Martens) says similar return to raw momentum with markedly smaller momentum crashes. WHY IT MATTERS HERE: our binding constraint is crash drawdown (2008 replays), so a lower-crash momentum could hold more equity inside -25%. Must beat the Momentum 50 fund AFTER TAX at equal p95 (in-house books lose 3-4pp/yr to tax+costs vs ~1pp for the fund); monthly or slower rebalance with a rank buffer (enter top 25 / exit below 40). Post-January pre-registered paper challenger at most", must_beat: [ST-22, ST-23, KILL-01], related: [IDEA-19]}
  - {id: IDEA-30, name: trend filter on the index core (owner find 2026-12-04), status: parked, note: "e.g. hold equity leg only while Midcap 150 TRI > its 200-day average (plus breadth / pairwise-correlation confirmation), else arbitrage fund. Different question from KILL-09 (regime gates on the swing book): here the aim is cutting the 2008-type replay on the core so more equity fits inside -25%. Risks: whipsaw, each switch realises STCG at 20%, signals lag crashes. Test only as a pre-registered measurement after January: after-tax CAGR, weekly p95 block 8, 2008/2020 replays, switches per year", related: [KILL-09, IDEA-19, ST-22]}
  - {id: IDEA-31, name: single-stock gamma exposure (GEX) from F&O bhavcopy (owner find 2026-12-04), status: parked, note: "net dealer gamma per stock computable from daily F&O bhavcopy OI by strike (same data path as IDEA-15); F&O names only (~200), illiquid strikes, evidence mostly practitioner/US; its proposed use is daily entry timing, which ST-04/KILL-08 say carries no edge for us. Low priority; only as an L5 crash-risk feature if IDEA-15 data gets built", related: [IDEA-15, L5]}
  - {id: IDEA-32, name: delivery percentage (owner find 2026-12-04, India playbook), status: parked, note: "deliverable qty / traded qty is in the free daily NSE bhavcopy we already fetch (sec_bhavdata_full); claim: breakouts on high delivery % reflect real accumulation, not intraday churn. Unsourced in the playbook; use only as a pre-stated feature inside a pre-registered model (0153 L5 crash risk, pre-trade grade IDEA-27), never as a stand-alone tuned rule. Pairs with IDEA-17/18 (pledges, promoter buying) and bulk/block deal flags (IDEA-12) which the same playbook also lists", feeds: [L5, IDEA-27]}
  - {id: IDEA-33, name: backtest realism check for circuit locks (owner find 2026-12-04, India blueprint), status: queued, note: "verify the engine blocks a buy when the stock is locked at the upper band and blocks the stop exit while locked at the lower band (exit at the first session the low trades above the band). If not modelled, backtest losses on gap-down weeks are understated. Measurement only; add to the next audit prompt"}

killed:           # deprioritised (CLAUDE.md 2026-08-08: no path is closed without a pre-registered run under the current harness). Retry only with a NEW economic reason AND a pre-registered run; prior kills set priority, not prohibition
  - {id: KILL-01, what: ML selector on 5-seat book, evidence: [F0111, F0112]}
  - {id: KILL-02, what: conviction sizing, evidence: [F0004]}
  - {id: KILL-03, what: Kelly sizer as a size raiser (ceiling-only allowed), evidence: [F0003]}
  - {id: KILL-04, what: tighter ext_cap, evidence: [F0104]}
  - {id: KILL-05, what: hard intraday stop, evidence: [F0105]}
  - {id: KILL-06, what: wider stop, evidence: [F0106]}
  - {id: KILL-07, what: disaster floor stop, evidence: [F0109]}
  - {id: KILL-08, what: post-entry exit decisions from the price path, evidence: [F0117]}
  - {id: KILL-09, what: regime gates}
  - {id: KILL-10, what: tail hedge, evidence: [O-023]}
  - {id: KILL-11, what: PEAD price-proxy sleeve, evidence: [F0128]}
  - {id: KILL-12, what: stop override ("why did it fall", results proximity), evidence: [screen 25]}
  - {id: KILL-13, what: weekly/monthly reversal, evidence: ["#231: fails friction 8/8"]}
  - {id: KILL-14, what: trade-order reshuffle for sizing, evidence: ["#231: understates DD"]}
  - {id: KILL-15, what: tender-award signal, note: "priced instantly"}
  - {id: KILL-16, what: volume profile / delta / TPO, note: "needs tick data and intraday cadence; F0097 volume nulls"}
  - {id: KILL-17, what: new language or full rewrite}
  - {id: KILL-18, what: mutual-fund holding changes as a signal, note: "weak public evidence (corr ~0.07 FY21-26); not worth a trial"}
  - {id: KILL-19, what: giveback ratchet / lock-in-profit stop, evidence: [F0148]}
  - {id: KILL-21, what: "from the 2026-12-04 US playbook: short-horizon cross-sectional mean reversion (=KILL-13), PEAD with intraday opening-range entries (=KILL-11, 0153 L2 covers earnings properly), long/short ML ranker and pairs stat-arb", note: "long/short needs F&O futures in India (business-income tax at slab rate, margins, daily attention > 1 hr/week); intraday execution breaks the owner-time rule. Useful takeaway kept: rank buffer zones cut turnover (already SYS-05 design; relevant to the 0001 rebalance-every-session bug)"}
  - {id: KILL-20, what: "entry/stop filters from stop forensics, incl. signal-day/week return skip (IDEA-11), stop width, market move, regime/trend state at entry", evidence: ["#242: 0 of 15 features survive the placebo comparison"]}

owner_actions:
  - {id: OWN-01, what: "securities lawyer on SEBI Research Analyst registration before any paid calls", status: open}
  - {id: OWN-02, what: "CA: Q3-4 family split, Q5 loss harvesting/same-day buy-back, Q6 arbitrage fund taxation, Q9 surcharge", status: open, note: "RP-04 answers depend on Q5/Q6"}
  - {id: OWN-03, what: "add FLY_API_TOKEN GitHub secret, then give merge word for #239", status: open, unblocks: [SYS-09]}
  - {id: OWN-04, what: "January review: answer the decision pack forward/owner/january-2027-review.md (J1 drawdown cap, J2 core weights, J3 swing, J4 0155, J5 challengers, J6 0153, J7 0154, J8 vetoes, J9 CA auto, J10 membership, J11 frontend, J12 mission text, J13 exploration lane, J14 RP-09 stage 2, P PILOT step)", status: open}
```
