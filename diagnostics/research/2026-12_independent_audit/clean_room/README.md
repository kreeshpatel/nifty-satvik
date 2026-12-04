# Clean-room replica of the NSE weekly-swing book

**Goal line.** This serves mission verification rule 3: an independent re-derivation, from the written spec
alone, of the trade generator behind the live swing book. It changes nothing live, needs no owner decision
to run, and spends no trials.

**Verdict against the owner's pre-stated pass mark (≥95% of trades identical; CAGR within 1pp): FAIL on
both.** 27.3% of trades are identical and 53.8% match on entry. The identically defined aggregate's CAGR
gap is +6.2pp. Most of the gap comes from four spec readings where the engine chose differently, from
vendor dividend adjustment, and from one export-label defect. None of it proves the engine's signal maths
wrong. Details follow, method first.

---

## 1. Independence: what was read, what was not

- **Not read:** any engine, lab, metrics, pipeline, model or test code. This includes everything under
  `nq/` and `scripts/run_bhanushali_*`. `swing_clean_room.py` imports pandas and numpy only and reads raw
  files.
- **Specs read:** `docs/WEEKLY_SWING_STRATEGY.md`, `docs/BHANUSHALI_STRATEGY.md`,
  `docs/BHANUSHALI_REPRODUCE.md`, ADR 0008/0009/0010/0017, `skills/repo-map/SKILL.md` (prose only),
  ADR 0001, `docs/MOMENTUM_ENGINE_DESIGN.md`, `docs/references/plausibility_anchors.md`.
- **Read beyond the given list (disclosed):** `research/substrate/tv_review/RULES_SPEC_spec.pdf` and
  `RULES_SPEC_live.pdf`. These are prose rule sheets with no code and no trades. The listed specs never say
  which rule set produced `all_trades_uncapped.csv`, and these sheets do. I used them for the
  discipline-lever wording (ext cap, R cap) and the P2 exit list.
- **Order of work.** The code was written and all six variant ledgers were saved first. They were then
  hashed (`FROZEN_BEFORE_COMPARISON.sha256`, 21:26:30 local) before the engine file was opened. Nothing in
  `swing_clean_room.py` changed after that point. All post-comparison work (`diagnose.py`,
  `hypothesis_rank.py`, `classify.py`) is diagnosis and never feeds back into the ledger.
  `trades_P2_disc_A_rebuilt.csv` and the other `*_rebuilt` files come from the same frozen code; that run
  started before the freeze and finished after it.

## 2. Data, window, universe

| item | choice | why |
|---|---|---|
| prices | `data/bhavcopy.parquet`, frozen snapshot sha256 `7e4fbc6a…09e`, 2019-01-01..2025-08-07 | live file was still downloading; snapshot taken at 21:22 after 2019–2024 was complete (243/250/247/248/245/246 sessions) |
| series | EQ; BE then BZ only on dates with no EQ row (A1) | spec silent |
| missing sessions | 2019-09-30 (downloader stored a stale copy), plus every Saturday/muhurat special session | data gap, declared |
| CRS denominator | `research/exports/benchmark_nifty50.csv` (sha `53aef292…`), ISO-week last close | REPRODUCE §2.3 |
| membership | **`nifty500_membership_v2.csv`** (sha `5a06411a…`; byte-identical to `nifty500_membership.csv`) | the comparison ledger is dated 2026-07-18, before `_rebuilt` existed (2026-12-03). `_rebuilt` was run as a sensitivity and matches worse (49.0% vs 53.8% on entry) |
| symbol stitching | alias groups from `nifty500_membership_rebuilt.parquet`; two symbols are stitched only if they never trade concurrently for more than 5 sessions | renames (e.g. IIFLWAM→360ONE); refuses false merges such as BAJAJHLDNG\|BAJAJAUTO |
| universe | every canonical name that appears in v2 (787; 770 with data), ≥300 daily bars in the dataset (A12) | REPRODUCE §3.1 |
| entries | fill date in 2019-01-01..2024-06-30. **No entry after 2024-06-30 was generated or read.** Engine rows past that date are dropped on load | sealed slice |
| effective window | no bars before 2019 means the 44w SMA plus 13w slope is not warm until ~2020-W05. **The comparison window is fixed at 2020-04-01..2024-06-30**, stated in `compare.py` before the engine file was opened; a 2021-03-01 sensitivity is also reported | warm-up |

