# Point-in-time NIFTY 500 membership rebuild, 2017-01 to 2026-11 (data engineering)

Roadmap: `forward/ROADMAP.md`, System 1 (Data platform), P1 "PIT membership rebuild". How it moves the system toward
the goal: every backtest, label base rate and forward comparison is computed on the PIT NIFTY 500 universe, and the
file the engine reads today (`data/nifty500_membership.csv`) is a Wayback reconstruction that is back-extended from
the 2018-10 set before 2018. A press-release rebuild removes that look-ahead from 2017-2018 and gives a second,
independent source after 2019.

**Process tier.** Data engineering and measurement only. No strategy re-run, no trial, no screen, no multiplicity
spent. Nothing in the engine, any study, any config or any test reads the new file. Standing counts are unchanged
(screens 25, sealed opens 4, n_trials 3, read from the ledgers on 2026-11-30).

## Method (stated before the results)

**Sources.**
- The niftyindices press-release listing (cached `.cache/index_press_releases/press-release.html`).
- Selected: every release dated 2016-12-01 or later whose title contains "change(s) in indices" or "replacement"
  (`pipelines/build/build_nifty500_membership_rebuilt.py:52`). Fixed-income / G-Sec / SDL / bond titles are not
  downloaded.
- Added after first look (see the last section): titles starting "Exclusion of … Nifty indices", and the two
  "Deferment of Index Rebalancing" releases plus "Index reconstitution" of 2020.
- 294 listing items were selected and 290 PDFs read. Three are G-Sec titles. One Nifty IPO PDF (`ind_prs24032026.pdf`)
  did not download. Manifest: `2026-11-30_index_change_releases.csv`.

**Parse** (`parse_release`, `:255`).
- Section format: a header line "k) NIFTY 500 [Index]" (`H500`, `:183`). Strategy variants such as Nifty500
  Multicap, Value or Shariah are excluded by a negative look-ahead.
- Inside a section, the rows after "being excluded" are drops and the rows after "being included" are adds.
- A row starts with the next serial number. The symbol is the last upper-case token of the row (`_rows`, `:224`).
- Remark-table format ("k Nifty 500 … SYMBOL Inclusion | Exclusion | Inclusion revoked | Exclusion revoked").
  Used by the 2024 IREDA / V-Guard and IDEA revocations.
- Effective date: the last "effective from / w.e.f. / with effect from <date>" stated before the section
  (`_eff_before`, `:208`, regex `:179`). If none is stated, the title's w.e.f. date is used.
- That date is the first session with the new composition ("w.e.f. X (close of X−1)").
- Image-only PDFs are OCR'd with Windows.Media.Ocr (`_ocr_pdf`, `:121`). Three files were OCR'd.

**Resolve** (`resolve`, `:406`, and `build`, `:495`).
- Void: the 2020-03-27 review was deferred on 2020-03-23 and 2020-03-25. The 2020-05-13 release declared it "null and
  void", so every parsed event effective 2020-03-27 is dropped (`:505`; the rule row is in
  `pipelines/build/nifty500_manual_events.csv`).
- Superseded: when a later release says the earlier list "stands replaced", it replaces every NIFTY 500 event of the
  earlier release that has the same effective date. Example: 2021-09-15 replaces the image-only 2021-08-23 list
  after the REIT/InvIT revocation.
- Revocations cancel the latest earlier-announced event with the same symbol and action.
- Same symbol and same action within 45 days across releases (`DUP_WINDOW_DAYS`, `:346`) count as one event. It is
  dated by the later-announced release (reschedules: the SBI associate mergers in 2017, Yes Bank / SWSOLAR in
  2020-03, ERIS / VIDEOIND in 2018-03).
- One narrative event is hand-entered from the release text: TATAMTRDVR leaves on 2024-08-30. NIFTY 500 is named in
  an index list there, not in a symbol table.
- Renames are mapped to the latest symbol (`to_current`, `:368`), using three sources:
  - NSE `symbolchange.csv`;
  - `data/delisted_alias_map.json`;
  - one manual alias, BURGERKING→RBA (`pipelines/build/nifty500_symbol_aliases.csv`).

  A rename is never an exit.

**Roll** (`roll`, `:458`).
- Start from the official list of 2025-07-20 (500 unique symbols, `data/nifty500_official_20250720.csv`).
- Walking backward past effective date d: names added at d were not members before d, and names dropped at d were
  (`:477`).
