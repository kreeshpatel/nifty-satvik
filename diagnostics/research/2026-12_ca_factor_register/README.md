# D. Corporate-action factor corrections, missing demergers, record-date guard (owner item D, 2026-12-04)

**Goal line.** This is Build track item 1 (data platform; CA engine #225). It corrects the 11 factors where the E2
gap test disagreed with the vendor, adds the 4 demergers the register omitted (fault register rows 23 and 26), and
stops a raw price gap from ever creating a split/bonus factor on its own. **PR not merged.**

## Evidence [measured, `bc_evidence.csv`]

- **Source:** the exchange's bc file inside the daily PR zip on nsearchives.
- **Script:** `pipelines/diagnostics/ca_evidence_bc_2026_12.py`. It read the zips for the 20 sessions up to each
  ex-date: 220 of 230 read, at ≤ 2 requests/s, in memory.
- **Output:** only the matching rows (symbol, ex-date, record date, purpose, file name) are committed. No zip is.
- **Result:** every one of the 15 events has its record in the bc file.

| event | gap test said | exchange record | correct factor (basis) | vendor |
|---|---|---|---|---|
| BORORENEW 2020-03-06 | bonus 3:1 (0.25) | DEMERGER | 0.251589 (demerger, already in the demerger register) | 0.251589 |
| BRIGADE 2020-03-23 | bonus 1:5 | interim dividend Re 1 | 1.0 (no share event) | 0.9936 |
| HAL 2020-03-23 | bonus 1:5 | interim dividend Rs 33.25 | 1.0 | 0.9412 |
| ONGC 2020-03-23 | bonus 1:5 | interim dividend Rs 5 | 1.0 | 0.9309 |
| CONCOR 2019-02-04 | bonus 1:5 | BONUS 1:4 | 0.800 | 0.800 |
| HERITGFOOD 2023-01-20 | bonus 1:1 | RIGHTS 1:1 at face value | 0.507112 (rights, issue 5, P_cum 351.50) | 0.507112 |
| IIFL 2019-05-30 | bonus 1:1 | SCHEME OF ARRANGEMENT | 0.555043 (demerger, already registered) | 0.555043 |
| PNBHOUSING 2023-04-05 | bonus 1:5 | RIGHTS 29:54 at 275 | 0.828240 (rights) | 0.828240 |
| RITES 2019-08-08 | bonus 1:5 | BONUS 1:4 | 0.800 | 0.800 |
| SIEMENS 2025-04-07 | bonus 1:1 | DEMERGER | 0.586999 (demerger, already registered) | 0.586999 |
| SONATSOFTW 2022-09-08 | bonus 1:5 | BONUS 1:3 | 0.750 | 0.750 |

**The vendor was right in all 11 cases; the gap test was wrong.** Every corrected factor matches the vendor within
0.5%. On the three dividend days the vendor's factor is the dividend back-adjustment. HERITGFOOD's issue price is the
face value, Rs 5 [assumed from "premium Rs 0"]. PNBHOUSING's is FV 10 + premium 265 [assumed FV 10].

**Missing demergers added to `data/corporate_actions_demerger_register.csv`:**
- GFLLIMITED 2019-08-06
- SUVEN 2020-01-21
- PEL 2022-08-30
- NIITLTD 2023-06-08

Each is tagged `AUDIT MISS:` with its bc record and `vendor_treatment = NOT_IN_VENDOR_CACHE`: none of the four
symbols is in `data/ohlcv.pkl` [measured]. The implied factor is the exchange ex-date gap. `convention` stays
UNDECIDED (binder §10).

## Record-date guard (`nq/data/ca_engine.py`)

- `classify` may return PROVISIONAL (a factor from the raw gap) only when a bc-file entry **of the same kind**
  (BONUS/SPLIT) lies within `RECORD_SESSIONS = 5` sessions of the gap (`record_entry`, found by `_record_near` in
  `decide`). Otherwise the event HOLDs, with the note "record-date guard".
- **It only reduces actions:** it can turn an apply into a hold, and never a hold into an apply.
- **Live effect: none** [inferred]. `config/ca_engine.json` already sets `provisional: false` (owner 2026-11-29), and
  the engine runs in SHADOW. The guard covers the code default (`provisional=True`) and any future switch.

## Tests

- `tests/test_ca_factor_corrections.py`, 39 tests:
  - each factor follows from its exchange record (bonus via `bonus_factor` and `parse_announcement`; rights via the
    theoretical ex-rights price; dividend days = 1.0);
  - each agrees with the vendor;
  - each replaces a standard-ratio gap-test factor;
  - each held position restates correctly (shares ÷ f, prices × f, rupee cost unchanged).
- `tests/test_ca_engine.py`, 26 tests:
  - the crash day (BRIGADE, HAL, ONGC at their 2020-03-23 gaps) creates **no factor** (all HOLD);
  - a gap alone HOLDs;
  - a dividend entry does not satisfy the guard;
  - PROVISIONAL still fires with a same-kind record one session away.
- `tests/test_demerger_register.py`, 7 tests: AUDIT MISS rows must cite the bc file and lie inside the audit window.

## Every committed result that changes (old -> new)

Search: every committed result that reads the CA engine, the factor register or the E2 classification
(`diagnostics/research/2026-12_usage_lists/`, plus a grep for the replay outputs).

| committed result | field | old | new | source |
|---|---|---|---|---|
| `diagnostics/research/explore/2026-11-29_ca_engine_replay.json` (2019-01..2026-06, exchange-only reading) | PROVISIONAL factors created from the gap alone | 1,849 | **0** | [measured] `ca_engine_replay_2019_2026_with_guard.json` |
| same | false-positive PROVISIONAL (no BONUS/SPLIT announced within ±3 sessions) | 1,553 (DEMERGER 14, RIGHTS 11, DIVIDEND 6, SCHEME 1, none 1,521) | **0** | same |
| same | recall of real events by the gap alone | 52.08% all / 59.26% standard | **0% / 0%** (they HOLD instead) | same |
| same | HOLD decisions | 4,772 | **6,621** | same |
| same, FULL reading (announcements reachable, `provisional=False`) | every field | — | **unchanged** | same |
| `..._ca_engine_replay_2021_2026.json` (exchange-only) | PROVISIONAL / false positives / HOLD | 690 / 424 / 1,862 | **0 / 0 / 2,552** | [measured] `ca_engine_replay_2021_2026_with_guard.json` |
| `diagnostics/research/2026-12_independent_audit/data_audit/summary.json` | `standard_ca_vendor_disagrees` | 11 | **0** against the corrected record | [inferred] from `data/corporate_actions_factor_corrections.csv` |
| same | `by_class.standard_bonus` | 158 | **150** (3 dividend days, 2 rights, 3 demergers/schemes leave the class) | [inferred] |
| `data/corporate_actions_demerger_register.csv` | events | 38 | **42** | [measured] |
| swing engine, substrate, every swing study, 0001, RP-04 | any number | — | **unchanged**: they read vendor prices, and the vendor already used the correct factor in all 11 cases | [inferred] from `2026-12_usage_lists` (2 substrate trades touch these events, both priced on the correct factor) |

**Live: unchanged** [inferred]. The live CA engine runs with `provisional: false` (`config/ca_engine.json`), so it
never takes the exchange-only path the guard closes.
