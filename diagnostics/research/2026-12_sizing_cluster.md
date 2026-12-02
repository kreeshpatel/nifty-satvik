# Sizing gap, cluster concentration and active share, 2026-12

**Class: MEASUREMENT.** No rule change, no trial, no screen row, no sealed read. The cluster caps are **bounds**.
**Standing counts: screens 25 · sealed opens 4 · n_trials 3** (unchanged). Roadmap: SYS-04 Sizing engine and SYS-06
Risk manager, P1 (`forward/ID_GLOSSARY.md`).

**Goal line.** This measures whether how much is bought (SYS-04) and how much sits in one cluster (SYS-06) changes the
swing book's risk-adjusted, after-tax return and drawdown, which is what the mission is judged on. Two findings:
- with the 20% notional cap kept, risk-based sizing at matched risk *is* today's sizing;
- the cluster caps move Sharpe in a way that does not rise or fall steadily with the cap.

- Method, committed before any result: [`2026-12_sizing_cluster_METHOD.md`](2026-12_sizing_cluster_METHOD.md) (commit
  `ff1b062`).
- Script: `pipelines/diagnostics/diag_sizing_cluster_2026_12.py`.
- Record: [`2026-12_sizing_cluster.json`](2026-12_sizing_cluster.json), and the live table
  [`2026-12_sizing_cluster/live_r_table.csv`](2026-12_sizing_cluster/live_r_table.csv).
- Reproduce: `... runs` (166 engine runs, cached in `.cache/sizing_cluster/`), then `... report --live-ohlcv … --mom50-list
  … --factsheet-top10 … --factsheet-asof 2026-11-30`.

## 0. Method, anchors, and what changed after the first look

- **Anchor (rule 4)** [measured]:
  - The neutral patched engine reproduces both `lab_cache` ledgers exactly: capped `4009e76e…` and uncapped
    `837c4624…`.
  - The capped (a) 20-path median Sharpe is **1.253**, against the stress suite's base median of 1.2529.
