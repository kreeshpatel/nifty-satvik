# Independent audit for common-mode errors (owner item E, 2026-12-03)

**Goal line.** This is Build track item 2 (research lab: replicas and artifact checks), in service of the mission's
"proven, not assumed" bar. The question is whether the live swing record and the vendor prices hold up against an
implementation and a data source that share none of the existing code. Measurement only: no trial, no screen row,
no live change. Standing counts **25 · 4 · 3** (from `diagnostics/research/n_trials.json` and
`label_screen_ledger.md`).

## E1 clean-room engine — `clean_room/`

**Method.**
- A blind-replica agent wrote `clean_room/swing_clean_room.py` from the written specs (REPRODUCE, RULES_SPEC)
  alone. It imports nothing from `nq/`, the lab or `call_metrics`.
- Prices are exchange bhavcopy, with corporate actions detected from price moves plus the repo's CA registers.
  There is no split/bonus register.
- It was compared trade by trade with `research/substrate/tv_review/all_trades_uncapped.csv`, variant P2 exit plus
  discipline, A rows.
- Entries run from 2020-04-01 to 2024-06-30. The sealed slice starts 2024-07-01, and there are no bars before 2019,
  so the 44-week line needs about a year of warm-up.
- All variant ledgers were hashed (`FROZEN_BEFORE_COMPARISON.sha256`) before the engine file was opened.

**Pre-stated pass:** ≥ 95% of trades identical and CAGR within 1pp.

**Result: FAIL on both** [measured, `clean_room/comparison_summary.json`].
- Trades: 142 identical of a 520-trade union (27.3%); 53.8% match on name and entry date.
- R-book CAGR: 64.2% (clean room) vs 58.0% (engine), a gap of +6.2pp.
- Aggregates are close even though individual trades are not: total R 358 vs 391, mean R 0.94 vs 0.93.

**Causes of the 378 mismatches** (`clean_room/mismatches.csv`):

| cause | rows |
|---|---|
| spec ambiguity: pricing of the +2R half (79), extension cap per day vs per trade (40), when blow-off and trail exits arm (28), 52-week cap (3) | 150 |
| data: the engine's vendor prices are dividend-adjusted, which flips borderline signals and the weekly top-5 | 173 |
| unverifiable: large caps the engine ledger never trades | 20 |
| knock-on from an earlier mismatch | 28 |
| clean-room bug (PNBHOUSING rights issue) | 1 |
| unresolved | 6 |

**No engine signal-maths bug was found.** Four defects were found, as register rows 22–24:
- the `grade` column means "filled on the week's first session", not Grade A [suspected];
- the demerger register is incomplete;
- three places where the spec and the engine disagree.

**0001 was not attempted.** The spec lacks PIT debt/equity data, the circuit screen and the pre-registration, and
there is no committed yearly table to compare against. The 21.73% / 1.130 anchor is therefore **not reproduced by
this audit**.

## E2 data audit — `data_audit/`

- 4,796 of 1,094,904 stock-days are flagged (|daily vendor/exchange disagreement| > 0.5%).
- 155 are unexplained (91 names).
- Vendor defects: 1,487 stale-bar days, concentrated on 2025-03-18 and 2024-01-15, plus 350 one-day-blip days.
- Of 174 standard-CA events, the vendor's factor and ours disagree on 11. Three of those are our gap test calling the
  2020-03-23 crash a bonus.
- Full report: `data_audit/README.md`.

## E3 fault register — `forward/FAULT_REGISTER.md`

26 rows from #209 on, and a CLAUDE.md line: every future correction gets a row.

## Artifact check (E1)

1. **The spec, not the engine, may be what failed.** 150 mismatches trace to rules the written spec leaves open or
   states differently from the code. The pass mark tested the spec as much as the engine. Not ruled out; this is the
   main finding.
2. **Different prices by design.** The clean room uses raw exchange prices; the engine uses dividend-adjusted vendor
   prices. That causes 173 mismatches, and it is a data difference, not a logic difference.
3. **Membership file.** The capital-book CAGR moves 22.2% → 28.2% on switching the membership file (v2 vs rebuilt).
   The comparison uses the file the engine ledger used.
4. **Single path.** One window, one variant. The sensitivity window from 2021-03 gives the same picture (28.7%
   identical).

## Re-derivation (rule 3)

No number here drives a decision yet. The E1 numbers are themselves an independent derivation. If a verdict is
built on them, they need a second recomputation.
