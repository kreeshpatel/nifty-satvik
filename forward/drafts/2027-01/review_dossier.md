# January 2027 review: what we know and what you need to decide

> **Superseded 2026-12-26** by [`forward/owner/january-2027-review.md`](../../owner/january-2027-review.md), the decision pack to answer. This file stays as background.

**For the owner. Plain English. Draft of 2026-12-03, revised the same day with RP-20..RP-26 and the hybrid R reconciliation.** Nothing in this document changes live trading, capital, a rule
or a count. No decision here is made until you write it down, naming the item. Every number has its source next to it
(a committed file, and the pull request (PR) that added it). There is no new analysis in this document.

Standing counts today: **screens 25 · sealed opens 4 · n_trials 3** (`diagnostics/research/n_trials.json`,
`diagnostics/research/label_screen_ledger.md`).

The previous, longer facts-only version of this dossier (2026-11-20) is in git history: `git show
03734a4:forward/drafts/2027-01/review_dossier.md`. The one-page decision table with the lead quant's earlier
recommendations is `forward/drafts/2027-01/decisions.md`.

---

## Page 1: what we now know

1. **An index-fund core held to a −25% drawdown earns about 12% a year after tax, give or take about 7 points.** The
   "−25%" is measured the way you chose on 2 December: the 95th-percentile drawdown over 156-week periods, using
   weekly data resampled in 8-week blocks. At that limit the best mix earns 12.02% a year after tax. The range of
   plausible values is about ±7 percentage points, because 20 years of history is short.
   (`diagnostics/research/2026-12_rp02c_blocks.md`, line 28 and §2 table; PR #247)
2. **The 60/40 index/arbitrage mix recommended in November fails the −25% limit once 2008 is included.** On 2017–26
   it looked fine. On 2006–26 it earns 14.35% a year after tax, but its 95th-percentile drawdown is about 40%, and it
   fell 50.5% in a replay of 2008. (`diagnostics/research/2026-12_rp02b_weekly.md` §2 and the replica table)
3. **None of our own trading books beats simply holding its matching index fund, after tax.** Over 2017–26,
   momentum 0001 trails its fund by 2.6 points a year, with a range of −12.3 to +5.1. Over 2019–24 the swing book
   trails by 11.0 points a year, with a range of −28.0 to +2.3. (`diagnostics/research/2026-12_rp04_after_tax.md`,
   addendum §6, rows "D3 vs D0" and "D4 vs D0"; PR #250)
4. **At equal risk, the swing book trails the fund core, and that shortfall is not luck.** Scaled to the same risk as
   the fund core, swing is 5.6 points a year behind, with a range of −11.1 to −1.0. That whole range is below zero.
   Momentum 0001 is 2.1 points behind (−5.0 to +0.8), which could still be noise. (same file, addendum rows "D3/D4 at
   D1's risk")
5. **No candidate passes the promotion test.** We count every idea tried over the programme's life (141 trials). On
   that basis, **0 of 51** candidate strategies pass the deflated-Sharpe test. The best, 0148, scores 0.80. The live
   swing configuration 0038 scores 0.30. (`diagnostics/research/2026-12_index_sleeve.md`, DSR table, line 198)
6. **Tax tricks are worth half a point a year at most, and none is adopted yet.** The one candidate is a same-day sell
   and buy-back that uses the ₹1.25 lakh yearly long-term-gains allowance. It is worth at most 0.5 points a year, and
   only if the chartered accountant (CA) confirms it (question 5). (`forward/drafts/2027-01/decisions.md` item H;
   `diagnostics/research/2026-12_rp04_after_tax.md` §2, §4)
7. **The live calls have lost a little, measured fairly.** Across all 39 filled calls, the average result is
   **−0.35R in "hybrid R"**. Hybrid R stops a tiny stop distance from inflating a loss. In plain R the average is
   −0.50R. Measured against the Midcap 150 index over the same days, the average is +0.10R.
   (`diagnostics/research/2026-12_rp06_post_trade.md`, addendum table line 144; PR #249)
8. **The process was followed.** 20 of the first 22 closed calls followed every rule and still lost. Corrected for one
   data artifact, it is all 22. The losses are an outcome problem, not a discipline problem.
   (`2026-12_rp06_post_trade.md`, lines 24–28 and 100)
9. **Most of the loss came from the market and from overnight gaps.** Of the loss on the 21 losing calls, 70.3% is
   the market's own fall over the same days. 42.5% is price gapping through the stop before the order could fill.
   These shares overlap; they are not meant to add to 100%. CHOLAFIN alone lost 3.53R to a gap.
   (`2026-12_rp06_post_trade.md`, line 57 table and line 62)
10. **Two new safety guards are live.**
    - From 7 December, pre-trade checks refuse names under exchange surveillance (GSM, long-term ASM stage II or
      higher), trade-to-trade names, and names locked at their upper price limit. (PR #238; `forward/ROADMAP.md`
      Execution row)
    - From the next fill session, the engine will not buy at or below the card's stop. (PR #253, merge `fd9d61d`;
      `diagnostics/research/2026-12_fill_vs_stop.md`)

**Correction (2026-12-03): the −0.29R quoted here for PR #257 is withdrawn.** It came from a local re-run of the scan
on a different price cache, not from the committed record. On the committed record (as of 2026-11-27), #257's own
basis gives **−0.32R** (headline population below). [measured, `diagnostics/research/2026-12_hybrid_reconciliation/reconciliation.json`]

**Hybrid R reconciliation, the 39 filled calls, as of 2026-11-27** (mean R per call) [measured,
`diagnostics/research/2026-12_hybrid_reconciliation/reconciliation.json`, built by
`pipelines/diagnostics/diag_hybrid_reconciliation_2026_12.py` with `scripts/call_metrics.hybrid_reconciliation`]:

| calls | n | designed, gross | designed, net | hybrid, gross | hybrid, net |
|---|---|---|---|---|---|
| closed | 22 | −1.384 | −1.504 | −0.974 | −1.050 |
| open (marked, with recorded partial exits) | 17 | +0.473 | +0.629 | +0.307 | +0.437 |
| all filled | 39 | −0.575 | −0.574 | −0.415 | −0.402 |
| headline population (calls not excluded from the averages) | 27 | −0.593 | −0.573 | −0.355 | −0.320 |
| RP-06's own basis (open calls marked without partial exits) | 39 | −0.498 | — | −0.351 | — |

**Why RP-06 says −0.35 and the Research headline (#257) says −0.32.**
- RP-06's −0.35 is hybrid R on a designed-gross basis. Closed calls use the ledger R before statutory charges. Open
  calls are marked at the last close without their partial exits.
- #257's figure is hybrid R on the net basis (all charges, incl. dividends). It covers only the 27 calls not excluded
  from the averages: corporate action pending, or partial exits unrecorded.
- The closed calls agree exactly (−0.974 in both). The whole gap is the open calls' marking and the population.

---

## The decisions

Each item gives:
- the question;
- your options;
- the evidence, with the PR and the file;
- the lead quant's recommendation;
- **what to write to decide it**.

"No recommendation on file" means the lead quant has not made one; it is not a hidden "no". RP-20..RP-26 are defined in
your project research plan, which is not in the repo. Their wording here and in `forward/ID_GLOSSARY.md` is your summary
of 2026-12-03.

### 1. RP-20: adopt the index core with arbitrage ballast

- **Question.** Should the core money go into index funds plus an arbitrage fund, with the weights read off the RP-02
  frontier at your drawdown budget (RP-26)?
- **Options:**
  - adopt, as recommended below;
  - adopt with a different equity leg or share;
  - do not adopt (status quo).
- **Recommendation: yes.**
  - Equity leg: 50/50 Momentum 50 + Midcap 150 index funds.
  - A **round 40% equity**, the rest in the arbitrage fund.
  - The quality / low-volatility sleeve is not adopted.
- **Evidence.**
  - At 40% equity on 2006–26 (design D1): weekly p95 drawdown 24.7%, under the −25% limit by 0.3 points. The 2008
    replay is −35.0%. After tax: 11.37% a year (2006–26) and 11.94% (2017–26).
    (`diagnostics/research/2026-12_rp04_after_tax.md`, line 158 and the D1 rows; PR #250)
  - The −25% point is 40.7% equity, rounded to 40% (same file, line 24).
  - The equity leg (decision F) and the round share (decision G) come from PR #247
    (`diagnostics/research/2026-12_rp02c_blocks.md` §2, §4).
  - Quality / low-vol adds at most about 0.15 points a year. Its back-tests run hot, and it correlates 0.85–0.98 with
    the other legs in crashes. (`diagnostics/research/2026-12_index_sleeve.md`, line 268 and the crash table, line 171)
- **What to write:** "RP-20: adopt; 50/50 Momentum 50 + Midcap 150; 40% equity; no quality sleeve".

### 2. RP-21: drop the swing system as a capital strategy

- **Question.** Should the weekly pullback swing system stop being a candidate for capital? Its code and forward
  record would be kept.
- **Options:** drop as a capital strategy (keep code and record) · keep it as a capital candidate.
- **Recommendation: drop.**
- **Evidence.**
  - At equal risk, after tax, it trails the fund core by **−5.6 points a year [−11.1, −1.0]**. The whole range is below
    zero. (`2026-12_rp04_after_tax.md`, addendum line 196; PR #250)
  - Its entries are close to random: the 2017-start run scores Sharpe 1.70 on 2019–24 against the live book's 1.03 on
    the same dates, so path dominates. (PR #231; `decisions.md` item 2)
- **What to write:** "RP-21: drop swing as a capital strategy; keep code and record".

### 3. RP-22: 0001 and the blend become paper challengers only

- **Question.** Should in-house momentum 0001 and the 70/30 blend run on paper only, as challengers to the core?
- **Options:** paper challengers · retire · keep as capital candidates.
- **Recommendation: yes, paper challengers.**
- **Evidence.**
  - 0001 trails the Momentum 50 fund at equal exposure by −2.6 points a year after tax [−12.3, +5.1].
    (`2026-12_rp04_after_tax.md`, addendum line 182; PR #250)
  - 0001's full-run alpha t is 0.44 against a 3.57 hurdle. (`decisions.md` item 3; the previous dossier §1 at `03734a4`)
- **What to write:** "RP-22: 0001 and the blend paper-only".

### 4. RP-23: the company engine stays on paper; sign 0153

- **Question.** Do you sign pre-registration 0153 for the company engine (sleeve C), with its kill tests, on paper
  only?
- **Options:** sign · amend · defer.
- **Recommendation: yes, sign.** (`decisions.md` item 4)
- **Evidence.**
  - Pre-registration: `diagnostics/research/preregistry/0153-company-engine.md`.
  - Phase 0 data: `diagnostics/research/2026-11_company_engine_phase0.md` (PRs #218, #221).
  - Default sizing: the 1.0% hybrid-R risk budget (decision B, decided).
  - `forward/ROADMAP.md`, "Company engine" row: BLOCKED on your signature.
- **What to write:** "RP-23: sign 0153; paper only".

### 5. RP-24: replace the 35% CAGR aspiration

- **Question.** Should the old 35%-a-year aspiration be replaced by the mission's test: beat the index after cost and
  tax, within the drawdown limit?
- **Options:** replace · keep both.
- **Recommendation: yes, replace.**
- **Evidence.**
  - Along the frontier, each extra point of drawdown buys only about 0.17–0.18 points of after-tax CAGR: 12.02%,
    13.86% and 16.55% at −25%, −35% and −50% [inferred from `2026-12_rp02c_blocks.md`, line 28].
  - 35% is not on the frontier at any budget.
- **What to write:** "RP-24: replace the 35% aspiration with the mission's after-tax beat".

### 6. RP-25: surveillance vetoes on every sleeve

- **Question.** Should the GSM/ASM vetoes apply to every sleeve now, with a pledge-rise veto once a pledge data feed
  exists?
- **Options:** yes · swing only (today's state).
- **Recommendation: yes.**
- **Evidence.**
  - The pre-trade refusals (GSM any stage, long-term ASM stage II or higher, trade-to-trade, upper-limit lock) are live
    on the swing book (PR #238; `tests/test_pretrade_refusal.py`).
  - Dating (owner, 2026-12-03): **approved to apply from the 2026-12-05 scan; the first fill session affected is
    2026-12-07** (`forward/ROADMAP.md`, "effective 2026-12-07").
  - There is no pledge feed yet.
- **What to write:** "RP-25: GSM/ASM vetoes on every sleeve; pledge veto when the feed exists".

### 7. RP-26: the drawdown budget

- **Question.** Keep the −25% weekly p95 limit, or move to −35% or −50%?
- **Options**, each with its after-tax return (block 8, full history):
  - **−25%**: 12.02% a year;
  - **−35%**: 13.86% a year;
  - **−50%**: 16.55% a year.
  - The uncertainty is about ±7, ±9 and ±11 points respectively.
  - Source: `2026-12_rp02c_blocks.md`, line 28 and §2.
- **Recommendation: keep −25%.** State the 2008 replay (about −35%) as the accepted stress loss, using 8-week blocks
  as pre-stated (decision E, PR #247; `2026-12_rp02c_blocks.md` §1, §3).
- **What to write:** "RP-26: keep −25%; block 8; accepted stress loss −35%".

### 8. 0154: the drawdown governor

- **Question.** Should a drawdown governor (cut exposure after a fall) be written up and pre-registered as a trial?
- **Options:** draft the pre-registration for the next review · drop.
- **Evidence.**
  - Named in `forward/ROADMAP.md` (Risk manager row) and listed as TODO ("Sizing engine and drawdown governor as
    trials").
  - No pre-registration file exists yet.
  - The stop study cites it as the existing route for "size by regime" ideas (`diagnostics/research/2026-12_stop_forensics.md`,
    line 205).
- **Recommendation:** none on file.
- **What to write:** "0154: draft" or "0154: drop".

### 9. The exploration lane

- **Question.** Do you sign the amendment that allows a counted, limited search for new ideas while the core sits in
  index funds?
- **Options:** sign · amend · defer.
- **Evidence.**
  - `forward/drafts/2027-01/exploration_lane_amendment.md`.
  - It allows a budget of 15 trials per quarter, with kill rules set in advance.
  - No capital goes to anything without 26 weeks on paper.
- **Recommendation:** sign (`decisions.md` item 5).
- **What to write:** "Exploration lane: sign".

### 10. Corporate-action engine: switch from shadow to automatic?

- **Question.** The engine that adjusts prices for splits, bonuses and demergers has run in shadow mode since
  30 November. Should it start applying adjustments on its own?
- **Options:** switch to auto · keep shadow for another quarter.
- **Evidence.**
  - PR #225. Replay recall 99.64%, with 0 false automatic adjustments (`forward/ROADMAP.md`, "Corporate-action
    engine" row).
  - The bar is 4 clean shadow weeks. Week 1 is the 5 December scan.
  - TECHM's 1:1 bonus was confirmed and restated (PR #235).
- **BLOCKER (added 2026-12-03, feed diagnosis).** On 2026-12-03 the scan's runner (GitHub Actions) was refused
  (HTTP 403) by www.nseindia.com, which serves the engine's first announcement source (the corporate-actions
  listing API). Diag-feed-probe run 47246953524 measured this; the 2026-11-29 probe had reached it. The archive-host
  bc file, the bhavcopy gap and the vendor signal still reach the engine. So every shadow week from 5 December is
  likely measured on ONE announcement source [inferred]. The two-source ratio cross-check (a disagreement leads to
  HOLD) cannot fire, and the live GENUINE_MOVE release, which needs the listing API, fails safe: holds stay. Before
  "auto", either accept a bc-file-only shadow record, or restore a second source (owner route (iii), a Fly fetcher
  in Mumbai, is [unverified]) and count clean weeks from then.
- **Recommendation:** none on file. The roadmap says the switch is your decision at this review.
- **What to write:** "CA engine: auto" or "CA engine: shadow".

### 11. Index membership: adopt the rebuilt history?

- **Question.** Should the engine and studies switch to the rebuilt point-in-time Nifty 500 membership file?
- **Options:**
  - adopt for studies only;
  - adopt for studies and the live engine;
  - leave as data only.
- **Evidence.**
  - The rebuilt file is merged as data only (PR #237).
  - The 2016–18 backfill (PR #240, open) lifts coverage from 91.7% to 99.8%.
  - 2,203 member-months in 2017–18 change.
  - `forward/ROADMAP.md`, "PIT Nifty 500 membership rebuild" row.
- **Recommendation:** none on file.
- **What to write:** "Membership: adopt for …".

### 12. One stop rule everywhere (card stop vs engine fill-based stop)

- **Question.** The engine sets each stop from the actual fill, max(band low, 0.9 × fill). The card and the record use
  the card's stop, max(card stop, 0.9 × fill). Should one rule be used everywhere, and which?
- **Options:**
  - keep both as they are;
  - the card prints the engine's fill-based stop;
  - the engine adopts the card/record stop (a live change, needing its own go-ahead).
- **Evidence.**
  - Exit counts: PR #256, merged as a research record (`diagnostics/research/2026-12_stop_definition.md`).
    - Live: the two stops are equal on 35 of 39 calls, and no live exit would have come in a different week.
    - Backtest: they differ on 247 of 651 fills, and an exit would have come in a different week on 39–43 of 655.
  - Whole-book effect: the card-stop backtest (`diagnostics/research/2026-12_card_stop_backtest.md`, PR on
    `research/card-stop-backtest`, PR #259, not merged).
    - On 2017-24 the card rule does better: 24.17% against 19.60% after tax.
    - On 2019-24 the engine rule does better: 20.09% against 18.02%.
    - Over 20 perturbed paths the difference is inside path noise: median Sharpe 1.248 against 1.172, with the
      paired delta running from −0.32 to +0.59.
    - So performance does not decide this item; integrity and simplicity can.
- **Recommendation:** none on file. Both studies are records; neither proposes a change.
- **What to write:** "Stop rule: keep both" (or one of the others).

### 13. 11% vol-target amendment (carried item 6)

- **Question.** Sign the amendment that sets the paper blend's volatility target to 11%?
- **Options:** sign · drop.
- **Recommendation:** sign, low stakes. It moves no money while the blend is paper-only. (`decisions.md` item 6;
  `forward/drafts/2026-11-18_amendment_blend_vt11_DRAFT.md`)
- **What to write:** "Vol-target 11%: sign" or "drop".

---

## Items from the 20 November draft (`decisions.md` items 0–11)

| item | status now |
|---|---|
| 0 Expectation (about 15% a year) and 1 core = 60/40 | **Overtaken.** 60/40 fails −25% on 2006–26 (Page 1, item 2). Replaced by RP-20 and RP-26. |
| 2 Swing on paper, 3 0001 on paper | Replaced by RP-21 and RP-22. |
| 4 Sign 0153, 5 exploration lane | Items 4 (RP-23) and 9 above. |
| 6 11% vol-target | Item 13 above. |
| 7 Cash leg | Waits for CA question 6. |
| 8 Candidate gate | Partly decided: deflated Sharpe at the lifetime trial count (decision D). |
| 9 Results gaps, 10 mission wording, 11 reversal | Unchanged; see `decisions.md`. |

Already decided and not on the agenda:
- A: drawdown scale;
- B: sizing default;
- C: weights from the frontier;
- D: promotion gate;
- H: no tax lever until CA Q5;
- I: card buy zone;
- J: no fill at or below the stop, live (#253).

**Count of decisions in this pack: 13** (items 1–13 above).
