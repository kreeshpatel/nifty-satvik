# Saturday post-mortem — 2027-01-02 18:06

**45/40 closed, 2/4 quarters -> evaluable; 89 days to the 2027-04-01 review [UNVERIFIED DATE - calendar coverage ends 2026-12-31]**

Generated from committed artifacts by `scripts/render_weekly_postmortem.py`. No number here is new: each one is reproduced from the artifact named beside it. Nothing in this page reads the sealed judge log.

## 1. Which book each headline number is about

Finding 0146: the weekly scan runs three books off one engine and the readout mixes them. A number without its book is not interpretable.

| number | value | book |
|---|---|---|
| closed trades (the readiness count) | 45 | uncapped tracker |
| expectancy | -1.21R | uncapped tracker |
| win rate | 6.7% | uncapped tracker |
| NAV | Rs.919,904.60 | capped Rs.10L book |
| Sharpe (the kill trigger) | -1.1549 | capped Rs.10L book |
| MaxDD (the halt trigger) | -14.8% | capped Rs.10L book |

**The capital book itself:** 5 closed (exact), 11 realisation event(s) — so the closure count is not the number of times money was realised. Implied realised Rs.-52,908.00 (derived, not sourced), unrealised Rs.8,441.69.

The two capped books' NAV curves are IDENTICAL over 75 sessions, so §4's MaxDD/Calmar test cannot currently separate the arms.

## 2. Gates — value, convention, and whether it fired

Conventions were ratified in `forward/prereg_swing.md` §11 on 2026-09-27, **before** the first read, so no reading could be chosen after seeing the data. Between reviews every gate is **surfaced, not applied** — the only exception is §5's mechanical halt.

| gate | reading | fired? | convention | book |
|---|---|---|---|---|
| readiness | 45 closed / 2 quarters | YES | closed-only count | uncapped tracker |
| promote | exp -1.21R, DD -14.8% | no | calendar years, daily grid | capped Rs.10L book |
| kill | -1.1549 | YES | raw-return, rf = 0 (below cash, not below the risk-free rate) | capped Rs.10L book |
| halt | -14.8% | no | daily grid | capped Rs.10L book |

**§4 grading (A-only vs base-swing):** INSUFFICIENT EVIDENCE -> default base-swing, carry A-only — A-only 45 vs base 9 closed against a floor of 20 per book.
  **Those two counts are not the same quantity** — the first is the uncapped tracker's, the second a capped book's — and this floor short-circuits before the MaxDD/Calmar branches, so it is what currently decides §4. Recorded, not repaired: repairing it is a live-rule change (0146).

## 3. Where the loss came from

Across 13 closed trades in the 2026-09-25 snapshot: realised -18.67R = designed -13.00R + beyond-stop -5.67R (9 of 13 filled past the stop).

| cohort | n | realised | beyond-stop |
|---|---|---|---|
| **funded — the book that holds money** | 2 | -2.25R | -0.25R |
| never funded — tracker only | 11 | -16.42R | -5.42R |

0147: beyond-stop slippage on the funded book is the first row. The second belongs to a book no rupee was exposed to, and must not be quoted as the book's.

Two committed conventions disagree by +1.26R: netting favourable fills gives -5.67R, counting adverse overshoot only gives -6.93R. Neither is wrong; a quoted figure should say which.

## 4. How the trades travelled

45 of 45 closed trades carry an excursion measurement. The rest have no committed price basis: the capital book never funded them, so no archived mark exists (A3).