- Walking forward: drop, then add (`:490`).
- An add whose name is not a member after d, or a drop whose name is still a member after d, is logged as a roll
  issue.
- Intervals are inclusive [from_date, to_date], the same convention as `nq.data.membership`. The open end is
  2030-12-31.
- An interval already open at the start of the window is floored to 2017-01-01, with `from_censored = True`.

**Reports** (`pipelines/diagnostics/report_membership_rebuild.py`; the formulas are in its docstring).
- Member at d: from_date ≤ d ≤ to_date.
- Agreement rate at d: |R ∩ C| / |R|.
- Member-months changed: the sum over 2017-01..2018-12 month-ends of |R − C| + |C − R|.
- Current-file tickers go through the same rename chain, so renames are not counted as differences.
- **Data window:** month-ends 2017-01-31 to 2026-11-30.
- **Universe:** NIFTY 500 only.
- **Dependent samples:** month-end counts are overlapping states of one path, not independent observations. No test
  statistic is computed from them.

**Crash-label base rate.**
- The definition is the L5 label in `nq/data/risk_features.py:255-279`. The stock-specific 63-session path is
  cumprod(1 + r − beta126 · r_EW) − 1, with label = 1 if its minimum is ≤ −25% (`:66-67`, `:274`, `:277`).
- r_EW is the equal-weight return of the members, so membership enters twice: in r_EW and in the final mask.
- Computed on the 52 Fridays of 2017 on the exact `market()` inputs of `pipelines/build/build_risk_features.py`.
  The only change is the member mask.
- The current-file run must reproduce the published 5.99% first (anchor).

## Results

| item | value | label |
|---|---|---|
| Releases selected / read / with a NIFTY 500 table change | 294 / 290 / 78 | [measured: `2026-11-30_membership_rebuild_report.json`] |
| Unparsed rows | 0 | [measured: `2026-11-30_membership_rebuild_parse.json`] |
| Parsed symbols unknown to every source | 10 of 705 | [measured: `2026-11-30_membership_rebuild_symbol_check.csv`] |
| Events raw → resolved; effective dates | 1,209 → 1,147; 67 | [measured: `2026-11-30_membership_rebuild_build_log.json`] |
| Roll issues (backward and forward) | 0 | [measured: same] |
| Members per month-end | 500–501, no month outside 490–510 | [measured: `2026-11-30_membership_rebuild_monthly_diff.csv`] |
| Current file, members per month-end | 459–505 | [measured: same] |
| Agreement with current file, 2019-01..2026-11 | mean 0.960, min 0.882 (2021-06) | [measured: same] |
| Agreement with current file, 2017–2018 | mean 0.887, min 0.808 | [measured: same] |
| 2017–2018 member-months changed | 2,203 = 1,356 only-rebuilt + 847 only-current (11.3% of 12,024 rebuilt member-months) | [measured: report json] |
| Leavers with no price data in any source | 62 of 471 leaving tickers; all left by 2018-09-27 | [measured: `2026-11-30_membership_rebuild_leavers_no_price.csv`] |
| 2017 crash base rate, current file (anchor) | 5.99% (855 / 14,280), reproduces the published 5.99% | [measured: report json] |
| 2017 crash base rate, rebuilt file | 5.32% (743 / 13,955) | [measured: report json] |
| Rebuilt 2017 member-Fridays with a close series | 88.98% (23,182 / 26,052); 72 members have no close column | [measured: report json] |

**Symbols unknown to every source.**
- Nine are pre-2019 delisted symbols outside bhavcopy coverage: DISHMAN, LITL, MYSOREBANK, POLARIS, SBBJ, SBT, SFCL,
  TECHNO and TUBEINVEST.
- The tenth is the OCR misread HOME-FIRST. It sits in the superseded 2021-08-23 list and never reaches the output.

**Exits per year** (resolved drops, by effective year).

| 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| 62 | 65 | 65 | 52 | 50 | 62 | 43 | 63 | 52 | 60 |

Adds equal drops every year except 2024: 62 adds against 63 drops, the TATAMTRDVR exit. [measured]

**Months not at exactly 500.**
- 2017-01 to 2024-07 hold 501. The extra security is the Tata Motors DVR share class (TATAMTRDVR) beside TATAMOTORS.
  [measured: the count falls to 500 exactly at its 2024-08-30 exclusion]
