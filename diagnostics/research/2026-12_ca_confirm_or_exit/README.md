# A v2-final. Fixed 2% tolerance, dated mismatches exit: 0 crashes held, hand-check 94%, NOT switched live (2026-12-08)

**Post-first-look revision** (owner decision 4, 2026-12-06). The method, [`METHOD_v2final.md`](METHOD_v2final.md)
(commit 39c830d), was committed before any v2-final result; v1 and v2 stay below. This is measurement and shadow only:
no trial counter moves (screens 25 · sealed opens 4 · n_trials 3) and there is no sealed read. It ran locally on
2026-12-08 on the same 5,544 holds and truth set. The anchors reproduce: #274 www 3,410 / original 1,837 / revised
4,573, and v1 39 crashes held.

**Result** [measured, `summary.json`, `crashes_held_v2final.csv`; 7.48 years]

| rule | crashes held (all / N500 / own book) | unnecessary exits/yr (universe / own book) | restated | real CAs to normal stops |
|---|---|---|---|---|
| **v2-final** | **0 / 0 / 0** | 219.9 / 2.41 | 367 | 10 |
| v2 | 0 / 0 / 0 | 189.4 / 2.41 | 481 | 124 |
| v1 | 39 / 11 / 0 | 159.6 / 2.01 | 821 | 7 |
| www (#227, live) | 1,004 / 47 / 2 | 119.2 / 1.87 | 1,130 | — |
| #274 original / revised | 1,703 / 215 / 40 · 176 / 50 / 9 | 2.3 / 0.0 · 164.0 / 1.74 | 2,004 · 795 | — |

- **v2-final actions:** restate 367, exit pending CA 3,949, normal 1,228.
- **Confirmations by source:** bc 475, vendor 333, register 15.
- **Dated-mismatch exits:** 351, every one of them on a truth event. These are the cost of the new rule 3.
- **Truth+** gives the same reading: 0 crashes held and 220.1 unnecessary exits per year.
- **The cost against v2:** 30 more unnecessary exits per year across the universe and none more on own-book names
  (18 over 7.48 years). In return, real corporate actions sent to normal stops fall from 124 to 10.

**Re-derivation (partial, rule 3).** The v2 blind replica (scratchpad `cx/replica_v2/blind_v2.py`, written from the
specification alone) has a fixed-2% mode. Its rows were post-processed for rule 3 (a dated bc row with no match exits).
That post-processing step was done by this session, not blind:

| | engine | replica | rel. diff |
|---|---|---|---|
| restated | 367 | 372 | 1.4% |
| unnecessary exits | 1,644 | 1,606 | 2.3% |
| own-book unnecessary exits | 18 | 18 | 0 |
| crashes held | 0 | 0 | 0 |

Real corporate actions sent to normal stops differ: 10 against 5, which is 5 events. The replica flags bc dated
mismatches only, and its truth set is 1,983 events against 2,021. A fully blind v2-final replica is still owed;
subagents were unavailable on 2026-12-08.

**Live-switch conditions** (owner 2026-12-06; all three needed):
1. 0 crashes held on own-book names: **PASS** (0) [measured].
2. Hand-check agreement 100%: **FAIL**, 47/50 = 94.0% ([`handcheck_v2final.md`](handcheck_v2final.md)). The three
   misses are restates whose ratio the exchange PURPOSE text does not state: a truncated split text and two
   demerger/scheme rows confirmed by the register's measured factor.
3. Full suite and CI green: see the PR.

**Disposition:** v2-final stays **SHADOW**. The live hold release stays www (#227). No switch was made.

---

# A v2. Confirm-or-exit with ex-date-and-ratio confirmation: PASSES its pass mark, by construction (2026-12-06)

**Post-first-look revision.** The owner revised the rule after v1 failed. The reason: An carries announcement dates,
not ex-dates. The method ([`METHOD_v2.md`](METHOD_v2.md), commit 461f9f4) was committed before any v2 result. v1 is
kept below. **Measurement and shadow only:** no trial counter moves (screens 25 · sealed opens 4 · n_trials 3), there
is no sealed read, and nothing live changes.

**Result** [measured, `summary.json`, `crashes_held_v2.csv`; the same 5,544 holds and truth set; 7.48 years]

| rule | crashes held past one weekly close (all / Nifty 500 / own book) | unnecessary exits per year (universe / own book) | restated correctly |
|---|---|---|---|
| **confirm-or-exit v2** | **0 / 0 / 0** | 189.4 / 2.41 | 481 |
| confirm-or-exit v1 | 39 / 11 / 0 | 159.6 / 2.01 | 821 |
| www (#227, live) | 1,004 / 47 / 2 | 119.2 / 1.87 | 1,130 |
| #274 original | 1,703 / 215 / 40 | 2.3 / 0.0 | 2,004 |
| #274 revised | 176 / 50 / 9 | 164.0 / 1.74 | 795 |

- **v2 actions:** restate 481, exit pending CA 3,721, normal 1,342. **AMBER "CA expected": 644.**
- **Confirmations by source:** bc 614, vendor 437, register 18.
- **Restatements needed later:** 0 on exits that are truth events.
- **Own book** means the 53 names in `results/issued_calls.json` and `results/paper_trades_10l.jsonl`, with 86 holds.
  The own-book count is 18 unnecessary exits over 7.48 years.
- **The cost of v2:** 124 source-backed corporate actions fall to normal stops. Of these, 42 have a date but no ratio,
  for example a demerger, and 114 have a date and a ratio that does not match (some have both). v2 also adds 30 unnecessary exits per year over v1
  across the universe, and 0.4 per year on the own book.
- **Truth+** (truth plus the four extra events) gives the same reading: 0 crashes held and 189.6 unnecessary exits
  per year.
- **Anchors:** v1's 39 crashes held and #274's released counts (www 3,410 / original 1,837 / revised 4,573) reproduce.

**Read with the replica's findings** ([`replica_v2.md`](replica_v2.md)). Every number agrees within 4%. But the pass
mark cannot fail under this truth set: every source that can confirm under v2 is itself a truth source. The 0 shows
that v2 closed the An-only route that held v1's 39 crashes; it is not independent evidence. Separately, the ATR
tolerance is wide (median 10.4%), and 442 of the replica's 486 restates rely on it.

**Disposition.** v2 meets the owner's stated pass mark (0 real crashes held), so #279 merges as **SHADOW**: the cron
writes what v2 would do beside each live hold. The live CA hold stays www (#227). A live switch needs the owner's
go-ahead naming it.

---

# A v1. Confirm-or-exit corporate-action rule: FAILS its pass mark on announcement-only confirmations (2026-12-04)

**Goal line.** This is Build track item 2 (EOD risk scan / CA hold). It scores the owner's confirm-or-exit rule on the
owner's measure: a crash held as a corporate action costs money. **Measurement and shadow only.** No trial counter
moves (standing counts: screens 25 · sealed opens 4 · n_trials 3), the sealed slice is not read, and nothing live
changes. The method (`METHOD.md`) was committed in 3d34e15, before the script was written or run.

## Method
- **Code.**
  - The rule is in `nq/data/ca_confirm.py`:
    - `evaluate` at `:108`;
    - the decision session at `:52`;
    - the volume ratio at `:69`;
    - the band at `:92`.
  - The measurement is `pipelines/diagnostics/ca_confirm_or_exit_2026_12.py`.
- **Population.** The 5,544 holds of #274: sessions whose open or close fell 15% or more below the previous session's
  close, on unadjusted exchange prices, 2019-01-01..2026-06-24. Each gap is one sample, which is the worst case.
- **Truth set.** Defined in `METHOD.md` before any result. It holds 2,021 events:
  - bc 713;
  - vendor 571;
  - register 40;
  - An together with a physical check 473;
  - ratio-shaped and volume-consistent 1,446, of which 1,193 have no other source.
- **Truth+** adds the 2026Q3 harvest listing and the E2 events; it holds 2,025 events. The numbers below change by at
  most 4.
- **Anchor.** A fresh rerun of #274 reproduces 5,544 holds, with 3,410 / 1,837 / 4,573 released, and 0 row
  differences against the committed decisions [measured].

## Result [measured, `summary.json`; truth set; 7.48 years]

| | **confirm-or-exit** | live www (#227) | #274 original | #274 revised |
|---|---|---|---|---|
| CA confirmed and restated correctly | 821 | 1,130 | 2,004 | 795 |
| unnecessary exits (a real CA exited) | 1,193 (159.6 a year) | 891 (119.2 a year) | 17 (2.3 a year) | 1,226 (164.0 a year) |
| crashes correctly exited | 3,484 | 2,519 | 1,820 | 3,347 |
| **real crashes held past one weekly close** | **39** (11 in the Nifty 500) | 1,004 (47) | 1,703 (215) | 176 (50) |
| accounting restatements needed | 821 | 1,130 | 2,004 | 795 |
| **pass (0 crashes held)** | **FAIL** | FAIL | FAIL | FAIL |

Confirm-or-exit actions: 860 restate, 3,498 exit pending CA confirmation, 1,186 normal stops.

**Reading.**
- **All 39 crashes held are announcement-only confirmations** (`crashes_held.csv`). An `An*.txt` line about a scheme
  of arrangement, bonus or split, dated inside the 90-session reach, confirmed a gap that no dated source supports.
  Examples:
  - AUROPHARMA 2019-10-07;
  - HGS 2022-01-07;
  - IDEA in 2019-20 (4 gaps);
  - SOLARA 2022-02;
  - THOMASCOOK 2019-08-22.

  The 90-session reach was the stated assumption whose cost METHOD.md said would show here. It did.
- **Every "unnecessary exit" is a truth event with no source**: a ratio-shaped gap on ratio-consistent volume. 0 of
  the 829 source-backed truth events were exited. Under rule (b) the exit is the same whether the gap was a crash or
  an unannounced CA, so this row overstates the accounting cost. It is the circular-truth artifact in METHOD.md
  item 2.
- **7 source-backed CAs fell to normal stops.** Each had a bc or register row published after the weekly close, and
  a gap that was neither ratio-shaped nor volume-consistent (demergers).
- **Against the live www rule:** confirm-or-exit holds 39 crashes instead of 1,004. It makes 302 more
  "unnecessary" exits, all on truth events with no source.
- **No retuning toward a pass.** The rule as stated is the result: **FAIL**.

## Artifact check
1. **Previous close.**
   - What happened: the first run used the bhavcopy `prev_close` column, which the exchange adjusts on ex-dates, so
     some real CAs showed no gap. ALANKIT read a close ratio of 1.096.
   - Ruled out: fixed to the previous session's close, as #274's hold candidates use, and rerun. The first run's
     numbers (35 crashes held, 1,160 unnecessary exits) are superseded and were never reported.
   - The blind replica was given the corrected definition.
2. **Circular truth.** Truth reuses the rule's own sources, so it cannot show a CA the sources all missed. Bounded by
   Truth+ (+4 events, crashes held unchanged at 39). Not ruled out.
3. **Volume in truth.** 1,193 truth events come from the physical check alone. They make up the whole
   "unnecessary exits" row, and the pass metric does not depend on them. Disclosed.
4. **Not point in time.** The vendor split list and the register are treated as published on the ex-date, which
   flatters (a). It cannot create a crash held: all 39 come from An, which is point in time (dated by its zip).
5. **Worst-case population.** Unadjusted prices put every real CA among the holds. Live holds fire on vendor
   prices, which adjust most events. Disclosed.

## Independent re-derivation
A blind-replica agent, working from `METHOD.md` alone, recomputes the confirm-or-exit row. Its numbers are in
`replica.md`.

## Cheapest test that would change the answer
Pre-state a new rule in which **An alone never confirms**. An announcement would confirm only together with a dated
source (bc, vendor, register) or the physical check. All 39 crashes held are An-only, so they would move to (b) or (c)
[inferred; added after first look, not measured, counts toward multiplicity if run]. That is an owner decision.