| trade | R | MAE | MFE | capture of MFE | basis |
|---|---|---|---|---|---|
| CUB | +1.28 | -0.88 | +3.28 | +0.390 | daily_hl |
| DELHIVERY | -1.05 | -1.17 | +0.26 | -4.018 | daily_hl |
| INDUSINDBK | -0.93 | -1.31 | +1.83 | -0.507 | daily_hl |
| NESTLEIND | -1.20 | -1.56 | +1.37 | -0.878 | daily_hl |
| LTF | -1.85 | -2.14 | +1.09 | -1.702 | daily_hl |
| BAJAJ-AUTO | +3.12 | -0.61 | +8.12 | +0.385 | daily_hl |
| CANFINHOME | -2.94 | -3.77 | +0.30 | -9.846 | daily_hl |
| GLENMARK | -0.93 | -1.67 | +0.52 | -1.799 | daily_hl |
| NATCOPHARM | -0.95 | -1.17 | +0.03 | -35.055 | daily_hl |
| NLCINDIA | -1.97 | -2.38 | -0.03 | n/a | daily_hl |
| BIOCON | -1.16 | -1.37 | +0.06 | -19.863 | daily_hl |
| LINDEINDIA | -2.32 | -3.14 | +0.35 | -6.563 | daily_hl |
| MRPL | -0.29 | -0.99 | +1.05 | -0.277 | daily_hl |
| SIEMENS | -0.35 | -2.20 | +2.33 | -0.150 | daily_hl |
| 3MINDIA | -0.57 | -1.28 | +1.47 | -0.388 | daily_hl |
| GESHIP | -1.46 | -1.93 | +1.31 | -1.114 | daily_hl |
| M&MFIN | -0.78 | -0.78 | +1.50 | -0.519 | daily_hl |
| GVT&D | -0.96 | -1.24 | +1.39 | -0.691 | daily_hl |
| HINDALCO | -1.13 | -1.77 | +1.72 | -0.655 | daily_hl |
| UNIONBANK | -1.20 | -1.54 | +0.72 | -1.677 | daily_hl |
| APLAPOLLO | -3.77 | -5.63 | +1.74 | -2.167 | daily_hl |
| CCL | -2.18 | -3.56 | +0.45 | -4.794 | daily_hl |
| IKS | -1.08 | -1.31 | +1.13 | -0.955 | daily_hl |
| JSWSTEEL | -1.37 | -1.82 | +1.32 | -1.035 | daily_hl |
| SAIL | +0.03 | -2.27 | +4.65 | +0.006 | daily_hl |
| PHOENIXLTD | -0.83 | -3.61 | +2.98 | -0.279 | daily_hl |
| HINDZINC | -1.74 | -1.74 | -0.32 | n/a | daily_hl |
| USHAMART | -0.74 | -3.25 | +3.73 | -0.199 | daily_hl |
| ASTERDM | -1.91 | -2.49 | +0.32 | -5.958 | daily_hl |
| IDFCFIRSTB | -1.46 | -1.93 | +0.69 | -2.120 | daily_hl |
| ANGELONE | -1.15 | -1.77 | +0.22 | -5.211 | daily_hl |
| BANDHANBNK | -1.25 | -1.53 | +1.11 | -1.126 | daily_hl |
| CHOLAFIN | -4.53 | -4.44 | -0.08 | n/a | daily_hl |
| ABCAPITAL | -1.08 | -1.49 | +0.71 | -1.514 | daily_hl |
| POWERINDIA | -1.23 | -1.82 | +0.93 | -1.321 | daily_hl |
| MANAPPURAM | -1.15 | -1.52 | -0.21 | n/a | daily_hl |
| OBEROIRLTY | -1.56 | -1.89 | -0.06 | n/a | daily_hl |
| IIFL | -1.94 | -2.35 | +0.57 | -3.423 | daily_hl |
| TATATECH | -0.53 | -2.37 | +2.99 | -0.177 | daily_hl |
| AARTIIND | -1.95 | -1.97 | -0.17 | n/a | daily_hl |
| APARINDS | -0.71 | -1.23 | +0.31 | -2.281 | daily_hl |
| KARURVYSYA | -0.89 | -1.54 | +1.67 | -0.534 | daily_hl |
| ADANIENSOL | -1.60 | -2.18 | +0.44 | -3.660 | daily_hl |
| J&KBANK | -1.08 | -1.58 | -0.39 | n/a | daily_hl |
| CGCL | -1.33 | -2.29 | +0.58 | -2.283 | daily_hl |

