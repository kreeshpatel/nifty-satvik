# Card/record stop vs engine stop: the live swing backtest, both rules side by side

**Class: MEASUREMENT.** This is a record for the January decision "one stop rule everywhere" and proposes no rule
change.
- Method: [`2026-12_card_stop_backtest_METHOD.md`](2026-12_card_stop_backtest_METHOD.md), committed 4de0141 before
  compute.
- No trial counter moves; there is no screen row. No sealed read: the last bar is 2024-06-28 (asserted).
- **Standing counts: screens 25 · sealed opens 4 · n_trials 3.**
- Code: `pipelines/diagnostics/diag_card_stop_backtest_2026_12.py`, with the engine's research lever
  `stop_rule="card"` (default "engine" is byte-identical).
- Output: `2026-12_card_stop_backtest/card_stop_backtest.json`, plus one ledger CSV per window and rule.
- Blind replica: `2026-12_card_stop_backtest/replica/`.

**Goal line.** This serves the January decision "one stop rule everywhere" (review pack item 12) and ROADMAP P2
"Fill-band and minimum-stop questions".

**Rules.**
- Engine rule: S_e = max(band_low, 0.9 × fill).
- Card/record rule: S_r = max(card stop, 0.9 × fill), with card stop = max(band_low, 0.9 × card entry). This is the
  record's `stop0`.
- Both runs use the live config with guard_v1 (no fill at or below the card stop). The capped ₹10L book, Grade A, PIT
  membership, demerger events.

## Anchor (rule 4)

The engine rule with the guard off, 2019-24, gives an after-tax CAGR of **18.281%**, against RP-04 D4's **18.28%**
[measured, `card_stop_backtest.json` `anchor`].

## 1. Side by side

[measured, `card_stop_backtest.json`]

| | 2017-24 engine | 2017-24 card | 2019-24 engine | 2019-24 card |
|---|---|---|---|---|
| trades | 98 | 104 | 80 | 87 |
| **mean hybrid R** | **1.261** | **1.412** | **1.107** | **0.901** |
| after-tax CAGR (RP-04 engine) | **19.60%** | **24.17%** | **20.09%** | **18.02%** |
| pre-tax CAGR | 21.87% | 27.00% | 23.02% | 20.23% |
| weekly p95 drawdown, block 8 | **44.5%** | **47.0%** | **44.9%** | **42.1%** |
| median stop distance | 8.96% | 7.93% | 8.86% | 7.82% |
| stops inside 1% of the fill | 0 | 2 | 0 | 1 |
| stops inside 1 weekly ATR | 50 | 59 | 42 | 53 |

**20-path ensemble** (cost and start jitter in early 2019, paired, sliced from 2019-03-01):

| | engine median | card median | paired delta p5 / p50 / p95 | reading |
|---|---|---|---|---|
| Sharpe | 1.172 | 1.248 | −0.321 / +0.120 / +0.594 | **inside path noise** |
| CAGR (pre-tax) | 23.9% | 26.8% | −7.8 / +2.9 / +14.2 pp | **inside path noise** |
| MaxDD | −37.0% | −37.5% | −0.8 / 0.0 / +3.1 pp | **inside path noise** |

**Reading** [inferred]:
- The two windows point opposite ways. 2017-24 favours the card rule by 4.6pp after tax; 2019-24 favours the engine
  rule by 2.1pp.
- The 20-path ensemble puts every portfolio difference inside path noise.
- The card rule's tighter stop (median 7.8–7.9% against 8.9%) makes more trades but no robust gain.
- Its plain mean R is inflated by stops that sit just under the fill. In the ensemble, mean R reads "robustly better"
  (card 5.41 against 1.43); that is this artifact, not an edge (see §2).
- No case for changing the live stop rule comes from this study.

## 2. Artifact checks (rule 2)

1. **Single path.** Each point backtest is one path, and the two windows disagree in sign. The 20-path ensemble is
   inside path noise on Sharpe, CAGR and MaxDD. *Ruled out as a source of a difference: there is none to explain.*
2. **Degenerate R units.** Under the card rule a fill just above the card stop gives a tiny risk unit. ALKYLAMINE
   2020-03-24 is the case: entry 441.44, card stop 438.19, R = 272.3 (replica). The plain mean R (4.05 to 5.41) is
   driven by such trades, so this report uses hybrid R, which floors the unit at one weekly ATR. *Ruled out for the
   headline by using hybrid R; the plain mean R is not reported as a result.*
3. **The notional cap binds** on most positions, so a tighter stop moves exits and R units, not size. *Stated.*
4. **Open trades at the cut.** They exit at the last bar (`eos`) and are taxed by their holding period, as in RP-04
   (see §3). *Stated.*
5. **Window choice.** Both windows were fixed in the method before compute. *Ruled out.*

## 3. Scope changes and clarifications (rule 5)

**Added after first look:**
- **"stops inside 1% of the fill" and "stops inside 1 ATR".** The card rule's plain mean R of 4.2 prompted them.
  They are descriptive counts and count toward nothing.
- **A fixed units error.** In the first run the p95 figure was multiplied by 100 twice. `p95_med` already returns a
  percentage. The committed run is the corrected one.

**Clarified after first look (the replica raised it).**
- The method says the after-tax engine takes "the closed trades' net P&L". RP-04's D4, which the anchor reproduces,
  passes every ledger row, with open-at-cut rows exiting at the last bar and taxed by their holding period.
- This study's script does the same. The anchor 18.281% holds only under that reading. Under the literal "closed
  only" reading the replica gets 17.70%.
- The method text is not amended. This note records the convention.

## 4. Replica (rule 3)

A fresh `blind-replica`, given the method only, ran 2019-24 for both rules:

| item | original | replica |
|---|---|---|
| trades engine / card | 80 / 87 | 80 / 87 |
| mean hybrid R engine / card | 1.107 / 0.901 | 1.107 / 0.901 |
| after-tax CAGR engine / card (all rows) | 20.09 / 18.02 | 20.09 / 18.02 |
| weekly p95 engine / card | 44.9 / 42.1 | 44.91 / 42.09 |
| anchor | 18.281 | 18.281 (all rows); 17.70 (closed only) |

The counts agree exactly, and every figure agrees within 0.1% [measured, `replica/replica_results.json`].

## 5. For January (no proposal)

The card/record stop and the engine stop give portfolio results that path noise cannot separate. The choice of one
stop rule everywhere can therefore rest on integrity and simplicity: the card, the record and the engine printing one
number. Performance does not decide it. See review pack item 12.
