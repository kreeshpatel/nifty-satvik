# January 2027 review: the decision pack

**For the owner. Written 2026-12-26. Docs only: nothing here changes a trade, spends a test run or moves money.**
- **Standing counts:** screens 25 · sealed opens 4 · n_trials 3. Lifetime N = 141 (`nq.validation.dsr.lifetime_n_trials()`: 138 before the reset plus 3).
- **This pack replaces** `forward/drafts/2027-01/review_dossier.md` (2026-12-03) and
  `forward/drafts/2027-01/decisions.md` (2026-11-20). Those stay as the background record.
- **How to use it:** each page is one decision, with what we recommend, the evidence (ids and files), what happens
  if you say yes or no, and the exact words to reply. Reply with the words in **bold quotes**, one item per line.
  Anything you do not answer stays as it is today.
- **Labels:** [measured] means read from a committed file; [inferred] means our judgement; [proposed] means a new
  suggestion that is not in the repo yet.

**Words used here** (besides the owner guide §7):

| Word | Meaning |
|---|---|
| Test run (trial) | One counted try at a strategy; every one is counted so lucky results can be discounted |
| Screen | A cheap first check of an idea, also counted |
| Sealed open | Using the locked-away 2024–26 data once, for a final check |
| Sharpe | Return per unit of ups and downs; above 0 means it earned more than it wobbled |
| Alpha t | How sure we are a strategy beats its benchmark; our bar is 3.57 |
| Tracking error | How far an index fund drifts from its index |
| Second-person check (blind replica) | A fresh agent rebuilds a number from the written rules alone |
| Block length | How many weeks are kept together when shuffling history to simulate bad periods |
| Arbitrage fund | A low-risk fund taxed like equity, used as the safe part |
| STCG | Short-term capital-gains tax, due when you sell within a year |
| Kelly ceiling | A mathematical upper limit on how much to bet |

**Order matters.** J1 (drawdown cap) comes first, because J2, J7 and J12 depend on it. J3 (swing) comes next,
because J4 and J5 depend on it.

| # | Decision | Recommendation |
|---|---|---|
| J1 | RP-26 drawdown cap | keep −25% |
| J2 | RP-20 fund-core weights | 40% equity (half Momentum 50, half Midcap 150), 60% arbitrage fund |
| J3 | RP-21 swing book | drop as a money strategy; keep code and record |
| J4 | 0155 stop floor | only if swing is kept; otherwise stays parked |
| J5 | RP-22 challengers to paper | 0001-m on paper; retire the 70/30 blend record |
| J6 | RP-23 / 0153 company engine | fix two contradictions first, then sign; paper only |
| J7 | 0154 drawdown governor | do not sign as drafted; redraft for the fund core or park |
| J8 | RP-25 vetoes | yes, inside 0153 and a new 0001-m version only |
| J9 | Corporate-action engine on automatic | not yet; stay in shadow until 4 clean weeks are counted |
| J10 | Membership history adoption | studies only, after a second-person check |
| J11 | One frontend | keep `frontend/`, archive `frontend2/` |
| J12 | CLAUDE.md mission text | rewrite to match J1–J3 |
| J13 | Exploration lane | sign after J1–J2 |
| J14 | RP-09 stage 2 repo tidy-up | yes, archive before delete |
| P | PILOT money step for the fund core | exception and start rule DECIDED (2026-12-26); amount and tests: ₹2,00,000 in J2's weights, three monthly parts [proposed] |

---

## J1. RP-26: how deep a fall you accept (−25%, −35% or −50%)

**Recommendation: keep −25%** (block length 8 weeks), and write down the 2008 replay (about −35%) as the stress
loss you accept.

**Evidence** (RP-26; `diagnostics/research/2026-12_rp02c_blocks.md:28, 83-85, 66-68, 153-155, 172`):

| cap (weekly p95 fall) | after-tax return a year | 2008 replay | 2020 replay | bootstrap noise |
|---|---|---|---|---|
| −25% | **12.0%** | −35.1% | −13.3% | ±7.0pp |
| −35% | **13.9%** | −49.2% | −19.4% | ±9.1pp |
| −50% | **16.6%** | −65.2% | −26.4% | ±11.2pp |

- **Your numbers are confirmed** [measured]: 12.02 / 13.86 / 16.55%. A second-person rebuild got 14.09% at −35%,
  1.7% away.
- **What a deeper fall buys.** Each extra point of fall buys about 0.17 points of return a year, which is far
  smaller than the ±7–11 point noise [inferred].
