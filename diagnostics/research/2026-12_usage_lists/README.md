# B. Usage lists: beta126, CA-factor disagreements, missing demergers, vendor stale days (report only)

**Goal line.** This is Build track item 1 (data platform). It lists what each E2/E1 data finding can reach before
anything is corrected (owner item B, 2026-12-04). Nothing is changed or re-run.

## beta126 (owner decision 2: the library definition is the standard; no switch, no re-run yet)

| consumer | how it uses beta126 | where |
|---|---|---|
| L5 risk-feature panel `data/risk_features.parquet` | feature `beta126`; `dbeta126` has its own definition | `nq/data/risk_features.py:94`, built by `pipelines/build/build_risk_features.py` |
| **L5 crash label** (0153 L5 target) | beta-hedged 63-session path `1 + r − beta126·r_EW` | `nq/data/risk_features.py:52,255-272` |
| Phase 0 close-out #219 (L5 panel, label base rates) | reports the panel and the label | `diagnostics/research/2026-11_phase0_closeout.md:100-114` |
| `diagnostics/research/explore/2026-11-21_risk_features.json` | label base rate by year | via the label |
| membership rebuild report #237 (2017 crash base rate) | the L5 label | `pipelines/diagnostics/report_membership_rebuild.py:22-25,129` |
| Phase 0 risk replica | replicates the panel definition | `diagnostics/replica/phase0/risk_replica.py`, `compare_risk_replica.py:43` |
| formula parity #268 | measured the difference | `diagnostics/research/2026-12_formula_parity.md` |

**Count: 6 results** (the panel, the label, #219, the 11-21 json, #237, the replica), plus parity. The live swing book
and every swing study do not read beta126 [measured: grep]. The 0153 L5 harness will, once signed. Other `beta`
names in `nq/brain`, `nq/lab/stats.py` and `nq/research/layer_gate.py` are separate regressions, not beta126.

## CA-factor disagreements, missing demergers, vendor stale days [measured, `trades_touching_events.csv`]

**Population:** the 971 Grade-A trades of the uncapped substrate (`research/substrate/tv_review/all_trades_uncapped.csv`).
This is the trade set the swing studies #242/#244/#246/#250/#254/#256/#259 are built on: the same engine, the same A
set.

**Touch:** a trade touches an event when the event is
- inside its holding period, or
- in the 44 weeks before entry, because the 44-week SMA, the stop and the rank read it.

| event set | events | trades touching | detail |
|---|---|---|---|
| 11 CA-factor disagreements | 11 | **2** | PNBHOUSING held across 2023-04-05 (rights, vendor 0.828), R 2.17; RITES signal after 2019-08-08 (ratio ambiguity), R 4.14 |
| 4 missing demergers (PEL, NIITLTD, GFLLIMITED, SUVEN) | 4 | **0** | — |
| vendor stale 2025-03-18 | 610 names | 115 by the loose test, **0 material** | the stale bar repeats Monday's bar on Tuesday of the same week, so **no weekly OHLC value changes** (0 of 610 names) [measured]. No entry or exit that day |
| vendor stale 2024-01-15 | 86 names | 11 | the stale bar repeats the prior Friday's bar into a new week, and **sets the weekly high or low for 26 of 86 names** [measured]. 1 entry that day, no exits |

- **Issued calls (live record) are not touched:** the calls start 2026-07-24, and every event is on or before
  2025-04-07.
- **0001 momentum** reads the same vendor cache. Its exposure was not measured here. It is a monthly ranker, and a
  one-day error moves a 12-month return by under 1% [inferred].

## Artifact check

1. **The "signal" touch is deliberately loose.** It over-counts: one stale close in a 44-week mean moves the mean by
   about 1/220 of the error. The material subset is stated separately.
2. **The population is the uncapped substrate, not every study's exact ledger.** The capped ₹10L books are subsets of
   it under the same A set [inferred from `backtest(uncapped=)`].
3. **Vendor-side defects only.** A CA event the engine handles correctly does not appear. The 3 crash-day false
   bonuses are errors in *our* gap test, not in the vendor series the engine reads. They touch the engine's trades
   only if a gap-based factor were ever applied (see D).