**Corporate actions (A2). This is a data finding as well as a method choice.** The supplied CA files hold
demergers only, plus one 2026 TECHM bonus. There is no split/bonus register. I also checked bhavcopy's
`prev_close` as a source of exchange adjustment factors: it is **not** adjusted on ex-dates (HDFCBANK's 1:2
split on 2019-09-19 shows prev_close 2187.75, unadjusted). So:
- demergers come from the register, with the factor measured as ex-date open ÷ prior close;
- splits and bonuses are **detected** from prices. The rule: close ratio < 0.72 and open ratio < 0.75;
  snap the open ratio to the nearest clean ratio (1/2, 2/3, 1/3, 1/4, 1/5, 2/5, 3/5, 1/6, 1/8, 1/10, 1/20)
  within 12%; no recovery above 0.85 within 10 sessions; and a 20-day volume ratio ≥ 1.1 or a snap distance
  ≤ 4%. The log is in `ca_events_detected_v2.csv`.
- **Not adjusted:** dividends, rights issues, and bonuses smaller than about 1:3. The engine's vendor
  series *is* dividend-adjusted (§6.2).

## 3. Rules implemented, with the spec line for each

Constants follow REPRODUCE §3.7. Ambiguity ids (Axx) refer to §4.

| # | rule | implementation | spec line |
|---|---|---|---|
| 1 | weekly bars | ISO (year, week); open = first day's open, high = max, low = min, close = last; week-end = last daily bar | REPRODUCE §3.2 |
| 2 | 44w SMA | rolling 44 of weekly close over the stock's own traded weeks (A5); **SMA, never EMA** | REPRODUCE §3.3; owner fact |
| 3 | slope | `wsma[t]/wsma[t-13]-1 ≥ 0.03` | REPRODUCE §3.3.1 |
| 4 | above / touch | `close > wsma`; `low ≤ wsma*1.07` and `close > wsma` | §3.3.2–3 |
| 5 | quality green | `close > open` and `(close-low) ≥ 0.5*(high-low)` | §3.3.4 |
| 6 | CRS | `RS = close/N50_weekly_close`; `RS > SMA40(RS)`; `crs_dist = RS/SMA40-1` | §3.3.5 |
| 7 | Grade A | top 5 by `crs_dist` per setup week among **all** signals; membership not consulted at ranking; ties by symbol (A13) | STRATEGY §7; repo-map 2.5 (D6 default) |
| 8 | entry window | the ISO week after the setup week (A6); first daily open in `[low_s, high_s]`, inclusive (A7) | REPRODUCE §3.4 |
| 9 | membership | v2 member on the fill day, inclusive interval ends (A8, A11) | REPRODUCE §3.1; repo-map 2.5 |
| 10 | one position per name | a later signal is skipped while the name is held, up to and including the exit date (A14) | STRATEGY §6 |
| 11 | ext cap (disc) | if the first in-range open is more than 20% above the setup-week 44w SMA, the trade is skipped (A15) | ADR 0009; RULES_SPEC §3 "skip the trade entirely" |
| 12 | stop (disc) | `max(setup-week low, entry×0.90)` | ADR 0009; RULES_SPEC §4 |
| 13 | exits, P2 | evaluated at each weekly close from the entry week on; filled at the next session's open; order: stop (`close ≤ stop`) → half at `close ≥ entry+2R` (A19) → 20-day SMA×0.96 ratchet trail after the half, same week (A9) → blow-off (MFE ≥ 2.5R from intraweek highs since entry, week high > prior max high, close in the lower third, not the entry week) (A16) → wk20 trail (MFE ≥ 2R, `close < SMA20w×0.96`) → 52w backstop (calendar ≥ 364 days from the fill) (A10b) | RULES_SPEC §5; ADR 0008 |
| 14 | exits, 0094 | stop → half → 20d trail → 13-week cap (calendar ≥ 91 days) (A10) | REPRODUCE §3.6 |
| 15 | exits, config P | 40% resting limit at +2R intraweek; 40% on blow-off; rest (and any unfilled pattern tranche) on a weekly close < 44w SMA (A17); stop on everything | ADR 0010 |
| 16 | R | gross; `Σ frac_leg × (px_leg − entry)/(entry − stop)`; `R_net` with per-leg costs also saved | RULES_SPEC §6 |
| 17 | capital book | ₹10L; 2% of equity at the previous close; notional cap 20% (disc); 5% of 20d ADV; tiered slippage + 0.13%; day by day, strongest CRS first within a day (A18); skip if unaffordable | REPRODUCE §3.5, §4 |