- **Caution 1.** The 12.0% belongs to the best mix on the test grid, which includes quality / low-volatility funds.
  The mix we recommend in J2 (no quality fund) earns **11.37%** after tax over 2006–26, with p95 24.7% and a 2008
  replay of −35.0% (`diagnostics/research/2026-12_rp04_after_tax.md:158`) [measured].
- **Caution 2.** The block-length choice alone moves the −25% figure from 10.7% to 12.8% (`rp02c_blocks.md:172`).

**If yes:** the mission's −25% stands and J2's weights are set from it.

**If no (−35% or −50%):** the mission text, the 0153 success test, 0154 and J2's weights must all be rewritten
before any money moves. A 2008-type year would then cost half to two-thirds of the portfolio (−49% / −65%).

**Reply to approve:** **"J1: keep the −25% cap, block 8; accept about −35% in a 2008 replay as the stress loss."**
(Other choices: "J1: −35% cap" or "J1: −50% cap".)

---

## J2. RP-20: the fund-core weights and the equity part

**Recommendation:**
- **40% equity**, split half Nifty Midcap150 Momentum 50 and half Nifty Midcap 150 index fund;
- **60% arbitrage fund**;
- **no quality fund**.

This is design D1, already running on paper. Pre-register the rounded equity share before money moves.

**Evidence** (RP-20):
- **Paper book.** D1 has run on paper since 2026-12-07 on ₹10L, status GREEN, worth ₹9,95,810 on 2026-12-24
  (`results/core_paper_book.json`) [measured].
- **Where 40% comes from.** The −25% point for half-and-half Momentum 50 and Midcap 150 is 40.7% equity, rounded to
  40% (`diagnostics/research/2026-12_rp04_after_tax.md:24`) [measured].
- **Why half-and-half.** Momentum 50 ties Midcap 150 only if its pre-2022 back-test is cut by 3.65 points a year.
  Its live record so far trails by 6.0 points a year over 4.3 years (`rp02c_blocks.md:108-118`) [measured].
- **Why no quality fund.** A quality / low-volatility fund adds at most 0.15 points a year, and it falls together
  with the others in crashes (correlation 0.85–0.98, `diagnostics/research/2026-12_index_sleeve.md:171,268`) [measured].

**If yes:**
- the paper book loses its PROVISIONAL label;
- the 40% share is written into a pre-registration (a fixed weight, not a strategy test, so no test run is counted [inferred]);
- D1 becomes the candidate for the PILOT step (page P).

**If no:**
- core money stays undecided;
- the plain 60/40 default fails −25% on 2006–26 (p95 35.9% at block 8, 2008 replay −50.5%; mind-map ST-01).

**Reply to approve:** **"J2: adopt D1: 40% equity, half Momentum 50 and half Midcap 150, 60% arbitrage, no quality
fund; pre-register the 40%."**

---

## J3. RP-21: the swing book (its kill test fired: read 2026-12-05, committed 2026-12-08)

**Recommendation: drop swing as a money strategy.** Keep the code and the record. Let the calls run as a paper
record to week 26 (2027-01-22), then close the record in its own PR.

**Evidence** (RP-21):
- **The kill test.** It is "kill if net Sharpe is below 0, readable at 40 or more closed trades"
  (`forward/prereg.md:151-153`, §10.2).
- **When it fired.** Read in the 2026-12-05 scan and first committed on 2026-12-08 (commit fa093653): Sharpe −1.304 at
  41 closed trades. On 2026-12-26 it reads
  −1.434 at 44 closed trades, with the ₹10L book at ₹9,00,960 (`results/weekly_review_scorecard.json`) [measured].
- **At equal risk,** swing trails the fund core by −5.6 points a year [−11.1, −1.0]
  (`diagnostics/research/2026-12_rp04_after_tax.md:196`) [measured].
- **You already decided this.** On 2026-12-08: no capital for swing, calls continue as a paper record to week 26,
  then the record closes (`forward/drafts/2027-01/decisions.md:207-218`). January only makes it formal.
- **Caveat.** The §10.2 rule was written for a different candidate than the live book; that gap was accepted
  through `prereg_swing.md` §11.

**Owner confirmed 2026-12-26: no real money follows the swing calls; swing is paper only.**
- The ₹10L book is a paper book (`forward/owner/owner-guide.md:33`).
- ADR-0020's wording, live swing "at PILOT" with "capital unchanged"
  (`docs/decisions/0020-strategy-lifecycle-operating-model.md:72,104,111`), means a stage label, not money.

