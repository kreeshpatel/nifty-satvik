# A. Confirm-or-exit corporate-action rule: method, fixed before any result (2026-12-04)

**Goal line.** This is Build track item 2 (EOD risk scan / CA hold). It scores a replacement for the GENUINE_MOVE
hold release on the measure the owner fixed on 2026-12-04: a crash held as a corporate action costs real money, while
a real corporate action wrongly exited costs only accounting and one unnecessary exit. **Measurement and shadow only.**
No trial counter moves. No sealed-slice read: the window ends 2026-06-24 and uses prices and exchange files, not the
swing substrate. Nothing live changes; a live switch needs the owner's go-ahead naming it.

This note is committed before the measurement script is run. Anything added after the first look will be listed as
"added after first look", with the reason.

## The rule (owner, 2026-12-04)

For each price gap on a held or called name (a session that opens or closes ≥ 15% below the previous close,
`nq.data.genuine_move.hold_candidates`):

- **(a) CONFIRMED.** Any source confirms a corporate action within ±5 sessions of the gap. The CA engine restates
  the position, which is kept.
- **(b) PENDING-CA EXIT.** No source confirms, and the gap is ratio-shaped (the open or close ratio is within 2% of a
  standard split/bonus factor, `nq.data.ca_engine.standard_factors`) or volume-consistent (below). The position exits
  at the next weekly close, labelled "pending CA confirmation", and the EOD scan raises RED. If a source confirms
  later, the record is restated: bonus shares are credited and no loss is booked.
- **(c) NORMAL.** No source, not ratio-shaped and not volume-consistent. Normal stop rules apply and there is no hold.
- **No hold survives past the next weekly close.**

## Definitions (fixed now)

- **Decision session D.** This is the next weekly close after the gap: the last trading session of the gap's ISO week.
  If the gap is itself that session, D is the last session of the following ISO week. A source counts for rule (a)
  only if it was published on or before D (point in time). A source published after D, with its CA date inside the
  ±5 window, is a **later confirmation**: it triggers the restatement in (b).
- **Sources**, each recorded per event:
  1. **bc** (record-date file, `Bc*.csv` in the daily PR zip). A row for the symbol or a rename alias, with a
     share-count purpose (`nq.data.ca_release.SHARE`: bonus, split, sub-division, rights, demerger, scheme,
     amalgamation, consolidation, capital reduction). Its ex-date or record date falls within ±5 sessions of the gap.
     Published = the file date. **Dividend-only rows do not confirm** [assumed: a dividend rarely makes a 15% gap; the
     count of gaps whose only bc row is a dividend is reported].
  2. **An** (announcements file, `An*.txt` in the same zip). A line for the symbol or alias whose text matches a board
     approval or record-date intimation of a bonus, split, sub-division, demerger or scheme of arrangement. The
     announcement is dated within **90 sessions before the gap through D**. An approval precedes its ex-date by weeks
     or months, so An carries no ex-date. The 90-session reach is a stated assumption, and its cost appears directly
     in the pass metric: an An-only confirmation of a crash is a crash held.
  3. **Vendor** (yfinance `Ticker.splits`, the feed `scripts/ca_confirm_event.py` already reads). A split or bonus
     entry dated within ±5 sessions of the gap. It is fetched now, so it is **not point in time**. It is assumed
     published by D, as the vendor posts on the ex-date [assumed].
  4. **Register.** Our CA register: `data/corporate_actions_demerger_register.csv`,
     `data/corporate_actions_post_harvest.csv` and `data/corporate_actions_factor_corrections.csv`, with an ex-date
     within ±5 sessions. It is retrospective, so it is treated as published by D [assumed]. This is the best case for
     the register; live, it holds only what was entered before the scan.