- NSE counting 501 securities for 500 companies is [inferred].

**Where the current file disagrees after 2019** (`monthly_diff.csv`).
- In 2021-06 and 2021-07 the current file already lists the 2021-09-30 additions, plus names that listed only in
  November 2021 (NYKAA, PAYTM, POLICYBZR). That is look-ahead in the current file. [measured: the lists; that the
  cause is Wayback snapshot timing is inferred]
- The current file applies reviews late. The 2025-09-30 review appears in it on 2025-10-26 (ABLBL, ENRIN, ITCHOTELS
  in; GNFC out), so agreement at the 2025-09-30 month-end is 0.962. [measured: `data/nifty500_membership.csv` rows]
- The 2024 changes carry 2024-10-21 dates there. [measured]
- From 2026-09-30 the current file has not applied the September 2026 review. In 2026-10 agreement is 0.942.
  [measured]

**Leavers with no price data.** All 62 left by 2018-09-27: ABAN, ABIRLANUVO, ACLGATI, AHLUCONT, ALOKTEXT, AMTEKAUTO,
ANDHRAPAP, ARVIND, BAJAJHIND, BALLARPUR, BFUTILITIE, BGRENERGY, BRFL, DALMIABHA, DISHMAN, DYNAMATECH, HDIL, HMVL,
HTMEDIA, IGARASHI, JBFIND, JINDALPOLY, JMTAUTOLTD, JPINFRATEC, KESORAMIND, KITEX, KWALITY, LITL, MARKSANS, MAYURUNIQ,
MTNL, MYSOREBANK, NITINFIRE, OCL, ORISSAMINE, POLARIS, PUNJLLOYD, RAMCOSYS, RELIGARE, RIIL, ROLTA, RTNPOWER,
RUCHISOYA, SBBJ, SBT, SFCL, SHILPI, SIMPLEXINF, SINTEX, SITINET, SMLMAH, SNOWMAN, SOMANYCERA, STCINDIA, TECHNO,
TUBEINVEST, UNITECH, UNITEDBNK, VEEDOL, VIDEOIND, WONDERLA and ZEELEARN. The sources checked are `ohlcv.pkl`,
`ohlcv_backfill.pkl` and bhavcopy, which starts 2019-01. [measured]

**Crash base rate.**
- The rebuilt 2017 universe gives 5.32% against 5.99% on the current file. [measured]
- The rebuilt number is likely biased low. The 11% of 2017 member-Fridays with no close series are mostly names that
  later delisted or collapsed (Unitech, HDIL, Jaypee Infratech, Sintex, Punj Lloyd), and those are the names
  most likely to carry a crash label. [inferred]
- The 5.32% is therefore probably an understatement of the rebuilt-universe base rate until pre-2019 prices for those
  72 names are backfilled. It is not a bound. [inferred]

## Ways the rebuild could be an artifact of the method

1. **Missed releases.** Partly ruled out.
   - The title filter missed the Yes Bank exclusion and the 2020 deferral releases. Both were found after the first
     look and added.
   - Every year from 2017 to 2026 now has both a March and a September review with 36–66 events. The March 2020
     review is voided and its June 2020 re-run is present.
   - The roll has zero inconsistencies. A missed event normally produces one, because a later or earlier event on the
     same name stops matching.
   - Counts are exactly 500 or 501 at every month-end.
   - Not ruled out: a missed balanced pair whose names appear in no other event inside the window.
2. **Parse errors.** Largely ruled out.
   - There are 0 unparsed rows, and every release's adds equal its drops except the two explained cases (revocation
     tables, the 2020-03-19 vacancy fill).
   - 695 of 705 symbols are found in a price or symbol source. The 10 unknown are explained above.
   - The parser has unit tests (`tests/test_membership_rebuild_parser.py`).
   - The OCR'd release was superseded, so no OCR output enters the file.
3. **Renames treated as exits.** Largely ruled out.
   - Renames come from three sources.
   - An unmapped rename would show as a roll issue (the old symbol dropped while the new one is added, or the reverse
     against the anchor). There are 0.
   - BURGERKING→RBA was found exactly this way, after the first look.
   - Residual risk: a symbol reused by another company.
