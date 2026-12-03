# January 2027 review: what we know and what you need to decide

**For the owner. Plain English. Draft of 2026-12-03.** Nothing in this document changes live trading, capital, a rule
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

**A note on item 7** [measured, not yet reconciled]. PR #257 (open, not merged) puts hybrid R on the Research page.
On the same 39 calls it shows −0.29R, against −0.35R here. Its plain R is the record's net-of-all-charges R (−0.475R),
where RP-06 uses −0.498R. The two use different R bases, and the gap is not yet reconciled. Until it is, quote RP-06's
−0.35R.

---

## The decisions

Each item gives:
- the question;
- your options;
- the evidence, with the PR and the file;
- the lead quant's recommendation, where `decisions.md` already has one;
- **what to write to decide it**.

"No recommendation on file" means the lead quant has not yet made one; it is not a hidden "no".

### RP-20 to RP-25

**These six item numbers were not found in any committed file, branch or PR.** The repo defines RP-26 (the drawdown
budget, below) and RP-01 to RP-09 (the November research plan). We could not find what RP-20 to RP-25 refer to.

**What to write:** what each of RP-20 to RP-25 is, so it can be added here before the review.

### RP-26: the drawdown budget for the core

- **Question.** How deep a fall will you accept for the core money? The answer fixes how much of the core is in
  equity.