- **Volume check.** v = median traded quantity over the 5 sessions starting at the gap, divided by the median over the
  20 sessions before it (exchange bhavcopy EQ/BE/BZ quantity). k is the share multiplier: for a ratio-shaped gap,
  1/f of the matched standard factor f; otherwise 1/(close ratio). **Volume-consistent ⇔ 0.6k ≤ v ≤ 1.6k.** Fewer
  than 3 sessions on either side gives v unknown, which is not consistent. The check is computed for every gap.
- **Truth set** (owner's definition, fixed now, independent of the rule's decision). The union of:
  - bc, vendor and register share-count events within ±5 sessions, at any publication date (not point in time);
  - every ratio-shaped gap whose volume check is ratio-consistent.

  One stated deviation: **An enters truth only together with a physical check.** Its window holds AND the gap is
  ratio-shaped or volume-consistent. An alone would mark any crash in a name that approved a bonus months earlier as
  a CA, and that would hide exactly the failure the pass mark counts.

  Each truth event lists its source(s).

  **Truth+** (sensitivity, stated now) also adds the 2026Q3 NSE harvest listing and the E2 audit events, the #274
  truth sources. The BRIGADE, HAL and ONGC dividend days of 2020-03-23 are excluded.
- **Real crash** = a gap that is not in truth.

## Population and window

The 5,544 holds of #274: `GM.hold_candidates` on unadjusted exchange prices (bhavcopy EQ/BE/BZ), 2019-01-01..2026-06-24.
Every hold is treated as if the name were held. This is the worst case, as in #274. The secondary table covers the 208
known events (E2 standard events plus the demerger register), as in #274. Each gap is one sample. Gaps of the same name
inside one ISO week are reported as a count, not de-duplicated.

## Metrics, the same for every rule

| metric | confirm-or-exit | www (#227) / #274 original / #274 revised |
|---|---|---|
| confirmed and restated correctly | (a) on a truth event | held, on a truth event (restated by the CA engine) |
| unnecessary exits | (b) on a truth event | released on a truth event (the stop then fires on an unadjusted CA) |
| unnecessary exits per year | the above ÷ 7.48 years | same |
| crashes correctly exited | (b) or (c) on a real crash | released on a real crash |
| **real crashes held past one weekly close** | (a) on a real crash | held on a real crash (www and original: until release or owner review; revised: held, RED at the weekly close) |
| accounting restatements needed | (a) on truth + (b) on truth with a later confirmation | held on truth |

**Pass mark (pre-stated by the owner): 0 real crashes held past one weekly close.** It is also reported for the
Nifty 500 members on the gap date. Unnecessary exits are reported, not gated.

## Anchor

Before scoring, the script reproduces #274's `summary.json` counts for the www rule and the two #274 rules on the
same 5,544 holds against #274's truth: released 3,410 / 1,837 / 4,573. If they do not match, it stops.

## Independent re-derivation

A blind-replica agent gets only this note. It recomputes the confirm-or-exit row: (a)/(b)/(c) counts, crashes held,
unnecessary exits. It re-reads the same cached files (the bc table, An files, vendor cache, register, bhavcopy).
A difference above 5% relative stops the report until reconciled.

## Artifact checks to report

1. **Circular truth.** Truth uses the rule's own sources. It can therefore never show a CA the sources missed, and it
   overstates (a) accuracy. Bound: Truth+ adds the harvest and E2 events.
2. **Volume in truth.** A −17% crash on 1.5× volume is ratio-shaped (1:5) and volume-consistent (k = 1.2, band
   0.72–1.92). Truth calls it a CA, so the rule's exit counts as "unnecessary", not as "crash exited". Under (b)
   either label means the same exit, so the pass metric is unaffected. Counted and reported.
3. **The vendor list and the register are not point in time.** This flatters (a). The live register holds only what
   was entered before the scan.
4. **Worst-case population.** Unadjusted prices put every real CA among the holds, whereas live holds fire on vendor
   prices.
5. **The An reach of 90 sessions** is an assumption. Its cost is visible in the crashes-held count, broken out by
   source.