**If yes:** no swing money. The calls keep publishing until 2027-01-22. Then a separate PR stops them and closes
the record; it needs your named go-ahead because it changes what goes out. J4 and the 70/30 blend in J5 fall away.

**If no:** swing stays as a paper book against a kill test that has already fired. J4 (0155) comes back for
signing.

**Reply to approve:** **"J3: drop swing as a money strategy; keep code and record; close the record after
2027-01-22 in its own PR."** (That no real money is in swing is already recorded.)

---

## J4. 0155: stop floor (only if swing is kept)

**Recommendation: if J3 is yes, no action** — 0155 stays an unsigned, parked draft.

**Evidence** (RP-37; `diagnostics/research/2026-12_rp37_stop_floor/RESULTS.md`):
- Tight stops cause faster stop-outs, but there is no proven extra loss (within-week p 0.42; the 2017–24 closed-trade
  gap is 0.05R) [measured].
- A stop-out costs about 1.3R hybrid (`RESULTS.md:128`), and future sizing budgets use 1.3R [measured].

**Your choices already recorded** (2026-12-25): if revived, cap the stop at 10%, spend 4 test runs (the counter goes 3→7,
lifetime 141→145), and open sealed data only if it passes.

**Housekeeping:** `forward/owner/research-plan.md:21` still says 1.45R per stop-out. It should say 1.3R; fixed
after your word on this page.

**If swing is kept and you sign:** 4 test runs are spent (the counter goes 3→7). **If not signed:** nothing changes.