A `weekly_marks` basis cannot see the intra-week extreme, so its MAE and MFE are UNDERSTATEMENTS — bounded by the true excursion, never beyond it. A capture near -1 means the trade gave back its whole favourable move and then the risk.

## 5. How the capital book managed its positions

From `results/brain/management_events.jsonl` (the engine's `event_log`, rebuilt from inception each scan). Partial bookings, stop ratchets, trail updates and halts — the decisions an exit row alone cannot show.

5 event(s) since inception; 0 dated after the previous snapshot (2026-12-24).

| date | trade | event | fraction | price | stop before -> after | reason |
|---|---|---|---|---|---|---|
| 2026-07-28 | CUB:2026-07-06 | partial_book | 0.40 | 235.39 | - | t1_done |
| 2026-08-04 | GESHIP:2026-07-28 | partial_book | 0.40 | 1483.00 | - | t1_done |
| 2026-09-15 | CUB:2026-07-06 | partial_book | 0.40 | 227.32 | - | pattern_frac |
| 2026-11-03 | MCX:2026-08-17 | partial_book | 0.40 | 3487.18 | - | t1_done |
| 2026-11-23 | MCX:2026-08-17 | partial_book | 0.40 | 3535.00 | - | pattern_frac |

Manual overrides are not in this stream (declared hole): the engine cannot see them.

## 6. Did the past change this week?

The history is rebuilt from inception every scan, so a vendor rewrite can restate or erase a past trade. From the latest `results/archive/drift_log.jsonl` entry.

| check | count | trades |
|---|---|---|
| closed trades restated | 1 | CANFINHOME:2026-07-13 |
| closed trades vanished | 0 | - |
| open trades vanished | 0 | - |
| new closures | 1 | CGCL:2026-12-14 |

Snapshot 2027-01-01 vs 2026-12-24 (8 days): **NOT clean**. Inputs changed: nifty50_csv_sha256, ohlcv_cache_sha256, ohlcv_last_bar, ohlcv_n_names, ohlcv_n_rows.

**Erased trades, declared not reconstructed** (owner option (c)):
* `ABDL:2026-09-15` — Retroactive signal, never a real-time trade: the name entered the live scan on 2026-10-16 (ADR-0017) and the from-inception rebuild placed its past signal in a past week, archived ACTIVE without ever being a FRESH card. The 2026-10-19 prod-fix removed it from the history on the 2026-10-24 rebuild.
* `HEG:2026-07-24` — Vendor truncated HEG.NS history to start 2026-07-17 after the 2026-09-07 demerger; with < 44 weeks of bars the 2026-10-03 rebuild could not form the SMA and deleted the open trade. Last archived as ACTIVE in the 2026-09-25 snapshot.
* `ZYDUSWELL:2026-08-31` — Retroactive signal, never a real-time trade: the name entered the live scan on 2026-10-16 (ADR-0017) and the from-inception rebuild placed its past signal in a past week, archived ACTIVE without ever being a FRESH card. The 2026-10-19 prod-fix removed it from the history on the 2026-10-24 rebuild.

## 7. What this page does not contain

* **The AI judge stream.** `results/judge_log.jsonl` is sealed until the first review read (>= 2 quarters from 2026-08-01 AND >= 100 resolved verdicts). This renderer never opens it.
* **Owner overrides.** No source exists — the engine cannot see a discretionary deviation, and an empty column would read as 'none happened'. A declared hole, not a zero.
* **Any number computed here.** Every figure is reproduced from a committed artifact; if one looks wrong, the artifact is wrong, and the diagnostic that wrote it is named above.

*Capital book: 5 position(s), cash Rs.90,322.15, NAV Rs.919,904.60.*