- **Options**, each with the after-tax return it buys (block 8, full history):
  - **−25%** (the mission's limit): 12.02% a year;
  - **−35%**: 13.86% a year;
  - **−50%**: 16.55% a year.
- **Evidence.**
  - `diagnostics/research/2026-12_rp02c_blocks.md`, line 28.
  - The uncertainty is about ±7, ±9 and ±11 points a year respectively (same file, §2 table).
  - At −25%, a 2008-style year is still expected to cost about −35% (decision E below; same file §1, §3).
- **Recommendation.** None on file for the number itself. On file: the core weights come from this budget, never from
  a "best cell" (decision C, already decided).
- **What to write:** "RP-26: drawdown budget = −25%" (or −35%, or −50%).

### Mission block length (decision E, recommended in PR #247)

- **Question.** Should the −25% test use 8-week blocks, as stated in advance? And should the 2008 replay be written
  down as an accepted stress loss?
- **Options:** adopt · amend.
- **Evidence.**
  - `diagnostics/research/2026-12_rp02c_blocks.md` §1 and §3.
  - Block 26 was stricter, not looser: 11.65% against block 8's 12.02% at −25% (line 29).
- **Recommendation:** adopt block 8. Accept about −35% in a 2008 replay at the −25% budget.
- **What to write:** "E: adopt block 8; accepted stress loss −35%" (or your amendment).

### Equity leg (decision F, recommended in PR #247)

- **Question.** Which index funds make up the equity part of the core?
- **Options:**
  - 50/50 Momentum 50 + Midcap 150 funds;
  - Midcap 150 alone;
  - Momentum 50 alone.
- **Evidence.**
  - Momentum 50's lead over Midcap 150 survives only if its back-test is over-stated by less than 3.65 points a year.
  - The measured live gap, about 6 points a year over 4.3 years, is too noisy to decide.
  - `diagnostics/research/2026-12_rp02c_blocks.md` §4.
- **Recommendation:** 50/50 Momentum 50 + Midcap 150.
- **What to write:** "F: equity leg = 50/50 Momentum 50 + Midcap 150" (or your choice).

### Round equity share (decision G, recommended in PR #247)

- **Question.** Should the pre-registration state a round equity share, rather than the grid's exact optimum?
- **Options:** round share · grid optimum.
- **Evidence.**
  - The frontier is uncertain by about ±7 points (`2026-12_rp02c_blocks.md` §2).
  - At −25% with the 50/50 equity leg, the exact point is 40.7% equity, rounded to 40% (`2026-12_rp04_after_tax.md`,
    line 24).
- **Recommendation:** a round equity share.
- **What to write:** "G: round equity share, X% at the chosen budget".

### 0153: the company engine (sign the pre-registration?)

- **Question.** Do you sign the pre-registration for the company engine? It is the one research route still aimed at
  beating the index.
- **Options:** sign · amend · defer.
- **Evidence.**
  - Pre-registration: `diagnostics/research/preregistry/0153-company-engine.md`.
  - Phase 0 data: `diagnostics/research/2026-11_company_engine_phase0.md` (PRs #218, #221).
  - Sizing default for it: 1.0% hybrid-R risk budget (decision B, decided).
  - Status: `forward/ROADMAP.md`, "Company engine" row, BLOCKED on your signature.
- **Recommendation:** sign (`decisions.md` item 4).
- **What to write:** "0153: sign" (or amend / defer).

### 0154: the drawdown governor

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

### The exploration lane

- **Question.** Do you sign the amendment that allows a counted, limited search for new ideas while the core sits in
  index funds?
- **Options:** sign · amend · defer.
- **Evidence.**
  - `forward/drafts/2027-01/exploration_lane_amendment.md`.
  - It allows a budget of 15 trials per quarter, with kill rules set in advance.
  - No capital goes to anything without 26 weeks on paper.
- **Recommendation:** sign (`decisions.md` item 5).
- **What to write:** "Exploration lane: sign".

### Corporate-action engine: switch from shadow to automatic?

- **Question.** The engine that adjusts prices for splits, bonuses and demergers has run in shadow mode since
  30 November. Should it start applying adjustments on its own?
- **Options:** switch to auto · keep shadow for another quarter.
- **Evidence.**
  - PR #225. Replay recall 99.64%, with 0 false automatic adjustments (`forward/ROADMAP.md`, "Corporate-action
    engine" row).
  - The bar is 4 clean shadow weeks. Week 1 is the 5 December scan.
  - TECHM's 1:1 bonus was confirmed and restated (PR #235).
- **Recommendation:** none on file. The roadmap says the switch is your decision at this review.
- **What to write:** "CA engine: auto" or "CA engine: shadow".

### Index membership: adopt the rebuilt history?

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

### Card and record stop definition

- **Question.** The engine sets its stop from the actual fill price. The card prints a stop from the card's own entry
  price. Should one definition be used everywhere, and which?
- **Options:**
  - keep both as they are;
  - card prints the engine's fill-based stop;
  - engine adopts the card's stop.
- **Evidence.** PR #256, open (`diagnostics/research/2026-12_stop_definition.md`, commit `942e024` on branch
  `research/stop-definition`).
  - Live: the two stops are the same on 35 of 39 filled calls. No live exit would have come in a different week.
  - Backtest, 655 fills: they differ on 247 of 651. An exit would have come in a different week on 39–43 fills (6–7%).
  - Most of those are fills below the card's entry, where the card's stop would have sold earlier.
- **Recommendation:** none. The study is a record and proposes no change.
- **What to write:** "Stop definition: keep both" (or one of the others). Any change to live stops would need its own
  go-ahead.

---

## Items carried from the 20 November draft (`decisions.md` items 0–11)

These are still listed in `decisions.md`, but the findings above change several of them.

| item | status now |
|---|---|
| 0 Expectation (about 15% a year) and 1 core = 60/40 | **Overtaken.** 60/40 fails −25% on 2006–26 (Page 1, item 2). The core is now set by RP-26 plus decisions E, F and G. |
| 2 Swing on paper, 3 0001 on paper | Still open. New evidence: Page 1, items 3 and 4. |
| 6 11% vol-target amendment | Still open. It moves no money while the blend is paper-only. |
| 7 Cash leg | Waits for CA question 6. |
| 8 Candidate gate | Partly decided: deflated Sharpe at the lifetime trial count (decision D). |
| 9 Results gaps, 10 mission wording, 11 reversal | Unchanged; see `decisions.md`. |

Already decided and not on the agenda: A (drawdown scale), B (sizing default), C (weights from the frontier),
D (promotion gate), H (no tax lever until CA Q5), I (card buy zone), and the no-fill-at-or-below-stop guard (#253,
recorded as decision J in PR #256).

**Count of decisions in this pack: 13.**
1. RP-20..RP-25: supply the definitions (one item).
2. RP-26.
3. E.
4. F.
5. G.
6. 0153.
7. 0154.
8. The exploration lane.
9. The CA engine.
10. Membership.
11. The stop definition.
12. Carried items 2 and 3 (swing and 0001 on paper).
13. Carried item 6 (vol-target amendment).