**Variants produced, all frozen before comparison:** `0094` (frozen base), `P2_disc` (P2 exit + discipline),
`P_disc` (config P + discipline). Each was run with grade filter ALL and A, giving six ledgers, concatenated
in `trades_clean_room.csv` (`variant` column).

**Variant compared (chosen from the engine file's metadata, not from match rates).** Its reason vocabulary
(`blowoff`, `wk20`, `time`, `*_half`) is the P2 exit set. `risk_pct` tops out at 10.0% (R cap on) and
`ext_vs_sma` at 20.0% (ext cap on). That makes it P2_disc. The choice between A and ALL used trade density
(~90/yr, A-like), which is a result-like statistic, so every variant's match rate is reported below.

## 4. Spec ambiguities (each is a finding: the spec cannot be implemented twice the same way)

| id | where the spec is silent or contradicts itself | clean-room decision | what the engine evidently does (inferred from its ledger) |
|---|---|---|---|
| A1 | which NSE series | EQ, then BE/BZ | unknown (vendor) |
| A2 | split/bonus/dividend adjustment; no split register supplied; RULES_SPEC §8 says "unadjusted for dividends" but REPRODUCE §2.1 says `auto_adjust=True` | splits/bonuses detected, demergers from register, no dividends | **dividend-adjusted** (trade returns contain paid dividends: BANKBARODA, GSFC, NTPC, OIL, CANBK) |
| A5 | rolling windows over traded weeks or calendar weeks | traded weeks | unknown |
| A6 | "following week": the next ISO week, or the stock's next traded week | next ISO week | consistent |
| A7 | range inclusive? | inclusive | consistent |
| A8 | membership date: fill day or window activation day (repo-map 2.5 says "activation day") | fill day | unresolved |
| A9 | is the 20d trail armed in the same week the half books? Initial trail can sit above the close | yes | unresolved |
| A10/A10b | how "13 weeks" / "52 weeks" are counted | calendar days from the fill | **52w: engine exits one week earlier** (3/3 cases) |
| A12 | "≥300 daily bars": at signal time or in total | in total | unresolved |
| A13 | top-5 tie-break | symbol ascending | unresolved |
| A14 | re-entry on the exit day | barred | unresolved |
| **A15** | ext cap: "skip the trade entirely" (RULES_SPEC §3) vs "skip any fill priced >20%" (ADR 0009) | the trade dies at the first over-cap in-range open | **skips that day and fills a later in-range open under the cap** (40 engine-only trades; the hypothesis test raises weekly Jaccard from 0.577 to 0.649) |
| **A16** | MFE for arming blow-off/wk20: intraweek high or close; "new high" relative to what | intraweek high since entry; new high vs prior daily highs since entry | engine arms later or less often (26 exits); consistent with close-based MFE |
| A17 | config P: what closes the unfired pattern tranche; is the SMA-break active from day 1 | SMA break closes all non-limit shares from day 1 | not compared (the engine file is P2) |
| A18 | capital book: "descending crs_dist" across days or within a day | within a day (causal) | not compared |
| **A19** | half at +2R: "decided at the weekly close, executed at the next Monday's open" (REPRODUCE §3.6, RULES_SPEC §5) vs "when price reaches entry+2R sell half" (STRATEGY §6) | Monday open | **books the half at exactly entry+2R**, gross: with the half repriced at 2R, 217/234 same-exit pairs agree within 0.10R vs 143 under Monday open. On this ledger Monday-open R exceeds 2R-half R by +0.30R per half trade (+56.4R over 191) |
| A20 | what the `grade` column in the uncapped ledger means | spec: top-5 CRS | **`grade=='A'` iff the fill is on the first session of the entry week** (592/593 A; 0/120 B). Every Monday fill is A and every Wednesday–Friday fill is B |

## 5. Results

### 5.1 Match against the pass mark (window 2020-04-01..2024-06-30, P2_disc_A, v2 membership)

| | clean room | engine | |
|---|---:|---:|---|
| trades in window | 381 | 419 | [measured] `comparison_summary.json` |
| union / matched on (name, entry date) / identical | 520 / 280 / **142** | | [measured] |
| **identical %** (same entry, exit date, reason, risk within 0.5pp, R within 0.10) | **27.3%** | | pass mark ≥95%: **FAIL** |
| matched-on-entry % | 53.8% | | [measured] |
| total R, closed (gross) | 358.3 | 391.1 | −8.4% [measured] |
| mean R / win rate | 0.940 / 55.1% | 0.933 / 58.0% | [measured] |
| **equal-risk R-book CAGR** (1% risk per trade, yearly return = 1% × ΣR of trades exiting that year, geometric) | 64.2% | 58.0% | **gap +6.2pp; pass mark ≤1pp: FAIL** [measured] |

The R-book is an identically defined aggregate. It is **not** a strategy return. The engine file is an
uncapped ledger with no equity curve, so no engine capital-book CAGR exists for this window, and the
committed books (24.7%, 20.2%, 27.2%) cover 2017–2026 on a different universe. For the record, the
clean-room capital book (P2_disc_A, ₹10L, 2020-03-02..2024-07-01) has CAGR 22.2%, Sharpe 1.07 and MaxDD
−33.7% [measured, `run_summary_v2.json`]. With `_rebuilt` membership the same code gives 28.2%. That is a
6pp swing from the universe file alone, the chaos ADR 0009 describes.

Yearly R sums by exit year (R-book ÷ 100): clean 2020 86.8 · 2021 40.8 · 2022 −3.7 · 2023 115.7 ·
2024 118.7; engine 67.7 · 62.7 · 12.8 · 133.7 · 112.0 · 2025 2.3 [measured].

Match % for every variant (entry / identical): P2_disc_A 53.8/27.3 · P2_disc_ALL 13.7/7.1 ·
0094_A 43.0/9.2 · 0094_ALL 12.9/2.6 · P_disc_A 50.7/15.7. With the 2021-03-01 window start, P2_disc_A is
55.1/28.7 [measured].

### 5.2 Every mismatch, by cause (`mismatches.csv`, 378 rows = 520 − 142)

| cause bucket | rows | mechanism |
|---|---:|---|
| **spec ambiguity** | **150** | A19 half fill price (79 pairs, R only); A15 ext cap per-day (40 engine-only); A16 MFE arming / new-high (28 pairs); A10b 52w off-by-one (3) |
| **data difference** | **173** | signal pool differs, so the top-5 differs (54 engine-only, 57 clean-only); condition fails by a small margin, mostly high-dividend names (34 engine-only); dividend-driven R, stop or trail differences (20 pairs); fill day differs (4 + 3); risk differs (2) |
| data difference, unverifiable | 20 | clean-only trades in names the engine ledger **never** trades in 2017–2024H1 (BEL, HAL, ACC, ADANIPORTS, JSWSTEEL, PFC, EICHERMOT, …). Possibly the RULES_SPEC §8 split-exclusion export filter; cannot be checked without engine data |
| cascade | 28 | the name was held by an upstream mismatched trade |
| clean-room bug | 1 | PNBHOUSING: April 2023 rights issue not adjusted (detector only catches ratios < 0.72), producing a false stop |
| unresolved | 6 | exit differs; not attributable without engine internals |

**Main-engine bugs: none proven in the signal maths.** CRS values on matched trades agree to a median of
−0.0017. Suspected engine or export defects, labelled as suspicions:
1. **A20, export label [measured, inferred as a defect].** The ledger's `grade` encodes "filled on the
   first session of the week", not top-5 CRS. Any study that filtered this file on `grade=='A'` filtered by
   fill day. Check whether "Grade-A only 1.17 vs 1.29" (RULES_SPEC §7) or the tv_review samples used it.
2. **A19 [measured, inferred].** The half books at exactly +2R although the docs trigger it on a weekly
   close and fill it at Monday's open. If the trigger really is close-based, 2R is not an achievable price
   (the gap is +0.30R per half trade, conservative on this sample). If the trigger is an intraweek limit,
   REPRODUCE §3.6 and RULES_SPEC §5 are wrong.
3. **A15 [measured, inferred].** The engine lets an over-cap Monday open roll to a later day. RULES_SPEC §3
   says the trade is skipped entirely. Either the doc or the engine is wrong.
4. **Data, not engine:** the demerger register calls itself "COMPLETE … 2019-01-01 onward" but omits
   PEL 2022-08-30, NIITLTD 2023-06-08, GFLLIMITED 2019-08-06 and SUVEN (relisted 2020-02-03) [measured,
   `ca_events_detected_v2.csv`]. RULES_SPEC §8 ("unadjusted for dividends") contradicts what the ledger
   shows.

### 5.3 Smallest inputs reproducing each divergence

- A15: ABFRL, setup week ending 2024-04-26 (engine fill 2024-05-02, Thursday). The clean room rejects the
  first in-range open at the 20% cap.
- A19: GREENPLY 2017-01-30 in the engine file: R 2.29 = 0.5×2 + 0.5×2.574. Same mechanism in the window on
  most `blowoff_half`/`trail` pairs.
- A16: CERA 2023-02-06: clean-room blow-off 2023-02-27 with no half; engine trail 2023-07-17.
- A20: any engine row; `grade` against weekday and first session.
- A10b: ERIS 2020-08-10: clean room 2021-08-16, engine 2021-08-09.

## 6. Ways this comparison could be an artifact (rule 2)

1. **Data vintage, not rules.** Bhavcopy plus my detected factors against a dividend-adjusted vendor series
   moves borderline signals (slope 0.026–0.030 against the 0.03 floor; CRS within ±0.01) and every top-5
   they touch. *Not ruled out. It is the largest single bucket (173).* A dividend-adjusted rerun would
   separate it, but needs a dividend file this folder was not given.
2. **The engine file is an export, not the engine.** It is filtered (split exclusion; 20 large caps
   absent), mislabelled (A20), and dated 2026-07-18, before later engine changes (CA engine, PIT fixes).
   *Not ruled out.* The comparison is against that export as it stands.
3. **Warm-up and boundary cascade.** There are no pre-2019 bars, so engine positions opened before
   2020-04 can block names. *Partly ruled out:* the 2021-03 sensitivity moves the match by only 1.3pp.
4. **Key choice inflates mismatch counts.** A one-day fill shift counts twice (engine-only plus clean-only;
   seven cases). *Measured, small.*
5. **Variant selection used a result-like statistic** (trade density). *Mitigated:* all six ledgers were
   frozen beforehand and every variant's match rate is reported.
6. **The membership file changes the answer by ~5pp of match** (v2 vs rebuilt). *Measured.* v2 is the
   better match and the plausible input to the July ledger.
7. **The R-book CAGR is a construct.** Tiny-risk trades dominate it: e.g. PVRINOX 2022-08-29 has risk
   0.28% and returns +18.6R, the same mechanism as the anchors' VMART ₹0.05 case. *Not ruled out.* The
   CAGR gap should not be read as a strategy-return gap.

## 7. 0001 momentum: **not attempted: spec insufficient**

The run of record (21.73% / 1.130) is stated as non-reproducible in-process (anchors §6 table). The specs I
was given lack the inputs to rebuild it: PIT Debt/Equity fundamentals (`solvent_universe_mask`), the
circuit-proxy screen, two-pass slippage, STCG accrued inside compounding, and the `research/0001-…/prereg.md`
that fixes the gates. There is also no committed 0001 yearly table to compare against. No 0001 code was
written.

## 8. Files

`swing_clean_room.py` (implementation) · `trades_clean_room.csv` (all six frozen v2 ledgers) ·
`trades_<variant>_<membership>.csv` · `FROZEN_BEFORE_COMPARISON.sha256` · `compare.py` ·
`comparison_summary.json` · `mismatches.csv` (classified) · `mismatches_raw_*.csv` ·
`diagnose.py` / `diagnosis_P2_disc_A.csv` · `hypothesis_rank.py` (diagnostic only) · `classify.py` ·
`ca_events_detected_*.csv`, `stitch_log_*.csv` · `equity_*.csv`, `run_summary_*.json`. No raw NSE data is
stored here; the bhavcopy snapshot lives in the session scratchpad.
