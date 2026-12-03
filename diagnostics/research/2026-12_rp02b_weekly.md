# RP-02b — index-sleeve frontier on the WEEKLY 156-week p95 scale — 2026-12

> **Superseded in part by RP-02c** (`2026-12_rp02c_blocks.md`, same PR):
> - The "5-seed interval" below is **0.05 weight-grid quantisation, not uncertainty**. The real interval from the
>   outer bootstrap is about ±7pp at −25%.
> - The lead-quant premise that block 26 is looser than block 8 holds only on 2017–26. **On the full window block 26
>   is stricter** (60/40 p95 40.3 against 35.9 at block 8).
> - The replica's lower frontier came from its including the terminal liquidation week in the risk series.

**Class: EXPLORATION.** No rule change, no trial, no screen row, no live change. **Standing counts: screens 25 · sealed
opens 4 · n_trials 3** (unchanged). **360 distinct cells evaluated.** **The January weight choice will be
pre-registered**, from the frontier, never from a named cell (owner decision C, 2026-12-02).

**Goal line.** RP-02 / RP-26: the after-tax frontier of the index-fund core on the scale the mission's −25% is judged
on. The owner fixed that scale on 2026-12-02: the weekly 156-week p95.

**Files.**
- Method, committed before any result: [`2026-12_rp02b_weekly_METHOD.md`](2026-12_rp02b_weekly_METHOD.md) (`61d3b78`).
- Script: `pipelines/diagnostics/explore_rp02b_weekly_2026_12.py`.
- Outputs: [`2026-12_rp02b_weekly/`](2026-12_rp02b_weekly/).

**Merged before this study** (owner-authorised, green CI): #246 `b4d0ee9`. It carries the owner decisions A–D, the
CLAUDE.md promotion-gate rule, and the ST-01 citation.

**Setup.**
- Window: weekly, 2006-04-14..2026-11-27, 1,075 weeks. The cash leg limits the start, as in #246.
- Risk: the 156-week p95 drawdown from a stationary bootstrap (mean block 26, 10,000 draws), **5 seeds**.
- Tax: fund-wrapper tax, lot by lot (> 365 days is long-term).
- Haircuts: measured TD. The new legs use the median of their index funds:
  - Midcap 150: −0.47pp;
  - Nifty 500: −0.32pp;
  - Nifty 50: −0.36pp.

## 1. Anchor (rule 4)

[measured, `rp02b.json` `anchor`]