- **Window**: 2019-03-01..2024-06-28, a continuous slice; prices are cut at 2024-06-30.
- **Paths**: the 20 paired draws of `draw_perturbations(20, DEFAULT_SEED)`.
- **IDs**: SYS-04, IDEA-23/24/26 and ST-08/13 are now defined in `forward/ID_GLOSSARY.md` (#243). The definitions
  used here match it.

**Changes after first look (rule 5).**
1. *Money R and excess R*: a formula bug. The first build used the final exit price and missed partial bookings
   (BAJAJ-AUTO read −0.01 money R on a +3.12R trade). They are now ledger R × rupee risk, and ledger R − market ×
   entry/(entry − stop).
2. *Money R against (a)'s mean rupee risk* (₹15,604): **added after first look**, because B turned out degenerate
   (§1). This is a reporting column, not a trial.
3. *Uncapped after-tax CAGR and drawdowns* are reported as **not meaningful**. The uncapped book holds about 48 ×
   ₹2L at once, so "per ₹10L" has no capital base (METHOD artifact check 3). Its weights use ₹10L as the
   denominator.

## 1. Sizing gap — (a) current vs (b) risk-based on hybrid R

**Risk budget B** [measured, `calibration`]:

| book | (a) mean designed risk / trade | B that matches it under (b) | fills where hybrid R > stop distance |
|---|---|---|---|
| capped ₹10L | 1.65% of equity (₹16,532 at ₹10L) | **3.81%** (₹38,137) | 48% |
| uncapped call record | 1.56% (₹15,604) | **not identified**: any B ≥ ~4.39% reproduces (a). The bisection landed on 7.19%, the replica on 4.39%. | 49% |

**B is degenerate by construction** [inferred, confirmed by the runs]. Under (a) the 20% notional cap already sets
each fill's risk at 20% × stop%. (b)'s risk is min(B × stop/R_unit, the same 20% cap), so it can never exceed (a)'s on
any trade. Matching the *mean* therefore forces B up until the notional cap binds again, which brings back (a):
- uncapped (b) is **identical** to (a): Sharpe difference 0.00007;
- capped (b) without the cluster cap moves Sharpe by −0.008.

**The pre-registered comparison cannot separate risk-based sizing from today's sizing** while the 20% notional cap
stays.

[measured, 20-path median, 5th–95th percentile in brackets]

| config | Sharpe | after-tax CAGR | 156w p95 DD | max DD |
|---|---|---|---|---|
| (a) capped, current | **1.253** [1.031, 1.412] | **24.1%** [18.4, 30.3] | **43.6%** [38.5, 52.3] | −37.5% |
| (b) capped, hybrid + ADV + cluster cap 2 | 1.146 [0.966, 1.261] | 21.0% [17.1, 27.5] | 45.7% [39.6, 51.6] | −42.5% |
| (b) capped, no cluster cap | 1.221 [1.113, 1.404] | 23.9% [21.2, 29.0] | 43.6% [38.7, 46.9] | −37.5% |
| (a) uncapped call record | 1.595 [1.568, 1.621] | n.m. | n.m. | n.m. |
| (b) uncapped call record | 1.595 [1.568, 1.621] | n.m. | n.m. | n.m. |

Paired (b) − (a), capped:
- Sharpe −0.111 [−0.297, +0.230]; up on 5 of 20 paths.
- Without the cluster cap: −0.008 [−0.117, +0.183].
- (b) − (a) is essentially **the cluster-cap-2 effect** below: `cap_b` ≈ `cap_a_cl2` on every metric [measured].

**Rupee loss per stopped trade** (base path, capped) [measured]:

| | (a) | (b) | (b) no cluster cap |
|---|---|---|---|
| n | 28 | 29 | 28 |
| mean | −₹34,925 | −₹33,443 | −₹31,460 |
| sd · CV | ₹18,763 · **0.54** | ₹21,498 · 0.64 | ₹22,182 · 0.71 |
| p5 / p95 | −₹56,893 / −₹13,564 | −₹53,845 / −₹13,855 | −₹56,494 / −₹4,462 |
| worst | −₹1,02,030 | −₹60,427 | −₹84,873 |
| as % of equity: mean, worst | −2.73%, −5.81% | −2.38%, −4.40% | −2.46%, −5.34% |

- Live: rupee risk across the 39 closed calls ranges **7.2×** (₹3,035 to ₹21,823) [measured], which confirms ST-08.
- (b) at matched risk **does not narrow** that spread (CV 0.54 → 0.64). The notional cap still binds on 98.6% of (b)'s fills.

**Seats, idle cash, F0131** (base path, capped) [measured]:

| | (a) | (b) |
|---|---|---|
| mean positions | 7.13 | 7.91 |
| idle cash | 11.8% | 12.1% |
| fills skipped for cash | 2,115 | 1,811 |
| notional cap binding at entry (sizing equity) | **100%** | 98.6% |
| Spearman(stop %, weight at entry) | +0.26 | +0.07 |
| Spearman(stop %, risk at entry) | **+1.00** | +1.00 |

- Weeks split by the held positions' mean stop width, from tight to wide, hold **7.27 / 7.93 / 6.22** positions under
  (a), with the invested share flat at 88%.
- **The F0131 chain** (tight stop → big notional → fewer seats) **does not show here** [inferred]. Every fill is at
  the 20% cap, so weight does not depend on stop width. What stop width does change is **risk**: ρ = +1.00, so rupee
  risk is exactly 20% × stop width, and ST-08's 7× spread is the spread of stop widths.

**Live table (IDEA-24/26)**, 66 calls (39 closed, 27 open marked at 2026-11-27):
[measured, `live_r_table.csv`]

| closed calls (39) | designed R | hybrid R | money R vs (a) mean risk (₹15,604) | excess R vs Midcap150 | excess R, price only |
|---|---|---|---|---|---|
| mean | **−1.21** | **−0.87** | −0.83 | **−0.40** | −0.72 |
| sum | −47.3 | −33.8 | −32.4 | −15.5 | −28.2 |

- Money R against B is dropped: the uncapped B is not identified.
- "Price only" excess is final close vs entry and ignores the partial books. That is the replica's convention; both are
  shown.

- **Hybrid R** shrinks the tight-stop losses most:
  - CHOLAFIN −4.53 → −2.26;
  - CCL −2.18 → −0.53;
  - LINDEINDIA −2.32 → −0.69.
- **Excess R**: two-thirds of the live R loss is the market (−1.21 → −0.40) [measured]. This matches #242's
  live-regime reading (ST-13).
- Three open marks carry corporate-action notes:
  - TECHM −4.93R: vendor error after the bonus;
  - HEG: the demerger is unadjusted in the vendor series;
  - APLAPOLLO: a genuine move.

## 2. Cluster concentration

Clusters are PIT return-correlation clusters, not sectors:
- cluster 2 is metals, PSU power and energy, and gold-loan NBFCs;
- cluster 8 is PSU and mid-size banks;
- cluster 10 is rate-sensitive financials and real estate.

| [measured] | live ₹10L book (20 weeks) | call record (21 weeks, ₹2L each on ₹10L) |
|---|---|---|
| median positions | 5 | 22 |
| max positions in one cluster: median, max | 2, **2** | 4, **7** |
| weeks with ≥ 3 in one cluster | **0** | **21 of 21** |
| max cluster heat (open ₹ risk / book): median, max | 4.1%, **9.1%** (cluster 2, wk 2026-08-28) | 10.2%, **17.9%** (cluster 2, 6 names, 2026-08-28) |
| book heat: median, max | 8.2%, 13.5% | 44.5%, 83.4% |

**Shared stops** [measured]: **10 of the 33 live stops** came in 5 pairs that shared an exit week and a cluster:

| week | cluster | names |
|---|---|---|
| W40 | 10 | LTF + CHOLAFIN |
| W41 | 8, banks | UNIONBANK + IDFCFIRSTB |
| W41 | 2 | JSWSTEEL + MANAPPURAM |
| W42 | 10 | PHOENIXLTD + OBEROIRLTY |
| W44 | 2 | SAIL + IIFL |

**Backtest, capped (a) base path** [measured, `cluster_backtest`]:
- **62 of 278 weeks (22.3%)** held ≥ 3 positions in one cluster.
- The week after held **+0.48pp more**, not less: +0.77% vs +0.30% per week, 95% CI [−0.22, +1.16]. The difference
  was positive in 4 of the 5 years with both kinds of week; 2022 was −1.23pp.
- Those weeks took **21.8%** of the underwater losses against **22.3%** of the weeks: **no excess drawdown share**.

**Cap bounds — BOUND ONLY**: cap k positions per cluster on (a), paired over 20 paths [measured]:

| cap | ΔSharpe [5–95%] | paths up | Δ after-tax CAGR | Δ p95 DD | Δ max DD | years + (of 6) |
|---|---|---|---|---|---|---|
| 1 | +0.208 [+0.107, +0.457] | **20/20** | +4.4pp | −1.1pp | −0.1pp | 4 |
| 2 | **−0.152** [−0.297, +0.230] | **2/20** | −3.0pp | +2.6pp | −3.7pp | 3 |
| 3 | +0.027 [−0.141, +0.226] | 11/20 | +0.8pp | −0.4pp | 0.0pp | 4 |

**The response does not rise or fall steadily with the cap**: up at 1, down at 2, flat at 3. Concentration week by week
shows no drawdown or return penalty either. So the cap effects read as **seat reshuffling on one path**, the 0109
lesson, not as a concentration cost [inferred]. Cap 1's 20/20 is notable, but it does not survive the shape across
the grid.

## 3. Active share vs Nifty Midcap150 Momentum 50 (IDEA-23)

**Source** [measured]: NSE Indices, fetched 2026-12-02. These are the constituent list (50 names) and the
30-Nov-2026 factsheet's top-10 weights, which total 46.98%. The other 40 weights are unpublished, so a POINT estimate
and bounds are given.

| book | weeks / dates | median active share POINT [bounds] | trend |
|---|---|---|---|
| live ₹10L book | 20 Fridays, 2026-07-24..11-27 | **0.929** [0.913, 0.941] | falling: 0.961 first half → 0.886 second half (−0.007 per week) |
| 0001 target book (top 30, 1/30) | 6 month-ends, 2026-06-30..11-27 | **0.853** [0.771, 0.967] | rising: 0.824 → 0.934 |

- The live book's overlap grew from INDUSINDBK alone to MCX, then APLAPOLLO, then FEDERALBNK.
- 0001's target overlap fell from 11 names to 3–5.
- **This is not 0001's paper record**, which holds 0 positions since 2026-11-13. No published constituents exist for
  0001's 2019–2026 backtest.
- **ASSUMED:** no index change between the June-2026 rebalance and 30-Nov.

## 4. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **calibration circularity**: B matched on (a)'s fills | **this is the main finding**: matching the mean under a 20% cap collapses (b) onto (a), and B is not even identified for the uncapped book. Achieved mean risk on the base path: (b) 1.63% vs (a) 1.69% [measured]. |
| 2 | **single market history**: 20 paths are a noise band, not independent | not ruled out. The cap results' irregular shape is the tell. |
| 3 | **uncapped additivity** | ruled out by suppression: uncapped CAGR and drawdowns are reported n.m., Sharpe only. |
| 4 | **cluster-cap order effect**: a skipped fill can fill later | not ruled out. Cluster-cap skips: 905 / 277 / 78 for caps 1 / 2 / 3 [measured]. |
| 5 | **unknown index weights** (40 of 50 names) | bounded: POINT with the upper and lower bounds. |
| 6 | **survivorship / PIT** | PIT membership in the engine; PIT clusters (month-end before the date). |
| 7 | **open trades at the cut / live open calls** | eos marked; live open calls marked and labelled, excluded from the closed means. |
| 8 | **sizing and cluster cap confounded in (b)** | ruled out: `cap_b_nocl` separates them, and the sizing part is ≈ 0. |

## 5. Independent re-derivation (rule 3)

A fresh `blind-replica` sub-agent got the METHOD document, the run outputs and the raw files. It wrote its own code
(`2026-12_sizing_cluster/replica/replica.py`), including its own after-tax curve, and did not read the script or any
output. [measured, `replica/replica_results.json`]

| number | original | replica | diff |
|---|---|---|---|
| B, capped book | 3.8137% | 3.8137% | 0% |
| Sharpe medians: cap_a / cap_b / cl1 / cl2 / cl3 | 1.253 / 1.146 / 1.454 / 1.020 / 1.213 | 1.257 / 1.148 / 1.461 / 1.022 / 1.215 | ≤ 0.5% |
| paired ΔSharpe and paths up (all five capped configs) | as §1 and §2 | identical | 0 |
| after-tax CAGR: cap_a / cl1 | 24.1% / 30.4% | 23.7% / 29.8% | 1.7–2.0% (independent tax code) |
| p95 DD, cap_a | 43.6 | 43.2 | 1.0% |
| stopped-loss mean, sd, p5, p95, worst; positions; idle cash | §1 | identical | 0 |
| shared-stop pairs; ₹10L max per cluster and heat | §2 | identical | 0 |
| active share medians: live / 0001 | 0.929 / 0.853 | 0.929 / 0.853 | 0 |

**Reconciled before reporting (rule 3).** Four disagreements:
- **Cluster-flagged weeks**, first build 58 (20.9%) vs replica 62 (22.2%): my bug. 18 of 279 W-FRI labels fall on
  holiday Fridays, and my join found no positions there. Fixed (last session on or before the label): now 62 weeks,
  and the difference +0.48pp matches the replica's +0.477pp.
- **Notional-cap binding**, first build 52% vs replica 100%: my bug. I measured the weight at the entry day's close
  instead of at the sizing equity. Fixed: 100%.
- **Uncapped B**, 7.19% vs 4.39%: both are valid, because B is not identified above about 4.4%. This strengthens §1's
  finding. Money R against B is dropped.
- **Live excess R**, −0.40 vs −0.72: a convention difference (realised R vs price only), not an error. Both are shown.

The live designed-R column was also ambiguous to the replica (`designed_r` −0.78 vs `r_multiple` −1.21). This study
uses `r_multiple`, the realised R.

The fixes changed no conclusion.

## 6. What this means for January — no rule proposed

- **SYS-04**: the stated formula is size = min(risk budget / hybrid R unit, 20% notional, ADV cap, cluster headroom).
  It only differs from today's sizing if the risk budget, not the 20% cap, is what binds. That means **lower average
  risk** (B ≈ 1–1.5%), or **a looser notional cap**. Either is a different book from (a), and either would need its
  own pre-registration.
- **SYS-06**: no measured concentration penalty, in the backtest or in the ₹10L book, which never held ≥ 3 names in one
  cluster. The call record is concentrated (≥ 3 in one cluster every week, up to 7), and 10 of 33 live stops came in
  week-cluster pairs.
  - The cap bounds are non-monotone, so **no cluster cap has a case** on this evidence [inferred].
  - Priors to quote: KILL-14 reshuffle sizing, and 0109 (path-reshuffle noise).

## 7. Owner decisions

1. **The PR** (`research/sizing-cluster`): merge or not. It is a measurement plus inputs, and changes no live
   behaviour.
2. **Test the non-degenerate sizing comparison?** The options:
   - (i) (b) with B fixed below the notional cap, e.g. 1.0% or 1.5%, so the risk budget binds; the book then carries
     less average risk;
   - (ii) (b) at matched risk with the notional cap raised, e.g. 30%;
   - (iii) stop here: the measured gap at today's cap is zero.
   - Options (i) and (ii) are new configurations. They count as "added after first look" and spend no trial as
     measurements.
