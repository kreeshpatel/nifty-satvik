# A. The `grade` column of the uncapped substrate (owner item A, 2026-12-04)

**Goal line.** This is Build track item 2 (research lab), and register row 22. Before any past study is re-read, it
establishes whether the column the independent audit flagged ever fed a result. Measurement only: no study
conclusion is changed.

## What the exporter writes [measured]

`pipelines/report/export_all_trades.py`:
- `:41` `a_set = R94.grade_a_entries(P)`, the scan's own Grade-A set. These are `(ticker, e0)` pairs, where `e0` is
  the first session of the entry window (`scripts/run_bhanushali_weekly_rank.py:553-592`: top-5 by CRS distance per
  ISO week).
- `:48-50` the ledger is produced with `a_grade=a_set`, so **every row in the default export is a Grade-A trade**.
- `:67-71` sets `grade = "A"` only when the fill date **equals** the window's first session (`P[tk]["dates"][e0]`).
  Otherwise it sets "B".

**So the column means "filled on the entry window's first session". It does not mean Grade A.** The 'B' rows are
Grade-A trades that filled later in the week.

## Check against the scan's grade logic [measured, `rows.csv`]

`pipelines/diagnostics/grade_column_audit_2026_12.py` tests all 971 rows. It recomputes each row's entry window with
the exporter's prep and checks it against `grade_a_entries`.

| column | scan says Grade A | filled on window's first session |
|---|---|---|
| A (809) | 809 | 809 |
| B (162) | 162 | 0 |

- All 971 rows are Grade A. `grade` equals "filled on the window's first session" on 971 of 971.
- **Confirmed.** 20 hand-checked rows (10 A, 10 B, random) all show window start = Monday, and a 'B' fill 1–3 sessions
  later, for example HONAUT window 2020-08-24, fill 08-25; CDSL window 2025-06-09, fill 06-12.

## Who used the column [measured: grep of every .py/.ipynb/.js/.yml/.md/.json for the file and for `grade ==`]

| study / result | how it selects Grade A | used the CSV column? | delta |
|---|---|---|---|
| #242 stop forensics | `R94.grade_a_entries(P2)` → `backtest(a_grade=)`, `pipelines/diagnostics/diag_stop_forensics_2026_12.py:593` | no | 0 |
| #244 sizing / clusters | `R94.grade_a_entries(ctx.P)`, `diag_sizing_cluster_2026_12.py:154,169` | no | 0 |
| #246 sizing run 2 / index sleeve | imports `diag_sizing_cluster_2026_12` (same set), `explore_index_sleeve_2026_12.py:405` | no | 0 |
| #250 RP-04 D4 | `ctx.a_grade("default")` → `grade_a_entries`, `explore_rp04_after_tax_2026_12.py:440`; `nq/lab/ensemble.py:73-80` | no | 0 |
| #254 fill vs stop | `R94.grade_a_entries(P)`, `diag_fill_vs_stop_2026_12.py:212,254` | no | 0 |
| #256 stop definition, incl. "655 pre-guard Grade-A fills" | `R94.grade_a_entries(P)`, `diag_stop_definition_2026_12.py:5,110` | no | 0 |
| #259 card-stop backtest | `ctx.a_grade("default")`, `diag_card_stop_backtest_2026_12.py:40` | no | 0 |
| live scan cards | `signals[...]["grade"] == "A"` from the scan itself, `scripts/run_bhanushali_cron.py:926` | no | 0 |
| #270 E1 clean-room comparison | the comparison reads every engine row in the window (`compare.py`); `swing_clean_room.py:412` filters the clean room's **own** signals on its own top-5 grade, not the CSV column | no | 0 (the rerun reproduced the original ledger byte-for-byte, hash `729a3502…`) |
| formula parity (#268) | reads entries; no grade filter | no | 0 |

**The delta is 0 for every study the owner named, and the column has no consumer at all.** Each study recomputes Grade A
from the scan's function and never reads the CSV. The `tv_review_*.csv` exports carry no grade column.

**Correction (same day, before the report):** a first draft of this table said the E1 comparison filtered the engine
ledger on `grade=='A'` and dropped 162 trades. The grep had matched the clean room's filter on its own signals. The
E1 rerun shows the comparison used every engine row (`forward/FAULT_REGISTER.md` row 27).

## Artifact check

1. **A Python reader might be missing from the grep.** This was ruled out by searching every tracked file type for
   both the filename and `grade ==`.
2. **The exporter could have run in "all" mode.** In that mode B would mean non-A. The committed file has 971 rows,
   and every row is in `a_set`, so it is the A-only export.
3. **Weekday vs window start.** A Tuesday window after a Monday holiday counts as the first session. The test uses
   the window's own start date, not the weekday.

## Rename (owner decision 5, 2026-12-04)

The exporter now writes this column as `first_day_fill` (True where it wrote "A", False where it wrote "B"). The
committed `all_trades_uncapped.csv` was mapped in place: 809 True, 162 False, and no other value changed
(`tests/test_first_day_fill_column.py`). The audit script above reads either name, so `rows.csv` reproduces. No study
was rerun or changed.