| 60/40 Momentum 50 / arbitrage | after-tax CAGR | weekly p95, block 8 | block 26 | historical max DD (weekly) |
|---|---|---|---|---|
| **2017-01..2026-06, TRI − 0.30% TER** | **15.75%** | **24.47** | 21.99 | −18.7% |
| 2017-01..2026-06, measured TD | 15.51% | 24.59 | 22.09 | −18.7% |
| committed (`2026-11-19_static_long_window_alpha`, daily, block 8) | 15.64% | 23.99 | — | −22.1% (daily) |
| ST-01 (fund 150738's 1.05pp drag; `decisions.md` item 0, `2026-11-20_cash_leg_reconciliation.json`) | 14.97% | 24.22 | — | — |

The anchor reproduces: **+0.11pp after tax and +0.48 p95 points against the committed 15.64 / 23.99**. The residual
comes from weekly valuation (vs daily), the March rebalance on Fridays, and the lot rule. With block 26 the p95 on the
short 2017–26 sample reads about 2.5 points *shallower*. On the full window, block 26 is the owner-specified setting.

**The same 60/40 on the full window 2006-04..2026-11** [measured]:
- after-tax CAGR **14.35%**;
- **weekly p95 40.3%** (5 seeds: 39.7–40.9);
- historical worst drawdown, the 2008 replay, **−50.5%**;
- 2020 replay −19.1%, 2024–26 replay −15.1%.

**60/40 passes −25% only on the 2017–26 window.** Over the window that contains 2008, it does not come close.

## 2. Frontier level at each weekly-p95 cap, with a seed interval (not a named cell)

[measured, `rp02b.json` `frontier`]

| weekly p95 cap | frontier after-tax CAGR, median [min–max over 5 seeds] | cells that attain it | their 2008 replay | 2020 | 2024–26 |
|---|---|---|---|---|---|
| **−25%** | **11.65% [11.65–11.72]; with the replica 11.3–11.7** | 40% equity 75:25 or 55% 25:75, Momentum 50 + Alpha Quality LV 30 | **−31.7 / −32.2%** | −11.9 / −14.2% | −9.2 / −13.0% |
| **−35%** | **13.34% [13.32–13.34]** | 50% Momentum 50 alone; or 55% 75:25 with Quality 50 | **−43.5%** | −15.9% | −12.6% |
| **−50%** | **15.74% [15.74–15.74]** | 75% Momentum 50 alone | **−59.7%** | −23.5% | −18.8% |

Per diversifier at −25%:

| B | frontier CAGR |
|---|---|
| Alpha Quality LV 30 | 11.65% |
| Quality LV 30 | 11.51% |
| Quality 50 | 11.43% |
| LV 50 | 11.39% |
| Alpha LV 30 | 11.17% |
| (Momentum 50 alone, interpolated) | 11.53% |

**At −35% and −50% every B table's frontier is Momentum 50 alone.** The diversifiers add at most about 0.1pp, and
only at the tightest cap.

**Return bought per extra point of weekly p95** (frontier medians) [measured]:
- **0.168pp** of after-tax CAGR per point from −25% to −35%;
- **0.160pp** from −35% to −50%.

**Every frontier cell's 2008 replay is 7–10 points deeper than its own p95 cap** [measured]. The bootstrap p95 is a
1-in-20 three-year path; 2008 was worse than that. A "−25% p95" core lost about 32% in 2008–09.

## 3. Head-to-head of single equity legs at equal weekly p95

[measured, `rp02b.json` `head_to_head`; interpolated on the equity-share grid, median over 5 seeds, range in
brackets]

| equity leg (+ arbitrage) | at p95 = 25%: equity share · after-tax CAGR | at p95 = 35% |
|---|---|---|
| **Midcap150 Momentum 50** | 34% · **11.53%** [11.53–11.53] | 51% · **13.43%** [13.34–13.52] |
| Nifty Midcap 150 | 37% · 10.37% [10.35–10.44] | 52% · 11.42% |
| Nifty 500 | 46% · 9.47% [9.42–9.49] | 63% · 10.14% |
| Nifty 50 | 50% · 9.29% [9.24–9.30] | 67% · 9.89% |

At equal weekly drawdown, Momentum 50 beats Midcap 150 by about 1.2pp a year after tax at the −25% cap, and by 2.0pp
at −35%. It beats Nifty 50 by 2.2–3.5pp. Caveat: Momentum 50's history before 2022-08 and Midcap 150's before
2016-04 are provider back-tests.

## 4. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **provider back-tests** (Momentum 50 before 2022-08, Midcap 150 before 2016-04, the factor indices before 2017-07 / 2019-10) | **not ruled out.** #246 measured post-launch CAGRs 1.4–3.8pp below the back-tests for the factor indices, so Momentum 50's head-to-head lead is optimistic by an unknown part of that. |
| 2 | **selection over 360 cells** | handled. The frontier *level* is reported with a 5-seed interval, not a named cell; the attaining cells change with the seed at −25%. |
| 3 | **bootstrap-seed dependence** | measured. The frontier interval is ≤ 0.07pp, and a single cell's p95 moves by at most 1.83 points across seeds (all 360 cells). |
| 4 | **block length** (26 vs the committed 8) | measured on the anchor. On 2017–26, block 26 reads about 2.5 points shallower than block 8. |
| 5 | **cash proxy before 2013** | not ruled out (as in #246). |
| 6 | **weekly sampling** misses intra-week troughs | partly. Weekly max drawdown on 2017–26 is −18.7% against −22.1% daily. |
| 7 | **bootstrap p95 vs the historical worst** | **this is a finding**: 2008 replays sit 7–10 points beyond each cap. The p95 is not a worst case. |

## 5. Independent re-derivation (rule 3)

A fresh `blind-replica` sub-agent got both METHOD documents, the raw TRI and NAV files, and #246's TD feed. It did
not get any script, and it wrote its own simulator and bootstrap (`2026-12_rp02b_weekly/replica/replica.py`).
[measured, `replica/replica_results.json`]

| number | original | replica | relative diff |
|---|---|---|---|
| anchor 2017–26 (TER 0.30%): after-tax CAGR / p95 block 8 / block 26 | 15.75 / 24.47 / 21.99 | 15.58 / 24.55 / 22.04 | 1.1% / 0.3% / 0.2% |
| 60/40 2006–26: after-tax CAGR / p95 median (5 seeds) / 2008 replay | 14.35 / 40.3 / −50.5 | 14.37 / 41.5 / −50.5 | 0.1% / 3.0% / 0 |
| frontier at −25 / −35 / −50%, median | 11.65 / 13.34 / 15.74 | 11.39 / 13.17 / 15.39 | 2.2% / 1.3% / 2.2% |
| frontier seed range at −25% | 11.65–11.72 | 11.32–11.66 | — |
| head-to-head at 25%: Mom 50 / Midcap 150 / Nifty 500 / Nifty 50 | 11.53 / 10.37 / 9.47 / 9.29 | 11.54 / 10.22 / 9.35 / 9.19 | ≤ 1.5% |
| head-to-head at 35%: Mom 50 / Midcap 150 | 13.43 / 11.42 | 13.27 / 11.26 | ≤ 1.4% |
| return per p95 point: 25→35 / 35→50 | 0.168 / 0.160 | 0.178 / 0.148 | — |
| TD medians: Midcap 150 / Nifty 500 / Nifty 50 | −0.474 / −0.320 / −0.359 | same | 0 |
| cells evaluated | 360 | 360 | 0 |

**All headlines agree within 5%.**

The replica's independent bootstrap stream puts the frontier **0.2–0.35pp lower** at every cap: its p95s run about one
point higher, so a slightly lower cell binds. **The combined range is the honest interval**:

| cap | combined frontier range |
|---|---|
| −25% | **11.3–11.7%** |
| −35% | **13.2–13.3%** |
| −50% | **15.4–15.7%** |

The 5-seed range alone understated the uncertainty. The replica's other choices are listed in `replica/RESULT.md`:
- tax timing at the March rebalance;
- the TD sign convention;
- the anchor's first and last Fridays.

None moves a headline beyond 5%.

## 6. Owner decisions (for January; nothing is decided here)

1. **The drawdown budget for the core (RP-26).**
   - At −25% weekly p95, the frontier is about 11.65% after tax, with a 2008 replay of about −32%.
   - At −35%, about 13.3% (2008: −43.5%).
   - Each extra p95 point buys about 0.16–0.17pp.
2. **Is the mission's −25% a p95 or a worst-replay limit?**
   - No core mix with a 2008 replay above −25% earns more than about 11% after tax: Momentum 50 at 30% has a 2008
     replay of −27.1% and earns 11.0%.
   - Which is binding is an owner call.
3. **The equity leg.** Momentum 50 leads every broad index at equal weekly p95. Decide whether to haircut its
   pre-launch history (#246: 19.0% pre-launch against 17.6% post-launch) before the weights are pre-registered.
