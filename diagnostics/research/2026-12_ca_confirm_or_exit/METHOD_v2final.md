# A v2-final. Confirm-or-exit, fixed tolerance, dated-mismatch exits: method, fixed before any v2-final result (2026-12-07)

**Post-first-look revision.** This is the third version of the rule. v1 (`METHOD.md`) and v2 (`METHOD_v2.md`) were
both measured before this note was written, and the owner revised the rule on 2026-12-06 (decision 4) after seeing
those results. v2-final therefore counts toward multiplicity, and v1 and v2 stay reported beside it. Nothing in this
note was chosen after seeing a v2-final number: no v2-final number exists when it is committed.

**Goal line.** Build track item 2 (EOD risk scan / CA hold). It moves the system toward the mission by making the CA
hold release unable to keep a real crash past one weekly close, which protects the −25% drawdown limit on the live
swing book. Measurement and shadow only. No trial counter moves; standing counts: screens 25 · sealed opens 4 ·
n_trials 3. No sealed read.

**Live switch.** The owner's go-ahead for switching the live hold release from the www GENUINE_MOVE rule to v2-final
is conditional on all three of: **0 crashes held on own-book names**, **100% hand-check agreement**, and **a green full
suite**. Until a session has measured all three itself, v2-final runs as SHADOW only.

## Rule v2-final (owner, 2026-12-06)

v2-final equals v2 (`nq.data.ca_confirm.evaluate_v2`) with these changes and no others.

For each held gap (open or close ≥ 15% below the previous session's close):

1. **Tolerance fixed at 2%.** The ATR term is dropped. A source's price factor f matches the observed gap ratio g if
   |g/f − 1| ≤ 0.02, trying both the close ratio and the open ratio.
2. **CONFIRMED** (restate through the CA engine, keep the position): an **ex-date source** (bc ex-date or record date,
   vendor split date, or a row in our CA register) dates a corporate action within **±1 session** of the gap, was
   published by the decision session D, **and** its factor matches the gap within 2%.
3. **Source-dated, not matching → EXIT.** An ex-date source dates a corporate action within ±1 session of the gap, but
   its ratio does not match the gap, or it carries no ratio (demerger, scheme, rights, a register cliff row). The
   position exits at the next weekly close D, labelled "pending CA confirmation", RED. If a matching source later
   confirms the action, the record is restated: the bonus shares are credited and no loss is booked. (In v2 this case
   fell through to "ratio-shaped or volume-consistent", and to normal stops otherwise; a demerger whose cut was not
   ratio-shaped was therefore held under normal stops.)
4. **Unconfirmed, ratio-shaped or volume-consistent → EXIT**, at D, "pending CA confirmation", RED (as in v1 and v2:
   within 2% of a standard split/bonus factor, or 0.6k ≤ volume ratio ≤ 1.6k).
5. **Otherwise:** normal stop rules, no hold.
6. **An announcements never confirm** (as v2). A share-count announcement for the name published within the 90 sessions
   before the gap, through D, raises AMBER "CA expected" only.
7. **No hold survives past the next weekly close.** Only outcome 2 keeps the position past D. If the calendar ends
   before D exists, the position exits (fail-safe), RED.

A later confirmation (a matching ex-date source published after D) is recorded in `later_confirmed_by` for outcomes
3 and 4, and drives the restatement.

## Definitions

Unchanged from v2 (`METHOD_v2.md`): D, point in time, g, the per-source factor f, the ex-date sources, the volume
test and the An reach. ATR20 is no longer used.

## Metrics (as v2, same truth set, same events)

v2-final side by side with v1, v2, www (#227), #274 original and #274 revised:
- confirmed and restated correctly;
- unnecessary exits, total and per year (÷ 7.48), and per year for own-book names (tickers in
  `results/issued_calls.json` plus the ₹10L paper book's trade file);
- crashes correctly exited;
- **real crashes held past one weekly close**, all names and own-book names (pass: **0** on own-book names, the live
  switch condition);
- restatements needed.

## Hand-check (a live-switch condition)

40 restated events drawn at random (seed 20261207, drawn from the v2-final `restate` rows of the decision file), plus
every own-book event since 2025-01-01. Each is checked by hand against the exchange bc file's EX_DT and PURPOSE for that
symbol: the ex-date must lie within ±1 session of the gap, and the PURPOSE ratio must give the factor the rule used.
Agreement = events where the rule's decision and the hand reading agree ÷ events checked. Pass for the live switch:
**100%**.

## Anchor and re-derivation

- **Anchor:** the #274 rerun counts (www 3,410 / original 1,837 / revised 4,573 released) and v1's own row (39 crashes
  held). A miss on either stops the study.
- **Re-derivation:** a blind replica from this note and `METHOD_v2.md` recomputes the v2-final row. A difference over
  5% relative stops the report.

## Artifact checks to report

1. **Circular truth.** Truth contains the confirming sources, so (2) accuracy is flattered. Bounded by Truth+.
2. **Truth labels by physical check alone** make up the unnecessary-exit row.
3. **The vendor list and the register are not point in time** (flatters (2)).
4. **Demergers carry no ratio** in bc; under v2-final they now exit unless the register carries a matching factor. This
   raises unnecessary exits on genuine demergers; that cost is reported, not tuned away.
5. **Worst-case population:** unadjusted prices.

## Status at commit

The re-measure needs the local CA-measurement inputs (`bc_all.csv`, `an_ca.csv`, vendor splits, the #274 anchor
decisions), which are not in the repository and cannot be rebuilt from this cloud session: the exchange archives host
refuses connections from it. The re-measure and the hand-check run on the owner's machine.
