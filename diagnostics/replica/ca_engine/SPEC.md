# Blind-replica spec: corporate-action classification, replay 2023-01-01..2024-12-31

**Revision 2 (2026-11-29, owner hold filter):** parsing steps 3 and 5, the priority list and rule 2 changed. Write `replica_decisions_v2.csv` (keep the first run's `replica_decisions.csv`).

Do NOT read `nq/data/ca_engine.py`, `pipelines/diagnostics/ca_engine_replay.py`, `tests/test_ca_engine.py` or any
file under `diagnostics/research/explore/` dated 2026-11-29. Implement from this text only. Write `replica.py`,
`replica_decisions.csv` and `RESULT.md` in this folder (`C:/ns-ca/diagnostics/replica/ca_engine/`).

## Inputs
- Exchange prices: `C:/ns-ca/data/bhavcopy.parquet` (columns date, symbol, series, prev_close, open, high, low,
  close, volume, deliv_qty, deliv_pct, source). Use series EQ, BE and BZ only. If a (symbol, date) appears in
  more than one of those series, keep the first row after sorting by symbol then date (stable sort; original
  order otherwise).
- Announcements: `C:/ns-ca/diagnostics/research/foundation_audit_2026Q3/corpactions_raw.parquet` (columns
  include symbol, exDate, subject). Strip whitespace from symbol and subject. exDate parses as a date.

## Exchange gap
For each symbol, order its rows by date. last_close = the close of that symbol's previous row. Keep rows with
last_close > 0 and open > 0. **g = open / last_close** (raw prices; NSE does not adjust prev_close).

## Parsing an announcement subject (collapse runs of whitespace first; case-insensitive)
1. `bonus A:B` (integers), unless the subject mentions "debenture" or "preference": kind BONUS, factor B/(A+B),
   ratio "A:B".
2. Otherwise `split` or `splt` or `sub-division`/`sub division`, then `from` or `frm`, then `rs`/`re` (optional
   dot) and a number X, then later `to`, `rs`/`re` and a number Y, with Y < X: kind SPLIT, factor Y/X,
   ratio "FV X->Y".
3. Otherwise, first match in this order of words: demerger → DEMERGER; rights → RIGHTS; scheme, arangement,
   arrangement, amalgamation → SCHEME; capital reduction → CAPITAL_REDUCTION; consolidation → CONSOLIDATION;
   buy back, buyback → NONE.
4. Otherwise `div` or `dividend`, then a `rs`/`re` amount: kind DIVIDEND, cash = the amount.
5. Otherwise NONE (AGM, EGM, interest, redemption and anything unrecognised never create an event).

## Announcements per (symbol, ex-date)
Drop exact duplicate (symbol, ex-date, subject) rows. Then, per (symbol, ex-date):
- if two BONUS/SPLIT rows with different ratios fall on the same day, combine them: factor = product of the two,
  kind = the first one seen (in file order);
- otherwise keep the most consequential row by priority BONUS = SPLIT (0) < DEMERGER = SCHEME = CONSOLIDATION =
  CAPITAL_REDUCTION (1) < RIGHTS (2) < DIVIDEND (4) < NONE (9); ties keep the first seen.

## Which rows to classify
Exchange rows with date in 2023-01-01..2024-12-31 where |g - 1| > 0.15 OR an announcement exists for that
(symbol, date). Plus announced BONUS/SPLIT (symbol, ex-date) in the window that have no exchange row (classified
with g missing).

## Rules (announcement source counted as reachable; there is no vendor input)
With the day's announcement `a` (if any):
1. a is BONUS/SPLIT:
   - g missing → PENDING ("no exchange prices yet");
   - |g / factor - 1| <= 0.20 → AUTO_APPLY, factor = the announced factor;
   - otherwise → HOLD ("inconsistent").
2. a is DEMERGER, SCHEME, RIGHTS, CONSOLIDATION or CAPITAL_REDUCTION → HOLD (always). a is NONE → no decision.
3. a is DIVIDEND → DIVIDEND (cash = amount).
4. No announcement: no decision (a large gap with a reachable announcement source and nothing announced is a
   genuine price move).

## Output
`replica_decisions.csv`: symbol, date (YYYY-MM-DD), classification (BONUS/SPLIT/DEMERGER/SCHEME/RIGHTS/
CONSOLIDATION/CAPITAL_REDUCTION/DIVIDEND), rule (AUTO_APPLY/HOLD/DIVIDEND/PENDING), factor (6 decimals, blank if none). One row per decision, sorted by
date then symbol. In RESULT.md report the counts by rule and by classification, and list any ambiguity in this
spec and the reading you took.
