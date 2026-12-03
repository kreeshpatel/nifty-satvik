# Stop-definition mismatch: engine stop vs card/record stop

**Class: MEASUREMENT. It is a record for the January review and proposes no rule change.**
- Method: [`2026-12_stop_definition_METHOD.md`](2026-12_stop_definition_METHOD.md), committed 0eb0858 before compute.
- No trial counter moves. No sealed read: the backtest's last bar is 2024-06-28.
- **Standing counts: screens 25 · sealed opens 4 · n_trials 3.**
- Code: `pipelines/diagnostics/diag_stop_definition_2026_12.py`.
- Outputs: `2026-12_stop_definition/` (`stop_definition.json`, `live_calls.csv`, `backtest_fills_2017_24.csv`).
- Blind replica: `2026-12_stop_definition/replica/`.

**Goal line.** This serves ROADMAP P2 "Fill-band and minimum-stop questions" and the January decision on the card and
record stop definition.

**Definitions** (§1 of the method):
- **S_e**, the engine stop, = max(band_low, fill × 0.90).
- **S_c** is the card's printed stop. In the backtest it is reconstructed from the signal-week close.
- **S_r**, the record stop (`call_metrics.stop0`), = max(S_c, fill × 0.90).
- **Exit differs** = the first weekly close at or below each stop falls in a different week, from the entry week
  through the actual exit week, or never.

## Anchors (rule 4)

- The reconstructed S_e equals the engine ledger's `stop0` on **all 655** backtest fills (0 mismatches over 0.006).
  [measured, `stop_definition.json` `ledger_vs_reconstruction_mismatches`]
- The backtest population is the same 655 pre-guard Grade-A fills as `2026-12_fill_vs_stop.md`, including the same
  4 fills at or below the card stop.
- The replica's S_r equals the record's `stop0` on all 39 live calls.

## 1. Live: 39 filled calls, as of 2026-11-27

| | card stop S_c | record stop S_r |
|---|---|---|
| equal to the engine stop (within ₹0.01) | **35** | 36 |
| above the engine stop | 3 | 3 |
| below the engine stop | 1 (M&MFIN, a card printed before D5 with the raw low) | 0 |
| p90 gap, % of fill / R | 0.03% / 0.003R | 0 / 0 |
| gap where the stops differ, median | 1.71% / 0.17R (replica) | 1.40% / 0.14R (replica) |
| **exits that would differ** | **1** (M&MFIN), **0 if the exit week is cut at the exit date** | **0** |

[measured, `stop_definition.json` `live`; replica `RESULT.md`]

**M&MFIN is an artifact of the window** [measured]. Its only weekly close at or below the engine stop (324.90) is the
Friday after its 2026-09-28 exit. That week counts as "the exit week" under the method's wording, but the position
was already closed. Cut at the exit date, **no live exit would have differed** under either definition.

## 2. Backtest: 655 Grade-A fills, uncapped, live config, pre-guard, 2017-01..2024-06

| | card stop S_c | record stop S_r |
|---|---|---|
| fills at or below the card stop (R gap undefined; listed apart) | 4 | 4 |
| of the other 651: equal / above / below the engine stop | **408 / 146 / 97** | 505 / 146 / 0 |
| p90 gap over all pairs, % of fill / R | 1.89% / 0.19R | 1.55% / 0.15R |
| gap where the stops differ, median / p90 (replica, 655) | 0.77% / 4.75%; 0.08R / 0.48R | 1.40% / 5.91%; 0.14R / 0.60R |
| **exits that would differ** (all 655) | **43**: card stop first or only 35, engine first or only 8 | **35**: all record-stop first |
| same, exit week cut at the exit date (replica) | 39 (31 / 8) | 31 |

[measured, `stop_definition.json` `backtest`; replica `replica_results.json`]

**Reading** [inferred]:
- In the backtest, the card stop differs from the engine stop on 38% of fills: 247 of 651.
- An initial-stop exit would have come in a different week on 6–7% of fills (39–43 of 655).
- Most of those (31–35) are fills below the card entry. There the card's stop, 0.9 × card entry, sits above the
  engine's 0.9 × fill, so the card's stop would have exited earlier than the engine did.
- In the live record, the two definitions coincide on 35 of 39 calls, because the band low binds both. None of the
  4 differences changed an exit.

## 3. Artifact checks (rule 2)

1. **Initial stops only.** The engine raises its stop later (lock-in, trail), so "exits that differ" is an upper
   bound on the effect of the definition. *Stated; not ruled out.*
2. **Exit-week boundary.** The method counts the whole exit week, which can include a close after the exit. The
   replica found this. Cutting at the exit date gives live 1 → 0 and backtest 43 → 39. Both variants are reported.
   *Ruled out as a driver of the live reading.*
3. **The card stop in the backtest is reconstructed** from the signal-week close (as in the fill-vs-stop study). The
   engine stop is checked against the ledger on all 655 fills. *Partly ruled out.*
4. **Live open calls are truncated at the as-of date**, so an exit can still diverge. *Stated.*

## 4. Scope changes (rule 5)

**Added after first look:** the exit-date cut variant. The replica raised it, and it explains the only live
difference.

## 5. Replica (rule 3)

| item | original | replica |
|---|---|---|
| live S_c equal / above / below | 35 / 3 / 1 | 35 / 3 / 1 |
| live exits differ (S_c / S_r) | 1 / 0 | 1 / 0 |
| backtest S_c, 651 without the 4 fills at or below the stop | 408 / 146 / 97 | 408 / 146 / 97 |
| backtest exits differ (S_c: card first / engine first; S_r) | 43 (35 / 8); 35 | 43 (35 / 8); 35 |
| p90 gap % (S_c), over 651 / 655 | 1.89 | 1.93 (655) |

The counts agree exactly [measured]. The p90 values are over different populations (651 vs 655), not a disagreement.
The replica notes that it saw the engine's own card-stop lines (`_cst`, added by #253) while reading the cited engine
file. Its card stop is therefore independent of this diagnostic, but not of the engine.

## 6. For January (no proposal)

The record already uses S_r = max(S_c, 0.9 × fill), which never sits below the engine stop. The difference between
them matters only for exits, and for the live record none so far. Whether the card should print the engine's
fill-based stop, or the engine should adopt the card's, is a definition choice for the owner. See the review pack.
