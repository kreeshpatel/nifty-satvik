# RP-02c — block length, real uncertainty, mission scale, Momentum 50 back-test haircut — 2026-12

**Class: MEASUREMENT.** No trial counter moves, no sealed read, no live change. **Standing counts: screens 25 · sealed
opens 4 · n_trials 3.** **The January weight choice will be pre-registered.**

**Files.**
- Method addendum, committed before any recompute: [`2026-12_rp02c_blocks_METHOD.md`](2026-12_rp02c_blocks_METHOD.md)
  (`812fd42`).
- Script: `pipelines/diagnostics/explore_rp02c_blocks_2026_12.py`.
- Record: [`2026-12_rp02c_blocks/rp02c.json`](2026-12_rp02c_blocks/rp02c.json).

**Goal line.** RP-02 / RP-26: the frontier of the index-fund core on a defensible version of the mission's −25%
weekly-p95 yardstick, with a real interval.

## 0. Corrections (loud, rule 7)

- **Correction — "#247's block 26 is about 2.5pp looser than the mission's block 8" (lead-quant review of #247).**
  That holds on the **2017–26** anchor window only: 24.47 at block 8 against 21.99 at block 26. **On the full
  2006–26 window the sign reverses** [measured, `anchor_6040_p95_by_block_full_window`]. The 60/40 p95 rises with
  block length:

  | block (weeks) | 3 | 7 | 8 | 13 | 26 | 52 |
  |---|---|---|---|---|---|---|
  | 60/40 p95 | 31.8 | 35.1 | 35.9 | 38.2 | 40.3 | 49.2 |

  Long blocks carry 2008's persistence into every path. So **#247's block-26 frontier was *stricter* than block 8, not
  looser**:
  - block 8 gives 12.02 / 13.86 / 16.55% at −25 / −35 / −50%;
  - block 26 gives 11.65 / 13.34 / 15.74%.

  The 2017–26 window shows the opposite sign because it holds no 2008-like episode.
- **Correction — #247's "5-seed interval" is not uncertainty.** It is the 0.05 weight-grid quantisation: the same
  cell or its neighbour wins in almost every seed. The real interval is §2's outer bootstrap, which is about ±7 to
  ±11pp.

## 1. Block length

**Politis–White automatic block length** (Patton–Politis–White 2009 correction) [measured, `auto_block`]:
- weekly 60/40 after-tax MTM: **2.96 weeks** (rounded to 3);
- Momentum 50 weekly TRI: **6.74 weeks** (rounded to 7).
- "Automatic" in the headline uses the larger, **7**.

**Frontier after-tax CAGR by block** (median of 5 seeds; the cell is the seed-median winner) [measured,
`frontier_by_block`]:

| block | −25% cap: CAGR · cell · 2008 replay | −35% cap | −50% cap |
|---|---|---|---|
| 3 (auto, 60/40) | 12.77% · 50% eq, 75:25 Q50 · −40.6% | 14.84% · 65% Mom 50 · −53.7% | 17.25% · 95% Mom 50 · −70.2% |
| 7 (auto, Mom 50) | 12.02% · 45%, 75:25 QLV30 · −35.1% | 14.08% · 65%, 75:25 AQLV30 · −49.2% | 16.55% · 85% Mom 50 · −65.2% |
| **8** | **12.02%** · 45%, 75:25 QLV30 · −35.1% | **13.86%** · 65%, 75:25 AQLV30 · −49.2% | **16.55%** · 85% Mom 50 · −65.2% |
| 13 | 11.90% · 45%, 50:50 Q50 · −33.8% | 13.69% · 70%, 50:50 AQLV30 · −46.9% | 16.15% · 80% Mom 50 · −62.5% |
| 26 (#247) | 11.65% · 40%, 75:25 AQLV30 · −31.7% | 13.34% · 55%, 75:25 Q50 · −44.2% | 15.74% · 75% Mom 50 · −59.7% |
| 52 | 10.69% · 30%, 75:25 Q50 · −24.7% | 12.18% · 40% Mom 50 · −35.6% | 14.35% · 60% Mom 50 · −50.5% |

**Every block's −25% cell had a 2008 replay deeper than −25%, except block 52.** At block 52, the p95 approaches the
historical worst. Replays for 2020 and 2024–26 are in the JSON.

## 2. Real uncertainty: an outer bootstrap of the history

Setup: 200 resamples of the joint weekly history (block 8); inner p95 from 1,000 draws on the headline scale. The
CAGR here is the MTM proxy, which excludes the terminal tax, so its level sits above the liquidation CAGR; read the
spread. [measured, `outer_bootstrap`]

| cap | full-sample frontier (MTM proxy) | outer 5th | median | 95th | half-width |
|---|---|---|---|---|---|
| −25% | 12.44% | **8.70%** | 14.10% | **22.73%** | ±7.0pp |
| −35% | 14.33% | 8.90% | 16.38% | 27.17% | ±9.1pp |
| −50% | 17.15% | 9.05% | 18.76% | 31.49% | ±11.2pp |

**The frontier level is not precisely estimable from one 20-year history.** A ±7pp interval at −25% dwarfs every
between-cell and between-block difference in §1. The outer median sits above the full sample, which is the usual
upward skew of resampled compound growth. The interval, not the point, is what to carry into January [inferred].

## 3. Mission scale — PROPOSAL (CLAUDE.md not edited)

**Proposed gate:** the stricter of block 8 and the automatic length. On this data the automatic lengths are 3 and 7,
both shorter than 8, so **the proposal reduces to block 8**.

**Headline frontier**, weekly p95, block 8 [measured, `frontier_headline_stricter_of_8_and_auto`]:

| cap | after-tax CAGR, median [seed range] | cell | 2008 replay | 2020 | 2024–26 | outer 5–95% (proxy spread) |
|---|---|---|---|---|---|---|
| **−25%** | **12.02% [12.02–12.02]** | 45% equity, 75:25 Mom 50 : Quality LV 30 | **−35.1%** | −13.3% | −10.1% | ±7.0pp |
| **−35%** | **13.86% [13.86–14.08]** | 65% equity, 75:25 Mom 50 : Alpha Quality LV 30 | **−49.2%** | −19.4% | −16.0% | ±9.1pp |
| **−50%** | **16.55%** | 85% Momentum 50 | **−65.2%** | −26.4% | −21.2% | ±11.2pp |

**A caveat on the proposal** [inferred]:
- Politis–White picks the block from the **autocorrelation of returns**, which is near zero for weekly equity
  returns. Drawdown depth is driven by **volatility clustering**, which shows up in |r|, not in r.
- So the automatic length is short, and the "stricter of" rule does not bind here.
- Block 26 or 52 gives stricter, 2008-aware p95s.
- The gate choice is the owner's (§7).

## 4. Momentum 50 back-test haircut — head-to-head at equal p95 (headline scale)

Momentum 50 is haircut by h pp/yr on its pre-2022-08-16 back-test only. The other legs are un-haircut. [measured,
`haircut_head_to_head`]

| p95 cap | h (pp/yr) | Momentum 50 | Midcap 150 | Nifty 500 | Nifty 50 | rank |
|---|---|---|---|---|---|---|
| 25% | 0 | **11.94%** | 10.73% | 9.64% | 9.42% | Mom 50 > M150 > N500 > N50 |
| 25% | 1.5 | 11.43% | 10.73% | 9.64% | 9.42% | same |
| 25% | 3.0 | 10.94% | 10.73% | 9.64% | 9.42% | same |
| 35% | 0 | 14.19% | 11.80% | 10.34% | 10.04% | same |
| 35% | 1.5 | 13.36% | 11.80% | 10.34% | 10.04% | same |
| 35% | 3.0 | 12.54% | 11.80% | 10.34% | 10.04% | same |

- **Tie with Midcap 150:** at the 25% cap, **h = 3.65 pp/yr**. At the 35% cap there is no tie up to h = 4.0;
  extrapolated it is about 4.4 [inferred].
- **Measured live vs back-test** (pre-tax TRI, measured TD) [measured, `live_vs_backtest`]:

  | | back-test 2006-04..2022-08 | live 2022-08..2026-11 |
  |---|---|---|
  | Momentum 50 CAGR | 18.94% | 16.43% |
  | Midcap 150 CAGR | 13.42% | 16.90% |
  | **Momentum 50 excess over Midcap 150** | **+5.52pp/yr** | **−0.47pp/yr** |

  - The live gap in excess is **−5.99pp/yr**, beyond the 3.65pp tie point.
  - The live window is 4.3 years, a single regime, and noisy. At that horizon the excess's standard error is several
    pp [inferred].
  - So the measured gap is evidence for a material haircut, not a precise one.

## 5. Replica gap from #247: cause found and fixed

[measured, `replica_gap_test`]
- **Same algorithm on both sides:** circular Politis–Romano bootstrap, paths starting at 1, p95 of the max drawdown.
- **The difference:** the #247 replica's risk series **ended at the liquidation value**, so its last weekly return
  carried the whole terminal tax bill (−8.5% in one week for the 60/40).
- **Proof:**
  - Appending that week to this study's series moves the 60/40 p95 from 40.27 to **41.52** (the replica's 41.5).
  - The block-26 frontier moves from 11.65 / 13.34 / 15.74 to **11.41 / 13.17 / 15.38**. The replica had 11.39 /
    13.17 / 15.39.
- **The replica's convention was wrong:** a tax payment is not a market return, and the #246 METHOD specifies MTM
  excluding liquidation. This study's numbers stand. The RP-02c replica was told the convention explicitly.

## 6. Counts

- **480 configurations**: 360 RP-02b cells plus 120 new haircut cells (8 haircuts × 15 equity shares).
- **10,800 risk evaluations**: 360 cells × 6 blocks × 5 seeds.
- Plus the outer bootstrap: 200 × 2 inner bootstraps of 1,000 draws on the 315 grid cells.
- Cumulative RP-02b + c: **480 configurations evaluated.**

**The January weight choice will be pre-registered**, from the frontier, never from a named cell.

## 7. Independent re-derivation (rule 3)

A fresh `blind-replica` got the three METHOD documents and the raw files, not the scripts or any result. It was told
the MTM-excluding-liquidation convention explicitly. [measured, `replica/replica_results.json`]

| number | original | replica | relative diff |
|---|---|---|---|
| automatic block, 60/40 / Momentum 50 | 2.96 / 6.74 → 7 | 2.95 / 6.75 → 7 | ≤ 0.3% |
| headline (block 8) frontier at −25 / −35 / −50% | 12.02 / 13.86 / 16.55 | 12.02 / 14.09 / 16.57 | 0 / 1.7% / 0.1% |
| block-26 frontier | 11.65 / 13.34 / 15.74 | 11.66 / 13.33 / 15.76 | ≤ 0.1% |
| 2008 replay of the headline cells | −35.1 / −49.2 / −65.2 | −35.1 / −49.2 / −65.2 | 0 |
| head-to-head at 25%, h = 0: Mom 50 / M150 / N500 / N50 | 11.94 / 10.73 / 9.64 / 9.42 | 11.95 / 10.71 / 9.63 / 9.40 | ≤ 0.2% |
| head-to-head at 25%, h = 1.5 / 3.0 (Mom 50) | 11.43 / 10.94 | 11.44 / 10.95 | ≤ 0.1% |
| ranks at h = 0 / 1.5 / 3.0, both caps | Mom 50 > M150 > N500 > N50 | same | — |
| tie haircut at 25% | 3.65 pp/yr | 3.71 pp/yr | 1.6% |
| tie at 35% | none ≤ 4.0 (~4.4 extrapolated) | none ≤ 4.0 (~4.5 extrapolated) | — |
| Momentum 50 excess over Midcap 150, back-test / live | +5.52 / −0.47 | +5.72 / −0.47 | 3.6% / 0 |

**All headlines agree within 5%.** One ambiguity was settled differently: on the 60/40 series, Politis–White's m̂ is 0
(the first autocorrelation, 0.091, is under the band, 0.106). The replica floored m̂ at 1, the `arch` convention, and
got 2.95. The Momentum 50 series (7) sets the automatic length either way. The replica's other choices are listed in
`replica/RESULT.md`.

## 8. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **block choice** | **measured, and it dominates.** The −25% frontier runs from 10.7% to 12.8% across blocks 3–52. |
| 2 | **automatic block from return autocorrelation, not volatility clustering** | not ruled out. It is why the automatic length is short (§3). |
| 3 | **single 20-year history** | measured. The outer-bootstrap half-width is ±7–11pp. |
| 4 | **provider back-test in Momentum 50 (2006–2022)** | measured. The tie haircut is 3.65pp; the measured live gap is −6.0pp over 4.3 years. |
| 5 | **MTM-proxy CAGR in the outer bootstrap** (no terminal tax) | stated. Only its spread is used. |
| 6 | **inner bootstrap 1,000 draws** (vs 10,000) | stated. It adds noise to each outer frontier, which widens the interval slightly. |

## 9. Owner decisions

1. **Mission block.**
   - (a) Block 8 (= the "stricter of 8 and automatic" proposal on this data). Frontier at −25%: 12.0%.
   - (b) Block 26, closer to 2008's persistence. Frontier at −25%: 11.65%.
   - (c) Block 52, whose p95 ≈ the 2008 replay. Frontier at −25%: 10.7%.
2. **Momentum 50 haircut for January.**
   - The tie with Midcap 150 is at 3.65pp/yr.
   - The measured live gap is −6.0pp/yr, but over only 4.3 years.
   - Options: no haircut; 3.65 (indifference); about 6 (the live gap).
3. **Interval to carry.** The frontier's ±7pp outer interval implies that no weight choice is distinguishable from
   its neighbours on this history. A rule-of-thumb weight (e.g. 40–50% equity) is as defensible as the grid optimum.
