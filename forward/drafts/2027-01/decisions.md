# January 2027 review — owner decisions (one page)

DRAFT, 2026-11-20. Each item has the options, a recommendation from the lead quant, and a one-line reason with its
evidence path. **None is decided until the owner names the item.** Standing counts: screens 25 · sealed opens 4 ·
n_trials 3. Facts are in `forward/drafts/2027-01/review_dossier.md` (§ numbers below).

| # | decision | options | recommendation | one-line reason (evidence) |
|---|---|---|---|---|
| 0 | **Expectation** | acknowledge: yes · no | **Acknowledge** | The recommended core (60/40, fund 150738 / arbitrage 119771) is expected to earn **about 15% a year after tax**, at a **p95 drawdown of about 24%**. The base is 15.67% / 23.97 on 2017–26. Adding the measured 1.05pp a year fund drag to the index leg (60% of the book) gives **14.97% / 24.22** (§4). The 2019–24 figure of about 23% came from a strong window. The company engine (0153) is the only route above this, and only if it passes its gates. Owner acknowledges: yes / no. |
| 1 | **Core capital** | (i) 60/40 index fund 150738 / arbitrage fund 119771, both sleeves paper-only · (ii) retire swing, 0001 paper · (iii) status quo | **(i)** | 60/40 is the highest static mix under −25% on 2017–26 (15.64% / p95 23.99; 15.67 / 23.97 with 119771 alone; ≈15.0 with the real fund's drag) and the blend won 0 of 28 rolling windows after tax (§3, §4). |
| 2 | **Swing: retire or paper** | retire · keep on paper | **Paper** | Paper keeps the 26-week forward clock at no capital cost; the backtest shows no edge (alpha −3.08%, t −0.45; permutation p 0.09/0.13) but only the forward record can settle it, and no path is killed without a run (§2). Start-date sensitivity: the swing engine started in 2017 scores Sharpe 1.70 on 2019–2024, against the live book's 1.03 on the same dates (PR #231). The 5-seat book's results are dominated by path, which supports paper-only. |
| 3 | **0001 on paper** | paper · retire | **Paper** | Full-run net t 0.44 against a 3.57 hurdle fails, but 2019–24 gross t 2.31 and 2024–26 net +3.97% leave the forward record as the cheapest test (§1). |
| 4 | **Sign 0153 (company engine)** | sign · amend · defer | **Sign** | Phase 0 data, holdout guard and gate harness are on main; D/E limited to add-on (2026-11-20 note); results gaps cluster in insurers and pre-history, not size (§9). |
| 5 | **Sign the exploration lane** | sign · amend · defer | **Sign** | A counted 15-trial-per-quarter budget, pre-registered kills and the wall rule keep the search inside the books, with no capital without 26 weeks of paper (`exploration_lane_amendment.md`). |
| 6 | **11% vol-target amendment** | sign · drop | **Sign, low stakes** | With the blend paper-only it moves no money now; it only sets which blend the paper record and its frozen bands measure. Signing keeps the paper record on the design that would get capital if it ever earned it (p95 23.35 → 23.48 with real price bands: condition precedent met, §3; `forward/drafts/2026-11-18_amendment_blend_vt11_DRAFT.md`). |
| 7 | **Cash leg after CA question 6** | keep arbitrage 119771 · switch to a liquid fund | **Keep arbitrage unless the CA says it loses equity-oriented status; then switch at the next quarterly review** | Arbitrage beat liquid by +0.69pp a year, P 0.9995, under equity taxation (§8). If Q6 says slab taxation, the edge is the tax treatment and the choice must be re-run. |
| 8 | **Proposed candidate gate** (dossier §10) | adopt · amend | **Adopt** | 0001 passes t ≥ 2 in 2019–24 but not over its full run; full-history testing removes window choice (§1, §10). |
| 9 | **Results gaps (BSE blocked)** | (a) retry BSE from another network · (b) owner hand-downloads the 607 interior-gap quarters · (c) accept the gaps | **(c): financials excluded from L1 entirely and from L5's fundamental inputs only (L5 price features keep them); the 425 pre-first-filing quarters are not gaps; the remaining interior gaps stay NaN, never interpolated, and the L1 study must report forecast points lost to them. If more history is needed later, a browser-based BSE fetch is the fallback (scripts get 403).** Rule recorded in 0153 (note 2026-11-20, PR #221). | api.bseindia.com refused 5 of 5 calls (403); the gaps are 21.96% in financials vs 5.08% elsewhere and show no size cluster (§9; `diagnostics/research/explore/2026-11-20_bse_gap_fill_attempt.json`). |
| 10 | **Mission fallback wording in CLAUDE.md** | apply draft · amend · leave | **Apply after item 1** | The draft names exposure 0.60 at 8-week blocks on 2017–26, which matches item 1 (`forward/drafts/2026-11-18_mission_fallback_DRAFT.md`). |
| 11 | **Reversal (weekly/monthly)** | record · pre-register | **Record, not pre-registered** | Reversal fails friction in all 8 cells: the best is +15.6% a year gross against 55% a year cost (PR #231; `diagnostics/research/explore/2026-11-29_robustness_diversification.md`, part 4). Not pre-registered. |

## CA questions outstanding (all 10 from `diagnostics/research/2026-11-18_india_tax_practices.md`, none answered)

1. Does the ₹1.25L s.112A LTCG exemption apply to a private company?
2. Can the s.87A rebate be set against s.111A / s.112A gains for a low-income family member (new regime)?
3. Can a family member below ₹4L income set the unexhausted basic exemption against STCG and LTCG?
4. Are gifts to adult children and parents outside s.64 clubbing, treated as from a relative under s.56(2)(x), and
   what makes them irrevocable?
5. Is same-day sell-and-buy-back of the same fund accepted for gains and losses, and is there GAAR risk at this scale?
6. **Does an arbitrage fund keep equity-oriented status after the April 2026 STT change, and how should its
   post-2026 return drag be modelled?** (drives item 7)
7. Is slab rate correct for liquid-fund units, including those bought before 1 April 2023?
8. Company: s.115BAA surcharge on capital gains; deductibility of compliance cost; effective dividend rate to the
   owner; s.2(22)(e) on loans.
9. Which surcharge applies to the owner's capital gains at actual total income (the 15% cap)?
10. Would advance-tax instalments and s.234B/C interest change any ranking?

Items 1 and 7 depend on Q6; the family-split gain (+₹81.1k median) depends on Q3 and Q4; the company route on Q1, Q8
and Q9 (§8).

## Engine backtests omit statutory charges (added 2026-11-29, owner)

Engine backtests omit statutory charges (est. **0.27 pp/yr** at the books' turnover); all backtest figures are
slightly optimistic.

- What is omitted: the engine's cost model (`scripts/run_bhanushali_sixstep.py:_cost_leg`) charges brokerage
  0.03% and STT 0.10% per leg plus ADV-tiered slippage. It omits the exchange transaction charge, the SEBI and
  IPFT fees, GST on brokerage and those fees, stamp duty on buys, and the DP charge per sell. Rates and sources
  are in `models/bhanushali_weekly/statutory_charges.json`; the exchange transaction charge is Rs 307 per crore per
  side (0.00307%, effective 2026-03-01, NSE circular FA73061), confirmed by the owner 2026-11-29.
- Size: a Rs 2L round trip carries Rs 82.37 of omitted charges (0.041% of notional), or Rs 97.71 with one
  partial exit. [measured, `scripts/call_metrics.py:statutory_adjustment`]
- X: the forward Rs 10L book bought 6.55x its average equity per year (13 entries over 0.394 years,
  `results/brain/position_log.csv.gz`), so the omitted charges cost about 0.27 percentage points a year.
  [measured on 0.39 years of forward data; a backtest's own figure is 0.041% x 20% x its trades per year]
- The Research page's headline is now net of all charges (owner option b). The engine itself is unchanged, so
  its backtests remain optimistic by this amount.

## January item: the engine's fill band vs the card's buy zone (added 2026-11-30, owner)

**Question.** The engine fills anywhere in its fill band, from the signal-week candle low (`entry_low`, which is also
the stop on 35 of 39 filled cards) up to `entry_high`. The card tells members to buy only inside its printed buy zone
(`buy_zone_low..buy_zone_high`). Should the engine's fill band be narrowed to the card's buy zone? That would be a
live-behaviour change, so it needs the owner's explicit go-ahead.

**Evidence so far** (fill-band audit 2026-11-30, report only; script in the session scratchpad, numbers from
`results/issued_calls.json` and the Rs 10L records) [measured]:

- Call record, 39 fills:
  - 18 inside the card's buy zone;
  - **13 below it** (between the fill-band low and `buy_zone_low`);
  - 3 just above it (within 0.1-1.2% of `buy_zone_high`);
  - 5 on cards that predate the buy zone (2026-07-24 and 07-31).
  - **0 below the card stop.**
- The 13 below-zone fills sum to -14.96R (mean -1.15R), mixing closed and open marks; without the two open
  corporate-action names (TECHM, APLAPOLLO) the sum is -4.41R over 11.
- Rs 10L book, 16 fills: 2 inside, 4 below, 1 above, 1 with no zone, 8 with no matching card. Too few to read.

**The comparison to run once at least 40 call-record calls have closed** (the readiness gate,
`scripts/bhanushali_review_scorecard.py` READY_CLOSED), before any change:

- average **net R** of closed fills **inside** the buy zone vs **below** it;
- each with its 90% percentile-bootstrap interval (10,000 resamples, seed 20261129, `scripts/call_metrics.py`
  `bootstrap_mean_ci`), and the difference with its own interval;
- open calls excluded, corporate-action-pending calls excluded, and pre-2026-08-12 cards (no buy zone) excluded;
- the counts per class stated beside the means.

**Decision rule** (to be fixed before the comparison is run):

- If below-zone fills are worse by an interval that excludes 0, propose narrowing the fill band to the buy zone as a
  live change.
- Otherwise, leave it and re-test at the next quarterly review.

This is a measurement on the forward record, not a trial. The proposal itself would be one live change requiring the
owner's word.

## Owner decisions on #246 (2026-12-02) — DECIDED

| # | item | decision |
|---|---|---|
| A | **Drawdown scale** | The mission's −25% is the **weekly 156-week p95** (block bootstrap). Monthly 36-month figures are reported beside it, labelled, and are never used for a pass/fail. |
| B | **Sizing run 2** | Parked for the swing book. **The 1.0% hybrid-R risk budget is the default sizing for any future discretionary pre-registration (e.g. 0153 company engine); not a separate trial.** Evidence: `diagnostics/research/2026-12_index_sleeve.md` §1 (+0.22 Sharpe pre-tax at equal p95, non-monotone in the budget). |
| C | **Core weights** | Chosen at the January review from the **frontier** at the owner's chosen drawdown budget (RP-26), never from a named best cell. The best cell's identity is not stable across bootstrap draws (`2026-12_index_sleeve.md` §7). |
| D | **Promotion gate** | Deflated Sharpe at the **lifetime trial count** (N = 141 by ledger, `nq.validation.dsr.lifetime_n_trials`), with N = 3 reported beside it. Recorded in CLAUDE.md. |

## Owner recommendations from #247 (2026-12-02) — RECOMMENDATIONS for the January review, NOT ADOPTED

| # | item | recommendation | evidence |
|---|---|---|---|
| E | **Mission block** | The mission's weekly p95 uses **block 8**, as pre-stated in the RP-02c addendum. The 2008 replay at the chosen budget is written down as the **accepted stress loss**: about −35% at the −25% budget. | `diagnostics/research/2026-12_rp02c_blocks.md` §1, §3 |
| F | **Equity leg candidate** | **50/50 Momentum 50 + Midcap 150 index funds.** Momentum 50's lead over Midcap 150 survives only a back-test haircut under 3.65pp/yr, and the measured live gap (about 6pp/yr over 4.3 years) is too noisy to decide. | `2026-12_rp02c_blocks.md` §4 |
| G | **Weight statement** | The January pre-registration states a **round equity share** at the chosen budget, not the grid optimum, because the frontier interval is about ±7pp. | `2026-12_rp02c_blocks.md` §2 |

## Owner decision on #250 tax levers (2026-12-03) — DECIDED: adopt none until CA Q5

| # | item | decision |
|---|---|---|
| H | **Tax levers** | **None adopted until the CA answers Q5.** Candidate: **a same-day ₹1.25L LTCG reset plus oldest-first harvest for the fund core, worth ≤ 0.5pp/yr, conditional on CA Q5**. The 30-day-gap lever figures are **withdrawn**: the replica gets the opposite sign. **Loss-lot harvest as specified is not legal for MF units**, because units are redeemed oldest-first. Evidence: `diagnostics/research/2026-12_rp04_after_tax.md` §2, §4. |

## Owner decision on #251 (2026-12-03) — DECIDED: card-band reversal withdrawn

| # | item | decision |
|---|---|---|
| I | **Card buy zone** | **2026-12-03 card-band reversal withdrawn; 11-30 rule stands.** The card prints entry..min(high, no-chase), because the signal-week band low can sit at or below the stop (J&K Bank: band low 145.25 < stop 149.75). [#251](https://github.com/kreeshpatel/nifty-satvik/pull/251) was closed unmerged. The follow-up guard (no fill at or below the stop) is [#253](https://github.com/kreeshpatel/nifty-satvik/pull/253): a live tightening, not merged, waiting for the owner's go-ahead. Evidence: `diagnostics/research/2026-12_fill_vs_stop.md`. |

## Owner decision on #253 (2026-12-03) — DECIDED: no fill at or below the card stop, live

| # | item | decision |
|---|---|---|
| J | **No fill at or below the card stop** | **Adopted, live** (owner go-ahead 2026-12-03, merged fd9d61d). It applies from the next fill session: the engine and the record refuse an in-band open at or below the card's stop, "Not filled: open at or below stop", and the order stays live for the rest of the window. It only reduces actions. No live fill was ever affected (0 of 39); the live record rebuilds byte-identical. Evidence: `diagnostics/research/2026-12_fill_vs_stop.md`. Lab replays carry it under the config key `fill_guard = "guard_v1"` ([#255](https://github.com/kreeshpatel/nifty-satvik/pull/255)). |

## Owner decisions of 2026-12-04 — DECIDED

1. **Corporate-action hold: keep the live www release rule for now.** On the #274 truth set it made 0 wrong releases
   in the Nifty 500, and it fails safe (holds) when the listing is unreachable. Neither two-source rule in #274 goes
   live. The owner's words, recorded as given: "0-wrong-release was the wrong pass mark: a wrongly released real CA
   costs accounting accuracy and an unnecessary exit, not money; a crash held as a CA costs real money." Any next
   rule is scored first on crashes held past one weekly close (confirm-or-exit, `feat/ca-confirm-or-exit`, shadow).
2. **0001 paper record moves to the pre-registered monthly rebalance** as a new record version, `xsec_momentum_0001m`
   (engine `RebalanceConfig.execution = "once"`). Its targets are set at the 2026-12-31 close and first traded on the
   first January 2027 session. The as-coded (daily re-trade) record is frozen as labelled history after 2026-12-31.
   Fault register row 31. Open item for the January review: the 70/30 blend's momentum leg still reads the as-coded
   NAV; whether it switches to 0001-m is the owner's call.
3. **Swing engine conformance to `forward/specs/swing_live.md`: deferred** until after the January review (RP-21).

## Owner decisions of 2026-12-06

1. **January recommendation (owner, 2026-12-06): the 70/30 blend's momentum leg moves to 0001-m** (the monthly
   record `xsec_momentum_0001m`, #276). To be adopted at the January review. Until then the blend reads the as-coded
   NAV.
2. **Circuit-lock realism** (#277): new engines run with lock handling ON. Existing engines keep it OFF by default.
   Recorded in CLAUDE.md.
3. **Pre-trade grade** (#278): merged as infrastructure. It is computed silently each scan and is not on the owner
   page. It is labelled "uninformative in backtest (Brier 0.2494 vs base 0.2518)". Factor 4 is sourced from the
   archives bm feed (#266). Factor 7 is unchanged, because the factors were pre-stated.

## January item: the swing scorecard reads "KILL (pre-committed)" (added 2026-12-06, owner) — NO automatic change to calls

**The rule, verbatim** (`forward/prereg.md` §10, amendment v1.5 of 2026-07-03, item 2; the scorecard cites it as
"§10.2"):

> **Pre-committed promote/kill (fixed now, per reviewer):** evaluated at ≥40 closed trades OR 4 quarters,
> whichever first — **promote** if net expectancy > +0.10R AND MaxDD shallower than −25%; **kill** if net
> Sharpe < 0. If activated at review it enters `n_trials` as a real trial and requires retiring a shadow
> book or an explicit cap amendment.

The rule was written for the Path-B practitioner sleeve proposal. `forward/prereg_swing.md` §11.1 and §11.5
(2026-09-27) ratified how the live weekly-swing scorecard reads it: readiness counts closed trades on the uncapped
tracker, and the kill leg reads the raw-return Sharpe (rf = 0) of the capped ₹10L book's daily NAV. Decisions are
taken only on the first trading day of Jan/Apr/Jul/Oct (`forward/prereg.md` §8).

**Inputs, recomputed 2026-12-06** [measured: `results/signals_history_weekly.json`,
`results/portfolio_history_weekly.csv`, `results/issued_calls.json` as of the 2026-12-05 scan]:

| quantity | value | basis |
|---|---|---|
| readiness | 41 closed ≥ 40 → evaluable | uncapped tracker, closed only |
| **kill leg: net Sharpe** | **−1.304** (105 daily NAV rows, 2026-07-06..2026-12-04; NAV 919,583) | capped ₹10L, rf = 0 |
| MaxDD | −14.5% | capped ₹10L, daily |
| expectancy / win rate (published) | −1.28R / 4.9% (2 of 41) | **closed trades only**, uncapped tracker |
| all 67 tracker signals, open marked at the last close | −0.22R / 35.8% wins | designed R (price only) |
| all 43 filled issued calls, open marked at the last close | designed R −0.295 · hybrid R −0.172 · 39.5% wins | net of charges, incl. dividends |
| the same 43, closed (24) / open (19) | hybrid −1.17 / +1.09 | |

- **No computation bug was found.** The −1.28R and 4.9% reproduce exactly. They are closed-only by definition, and
  §11.4 already records that closed-only expectancy and win rate are biased low by construction on a trend book:
  losers stop out fast, while 26 of the 67 tracker trades are still open, most of them in profit.
- **The kill leg does not read them.** It reads the capped book's NAV Sharpe, −1.304, and that reproduces exactly.
- The one correction found in this check is elsewhere: the call record's daily curve and TECHM's dividend
  (fault row 34). It does not touch the scorecard's inputs.

**Conflict to resolve in January.** The scorecard reached readiness at 41 closed trades, 22 weeks after the
2026-07-04 inception. CLAUDE.md and `skills/strategy-lifecycle` set **no forward verdict before 26 weeks**. The two
pre-commitments disagree on whether a verdict may be read now. Until the owner decides at the January review, calls
continue unchanged; the scorecard status is surfaced, not acted on.

**Options for the owner:**
- **(a) Apply §10.2 as written** at the January review. The kill leg is tripped today. Week 26 from inception falls
  on 2027-01-02, one day after the first trading day of January, so the review sits on the 26-week line.
- **(b) Treat the 26-week rule as the binding floor** and read §10.2 at the first review after 2027-01-02 (April),
  unless the owner rules that the January review counts.
- **(c) Amend the kill leg to read a mark-to-market measure.** This would be a relaxation under §10 and would void
  that criterion, restarting its clock.

## Owner decision of 2026-12-08: the scorecard KILL and the 26-week rule are both honoured — January item

**Owner, verbatim:** "Scorecard §10.2 KILL and the 26-week rule are both honoured: swing gets no capital (KILL); calls
continue as a paper record until week 26 (late January 2027), then the record closes per RP-21."

**Week 26, fixed from the record** [measured, `results/issued_calls.json`]: the swing record's first call was issued on
**2026-07-24** (first fill 2026-07-27). Week 26 therefore ends on **2027-01-22**, and the record closes after the
weekly scan of that date. (The paper-book inception, 2026-07-04, would put week 26 at 2027-01-02. The owner's wording
"late January 2027" matches the first-call date, which is used here.)

- No capital goes to the swing system: the §10.2 kill leg is honoured.
- Calls continue unchanged as a paper record through 2027-01-22, so the 26-week forward record is complete.
- After that the record closes per RP-21: the swing system is dropped as a capital strategy, and its code and record
  are kept.
- Nothing in the live scan changes before 2027-01-22. Closing the record is a live change, made in an owner-approved
  PR at that date.