4. **Effective date vs announcement date.** Ruled out.
   - 1,140 of 1,147 events take their date from the release text, 4 from the title, 2 from text after the section,
     and 1 is manual.
   - Every effective date falls 1–51 days after its announcement. None precedes it.
   - Reschedules are re-dated to the later-announced release.
5. **Anchor-list errors.** Ruled out at the anchor.
   - The anchor has 500 unique symbols.
   - The rebuilt and current files agree 100% at 2025-07-31.
   - They agree 99.6–100% at every month-end from 2025-08 to 2026-08, except 2025-09-30 (0.962). There, the current
     file applies the review 26 days late.
6. **Transient demerger dummies.** Not ruled out; not modelled.
   - Spun-off entities enter at the demerger and are excluded days or weeks later: JIOFIN 2023-07-20..09-06, Raymond
     Lifestyle, ITC Hotels, SKF Industrial, Vedanta's four entities.
   - JIOFIN spans two month-ends (2023-07 and 2023-08) and is absent from the rebuilt file there.
   - The effect is at most a few names for a few weeks.
7. **Price-data survivorship in the impact numbers.** Not ruled out.
   - 62 pre-2019 leavers have no price data, and 72 rebuilt 2017 members have no close column.
   - This biases the rebuilt crash base rate low, as described above.

**Independent re-derivation (verification rule 3)** was done on 2026-12-02.
- A fresh `blind-replica` agent worked from the spec, the resolved events CSV, the anchor list and the current file.
  It did not see the builder, the report script or their outputs.
- It reproduced every headline number exactly (0% difference):
  - members per month-end 500–501, with 501 from 2017-01 to 2024-07;
  - exits per year 62, 65, 65, 52, 50, 62, 43, 63, 52, 60;
  - 2017–2018 member-months changed 2,203 (1,356 + 847, of 12,024);
  - agreement 0.887 / 0.808 in 2017–2018 and 0.960 / 0.882 from 2019 on;
  - 0 roll inconsistencies.
- The replica covers the roll and the reports. It does not cover the PDF parse (it started from the resolved events)
  or the crash base rate.
- Before the owner switches any engine or study to this file, a replica of the parse from the raw releases is still
  owed.

## Added after first look

Each item is listed with the reason. None is a horizon, setting or window of a study, so none counts toward
multiplicity.

- Title filter: "Exclusion of … Nifty indices". Reason: the Yes Bank exclusion of 2020-03-19 was missing, and the
  2020-03-27 vacancy fill had no matching drop.
- Title filter: "Deferment of Index Rebalancing" / "Index reconstitution". Reason: the roll found 41 inconsistencies
  at 2020-03-27, and the releases show that review was declared void.
- The void rule, the supersede rule, the revocation rule and the 45-day re-dating rule. Reason: the same kinds of
  inconsistencies, each traced to its release text.
- Manual event TATAMTRDVR 2024-08-30 and manual alias BURGERKING→RBA. Reason: a narrative-only release, and a
  rename missing from NSE's file.
- A row parser that requires the serial number to be in sequence and skips trailing page numbers. Reason: 5 unparsed
  rows, and one wrapped row that swallowed its predecessor in the first pass.

## Reproduce

```
python pipelines/build/build_nifty500_membership_rebuilt.py fetch parse build
python pipelines/diagnostics/report_membership_rebuild.py
```

The fetch stage needs the network and a cached listing. OCR runs on Windows only, and its output is superseded. The
`parse` and `build` stages are deterministic: two builds gave byte-identical parquet. Raw PDFs stay in the gitignored
`.cache/`.

## Owner decisions (not taken here)

1. **Whether to adopt the rebuilt file as the PIT membership source.** Options:
   - (a) Keep the current file. Evidence for: it is the file every published number was computed on.
   - (b) Switch from 2017 onward. Evidence for: the current file is back-extended before 2018-10, holds 459–490 names
     in 2017–2018, and carries look-ahead in 2021-06/07.
   - (c) Use the rebuilt file only for 2017-01..2018-12 and keep the current file after. Evidence for: least change to
     published ≥2019 numbers.

   Any switch is an engine change. It needs the golden-master and re-anchor procedure, and a blind replica first.
2. **Whether to backfill pre-2019 prices for the 62 leavers / 72 uncovered 2017 members** before the 2017 base rate
   or any 2017–2018 study is quoted on the rebuilt universe.
3. **Whether the 0153 amendment's 2018-01 window start should be revisited** once a switch is decided. It is not
   revisited here.