**Reply:** **"J4: 0155 stays parked; change the research plan to 1.3R."** (Only if J3 was no: "J4: sign 0155 as
recorded".)

---

## J5. RP-22: challengers to paper

**Recommendation:**
- keep **0001-m** (the monthly version of 0001) on paper; it records from January 2027 (#276);
- **retire the 70/30 blend's record** and keep its history. If swing goes (J3), the blend has no swing leg left.

At most two challengers at a time (`forward/owner/owner-guide.md:107`).

**Evidence** (RP-22):
- 0001's alpha t is 0.44 against a 3.57 bar.
- 0001 trails the Momentum 50 fund by −2.6 points a year (−3.5 [−12.3, +5.1] on the other measure in the same row) (`diagnostics/research/2026-12_rp04_after_tax.md`,
  D3 row) [measured].

**If yes:** one challenger on paper, no money, no test run. **If no:** the blend keeps a record with a missing leg,
and it cannot be judged.

**Reply to approve:** **"J5: 0001-m to paper; retire the 70/30 blend record, keep its history."**

---

## J6. RP-23 / 0153: signing the company engine

**Recommendation: fix two contradictions first, then sign. Paper only.**
1. 0153's success test is "beats 60/40" (`diagnostics/research/preregistry/0153-company-engine.md:96`). 60/40 fails
   on long history (J2), so the benchmark should be the adopted fund core.
2. A second, different kill test sits in `forward/owner/research-plan.md:111` (DSR > 0 at 95%, t > 3, 12 months of
   paper beating the Momentum 50 TRI). Keep one.

**Also open:** amendment 0153-A1 (#284) is unsigned, and the L1 power check is unfinished
(`forward/owner/record.md:26`).

**Cost of signing:**
- 1 test run (n_trials 3→4);
- 6 screens (25→31) (`0153-company-engine.md:90-91`);
- later, one sealed open for the 2024-07..2026-06 holdout.

**If yes:** we write the amendment, you sign it, and it runs on paper. **If no:** the company engine stays a design.

**Reply to approve:** **"J6: amend 0153 (benchmark = the adopted fund core, one kill test), then bring it back for
signing."**

---

## J7. 0154: drawdown governor

**Recommendation: do not sign as drafted.** Redraft it for the fund core, or park it.

**Evidence:**
- **Not on main.** 0154 sits on branch `research/0154-capital-governor`, which is not on main.
- **More than its name says.** It is a capital governor: an allocator, a Kelly ceiling, and cut-backs at −10 / −15 /
  −20%.
- **Built for a design that is gone:** 0001 plus swing with a 60/40 core.
- **On a fund core, a drawdown cut-back is market timing.** That is close to KILL-09 (regime gates). Selling funds
  on a fall also triggers short-term capital-gains tax (IDEA-19). This sets priority; it is not a closure.

**If redraft:** it comes back after J1/J2, and costs 1 test run when signed. **If park:** nothing is spent.

**Reply:** **"J7: park 0154."** or **"J7: redraft 0154 for the fund core."**

---

## J8. RP-25: vetoes (skip a stock on known red flags)

**Recommendation: yes, but only where a veto can act.** Put it inside 0153's amendment (J6) and a new 0001-m
version. Index funds cannot skip stocks.

**Evidence:**
- Live on swing entries since 2026-12-07 (#238) [measured].
- There is no pledge data feed yet.
- Adding vetoes to 0001-m changes its frozen rules, so it needs a new record version.

**If yes:** vetoes are written into both rule sets before they run. **If no:** vetoes stay on swing only, and swing
ends at J3.

**Reply to approve:** **"J8: vetoes into 0153's amendment and a new 0001-m version."**

---

## J9. Corporate-action engine on automatic

**Recommendation: not yet.** Stay in shadow until 4 clean shadow weeks are counted and committed.

**Evidence:**
- Shadow since 2026-11-30: 99.64% replay recall and 0 false automatic adjustments (`forward/ROADMAP.md:83`) [measured].
- The 12-03 blocker looks cleared: the 12-24 run reads "ok, 130 rows" (`results/ca_shadow.json`) [measured].
- No clean-week count has been committed.
- Version v2-final (#286) scored 94% on the hand-check against your 100% condition.

**If yes now:** a live change made without the count your own rule asks for. **If wait:** we commit the clean-week
count, and it comes back with the number.

**Reply:** **"J9: keep the corporate-action engine in shadow; bring back the clean-week count."**

---

## J10. Adopting the membership history

**Recommendation: use it for studies only** (0153, 0001), after a second-person check. Not for the live engine.

**Evidence:**
- #237 is merged as data only.
- #240 is open and marked "not to merge": coverage 91.7% → 99.76%, and the 2017 base rate 5.99% → 5.77%. Its own
  text says a second-person check (blind replica) is "required before any switch" [measured].

**If yes:** run the check, then switch the studies. **If no:** studies keep the 91.7% coverage.

**Reply to approve:** **"J10: blind-check #240, then use it for studies only."**

---

## J11. One frontend

**Recommendation: keep `frontend/`** (live on Vercel, 18 commits since November including #304–#314), and **move
`frontend2/`** (an older rebuild with no recent work) into the archive.

**Evidence:** `forward/owner/system-blueprint.md:80,98` [measured]. `frontend2/` has its own `vercel.json`, so it may
have a separate deployment; we check that before the archive PR, and if one exists the PR also stops it, which needs
your word [assumed: unchecked].

**If yes:** one PR moves `frontend2/` to the archive. **If no:** two frontends stay.

**Reply to approve:** **"J11: archive frontend2, keep frontend."**

---

## J12. Updating the mission text in CLAUDE.md

**Recommendation: rewrite it after J1–J3,** in one PR that you approve word by word. Changes needed:
1. **"worst drawdown no deeper than −25%" → "weekly p95 fall no deeper than −25% (block bootstrap); a 2008-type
   replay of about −35% is accepted"**, per J1. "Worst" contradicts the rule the repo actually uses.
2. **"The target system is the 70/30 momentum/swing blend at a 15% volatility target" → "The core is the D1 fund
   portfolio; strategies are challengers on paper"**, per J2, J3 and J5.
3. **"core capital goes into the index fund" → "core capital goes into the D1 funds"**: three funds, not one.
4. **Fold in RP-24** (drop the 35% aim), which appears nowhere in CLAUDE.md today.

**Where this was discussed:**
- `forward/owner/testing-workflow.md:56`;
- `forward/owner/research-plan.md:83,85`;
- `forward/drafts/2027-01/decisions.md:19`;
- mind-map MIS-01.

**If yes:** a PR with the exact new wording; CLAUDE.md is protected, so it needs your word on that PR too. **If
no:** the mission keeps naming a blend that no longer exists.

**Reply to approve:** **"J12: draft the new mission text for my approval."**

---

## P. PILOT money step for the fund core

**Owner decision, 2026-12-26 (recorded):**
- **The 26-week paper exception is accepted for the fund core ONLY.** That means index and arbitrage funds, with no
  in-house strategy in it.
- **The 26-week rule stays for every other strategy,** including 0001-m, 0153 and anything from the exploration lane.
- **Start date:** the first month after your CA answers Q6 (does the arbitrage fund keep equity tax status?).
- **Still to approve in January:** the amount, the weights (J2) and the five tests below. They remain [proposed].
  No money moves until those are approved and Q6 is answered.


**Not defined anywhere in the repo yet** [measured]. ₹2,00,000 is the PILOT figure for the target system
(ADR-0020:95). ADR-0020:113-114 leaves the rupee amount of core capital to you.

**Proposal:**
- **Amount:** ₹2,00,000 in J2's weights: ₹40,000 Momentum 50, ₹40,000 Midcap 150, ₹1,20,000 arbitrage fund.
- **How:** bought in three equal monthly parts.
- **Start date:** decided above: the first month after the CA answers Q6. Below is the background to the exception.
  - The 26-week paper rule would put the start at 2027-06-07, because the paper book started 2026-12-07, with
    the first review on 2027-07-01.
  - An earlier start needs you to accept a **logged exception**.
  - The case for it: this is the mission's fallback, it makes no edge claim, and ADR-0020 decision 2 already puts
    core money into index funds while strategies are on paper.
- **Kill and review tests:**
  1. A fund's tracking error above 1% a year: switch that fund (`forward/owner/research-plan.md:108`).
  2. Real against paper execution differs by more than 1% in a quarter: back to paper.
  3. A weekly fall from peak worse than −25%: RED, and a review. Not an automatic sale.
  4. A fall worse than −35% (the accepted stress loss): review the cap (J1).
  5. Equity share outside 35–45%: rebalance.
- **Open risk:** CA question 6 (does the arbitrage fund keep equity tax status?) governs 60% of the PILOT
  (`forward/drafts/2027-01/decisions.md:31`).
- **Unconfirmed:** your 2026-11-14 plan to buy a Momentum 50 fund in three monthly parts. Please say whether any of
  it was bought.

**Reply to approve the rest:** **"P: PILOT ₹2,00,000 in D1, three monthly parts, with the five tests."** The exception and
the start rule are already recorded.

---

## Owner-only items still open (only you can do these)

| Item | What is needed | Source |
|---|---|---|
| SEBI lawyer | Advice before any paid member. The private position sizes must also move out of the public repo first (fault row 43) | `forward/ROADMAP.md:26,53`; `research-plan.md:103` (RP-41); mind-map OWN-01; `record.md:16,36` |
| CA questions | The 10 questions, especially Q6 (arbitrage fund tax status), which now sets the PILOT start date (page P) | `forward/drafts/2027-01/decisions.md:22-36`; `research-plan.md:102` (RP-40); mind-map OWN-02 |
| FLY_API_TOKEN | Set the secret so #239 and #269 can deploy and be checked | `record.md:24,29,34,36`; mind-map OWN-03 |
| Required checks | A GitHub setting only you can switch on | `record.md:22` |
| Filings AI spend | Approve or refuse the monthly spend | `record.md:20` |
| LIFECYCLE_FILLS_DB_URL | Set the secret for the fills database | ADR-0020:115-118 |

## Closed by J3 and J5, listed so nothing goes missing silently

These become moot once swing and the blend go. Each will be marked closed with a pointer to this pack:
- RP-24 (drop the 35% aim; folded into J12);
- the 11% volatility target;
- one stop rule.

## Not on your list but waiting for January (they do not depend on swing)

**J13. The exploration lane.** A counted, limited search for new ideas while the core sits in funds: at most 15
test runs a quarter, kill rules set in advance, and no money without 26 weeks on paper
(`forward/drafts/2027-01/exploration_lane_amendment.md`; old dossier item 9).
- **Recommendation:** sign after J1–J2, because the amendment's benchmark must be the adopted fund core [inferred].
- **If yes:** up to 15 test runs a quarter can be spent, each one counted. **If no or later:** no new search runs.
- **Reply:** **"J13: sign the exploration lane, benchmark = the adopted fund core."** or **"J13: defer to April."**

**J14. RP-09 stage 2, the repo tidy-up.** Stage 1 listed 727 Python files, 68 of them orphan candidates
(`forward/ROADMAP.md:87`, #252). Stage 2 would move or delete them. It is a code tidy-up with no live change, but
deleting needs your sign-off.
- **Recommendation:** yes, in small PRs, each reviewed by lead-quant, archive before delete [inferred].
- **If yes:** the orphan files move to the archive. **If no:** they stay.
- **Reply:** **"J14: start RP-09 stage 2, archive before delete."** or **"J14: defer to April."**
