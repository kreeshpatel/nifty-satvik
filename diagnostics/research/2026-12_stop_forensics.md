# Stop-loss forensics, 2026-12 — why trades get stopped

**Class: MEASUREMENT.** No rule change, no trial, no screen row, no sealed read. **Standing counts: screens 25 · sealed
opens 4 · n_trials 3** (unchanged). Roadmap: System 6 Risk manager (stop design) and System 3 inputs, P1.

**Goal line.** This shows whether the stop losses that cost the swing book come from something a January rule could
reach. If a rule could reach them, it would improve the after-cost, risk-adjusted return the mission is judged on.
The answer here: nothing tested separates the real book's stops from what random entries through the same exits
produce.

- Method, committed before any result: [`2026-12_stop_forensics_METHOD.md`](2026-12_stop_forensics_METHOD.md) (commit
  `37143f9`).
- Script: `pipelines/diagnostics/diag_stop_forensics_2026_12.py`.
- Record: [`2026-12_stop_forensics.json`](2026-12_stop_forensics.json), with per-trade tables in
  [`2026-12_stop_forensics/`](2026-12_stop_forensics/).
- Reproduce: `python pipelines/diagnostics/diag_stop_forensics_2026_12.py --live-ohlcv <live cron ohlcv.pkl>`
  (`--reuse-replay` reads `lab_cache`, which the first run verified equal to a fresh replay).

## 0. Method before result (rule 1)

The formulas, with line numbers, the data windows, the universe, and how dependent samples are handled are in the
METHOD document, §1–§4. In short:

| set | what | trades |
|---|---|---|
| A live | call records bought from 2026-07-01 (`results/attribution_ledger.csv`), funded flag from `results/paper_trades_10l.jsonl` | 66 (33 stopped, 1 closed winner, 5 other closed, 27 open) [measured, `trades_A.csv`] |
| B_unc | `replay({"uncapped": True})`, 2019-01-07..2024-06-27 entries, prices cut 2024-06-30 | 526 (229 S, 173 W, 40 O, 84 open; 1 degenerate) [measured, `trades_B_unc.csv`] |
| B_cap | `replay({})`, the capped live book, same window | 77 (32 S, 27 W, 8 O, 10 open) [measured, `trades_B_cap.csv`] |
| C placebo | N2 random entries, swing's exits, B_unc config, seeds 0–9 | 10,127 (4,273 S, 3,689 W, 1,607 O, 558 open; **574 degenerate**, excluded) [measured, `trades_C.csv.gz`] |

Dependence is handled by a cluster bootstrap on entry ISO week, with all placebo seeds pooled into the same weeks.
There are 30 tests (15 features × 2 contrasts), Holm-adjusted jointly.

**Anchors reproduced first (rule 4)** [measured, JSON `anchors`]:
- B_cap Sharpe **1.025**, MaxDD **−40.1%**;
- B_unc total **650.2R** (filtered, marked-at-cut), and 260.44R unfiltered.

The fresh replays were byte-equal to `lab_cache/4009e76e…` and `lab_cache/837c4624…`.

**Scope notes, fixed before the run (rule 5):**
- N4 replaced by N2: N4 disables stops, so it holds no stopped trade.
- The placebo was regenerated: the suite cache is absent and never stored ledgers.
- Placebo uses 10 seeds, not 100.

**Nothing was added after first look.** Two code fixes were made after the first run and change no method:
- an `event_log` truthiness crash, raised before any feature was computed;
- writing the owner table and gzipping the placebo CSV, done after results and display only.

One further fix came out of the replica: β alignment (§6). It is a bug fix to a formula the METHOD already specified,
not a change of method.

## 1. Live failure-mode tally (description; rule fixed in METHOD §5)

**33 live stopped call records** [measured, `stop_causes_live.json`]:

| dominant cause | all 33 | funded by the ₹10L book (6) |
|---|---|---|
| market (β·Midcap150 + cluster explain > 60% of the loss) | **16** | 3 |
| gap (> 0.3R lost beyond the stop) | **9** | 2 |
| stock-specific | **5** | 1 |
| stop inside noise (stop < 1 × ATR63) | **3** | 0 |

Each rule that fires is counted, so trades can have several flags: gap 19, market 16, stop inside noise 6.

The same rule applied to the backtest's stops gives a different mix [measured, JSON `tally_share_backtest`]:

| set | stock-specific | gap | market | stop inside noise |
|---|---|---|---|---|
| B_unc | 41% | 30% | 23% | 6% |
| B_cap | 31% | 44% | 19% | 6% |
| placebo | 10% | 14% | 28% | 48% |

- **Live runs heavier on "market"** (48% vs 23%): the live window holds the late-Sep to Oct 2026 midcap slide, with
  6 stops in ISO week 41 and 6 in week 44 [measured]. That is one regime on one path, not a book property
  [inferred].
- **Gap-through** is **51%** of the live stopped loss (23.6R of 46.5R). It is **47%** in B_unc and **53%** in B_cap
  [measured]. **The live gap share is what the backtest predicts**: it is the weekly-close trigger with a next-open
  fill, the design 0105 tested against an intraday stop [inferred].
- Live stops are **tighter** than the backtest's: median 5.2% vs 7.5% (B_unc), and 1.69 vs 2.06 ATR63 [measured].
- No live stop had a surveillance change in the trade. 33% had a results broadcast inside the trade, against 48% in
  B_unc [measured].

## 2. Candidate flaws — **none survive**

The rule (METHOD §4): a feature is a candidate only if Δ_SW (stopped − winners, B_unc) and DiD (Δ_SW in B_unc minus
Δ_SW in the placebo) both have 95% CIs that exclude 0, the same sign, and Holm p < 0.05.

[measured, JSON `comparison`]

| feature | stopped − winners, B_unc [95% CI] | Holm p | DiD vs placebo [95% CI] | Holm p | candidate |
|---|---|---|---|---|---|
| β·market, first 20 sessions | −3.20pp [−4.40, −2.00] | **0.030** | +0.92pp [−0.66, +2.62] | 1.00 | no |
| cluster excess, 20 sessions | −1.69pp [−2.80, −0.64] | 0.052 | −0.83pp [−2.01, +0.29] | 1.00 | no |
| signal-day return | −0.16pp [−1.00, +0.67] | 1.00 | +0.25pp [−0.59, +1.10] | 1.00 | no |
| signal-week return | −1.44pp [−2.67, −0.22] | 0.48 | −0.81pp [−2.09, +0.53] | 1.00 | no |
| distance above 44-day avg | −0.81pp [−2.53, +0.92] | 1.00 | −2.98pp [−4.98, −0.95] | 0.10 | no |
| position in buy band | −0.031 [−0.063, −0.000] | 0.95 | +0.047 [+0.009, +0.084] | 0.35 | no |
| Monday gap | −0.20pp [−0.52, +0.22] | 1.00 | −0.08pp [−0.44, +0.34] | 1.00 | no |
| stop distance % | −1.39pp [−1.86, −0.91] | **0.030** | −0.41pp [−0.95, +0.10] | 1.00 | no |
| stop / ATR63 | −0.23 [−0.41, −0.07] | 0.17 | −0.07 [−0.25, +0.10] | 1.00 | no |
| results broadcast, 20 sessions | +7.3pp [−2.3, +16.8] | 1.00 | +5.1pp [−5.1, +15.0] | 1.00 | no |
| corporate action, 20 sessions | 0 (none in B) | 1.00 | −0.03pp | 1.00 | no |
| surveillance change, 20 sessions | −5.3pp [−9.7, −1.2] | 0.28 | −4.6pp [−9.1, −0.3] | 0.76 | no |
| price-limit hit, 20 sessions | −1.0pp [−5.1, +3.2] | 1.00 | −0.3pp [−4.8, +4.3] | 1.00 | no |
| Midcap150 drawdown from 252d high | +3.92pp [+1.98, +5.67] | **0.030** | +0.86pp [−1.37, +3.09] | 1.00 | no |
| trend state up (close > 50 > 200) | +18.9pp [+8.5, +28.4] | **0.030** | +3.4pp [−8.3, +14.2] | 1.00 | no |

Four features separate stopped trades from winners in the backtest. Stopped trades:
- were entered with the Midcap150 nearer its high and in an uptrend;
- carried tighter stops;
- met a falling market in their first 20 sessions.

**Random entries put through the same exits show the same four gaps.** The placebo's Δ_SW is −4.12pp market,
−0.97pp stop, +3.05pp drawdown and +15.5pp trend. So each is a property of the exits and of the market path, not of
which names the book picks. No DiD survives Holm, and the smallest DiD Holm p is 0.10 (44-day distance). Holm's floor
here is 0.030, set by 2,000 resamples × 30 tests.

## 3. Owner hypothesis — signal-day and signal-week return terciles

Tercile edges come from B_unc closed trades. Signal day: 0.42%, 2.53%. Signal week: 4.17%, 8.82%.
[measured, JSON `owner_hypothesis`]

| | T1 (weak) n · mean R · stop rate | T2 | T3 (strong) | T3 − T1 mean R [95% CI] | T3 − T1 stop rate [95% CI] |
|---|---|---|---|---|---|
| signal-day, B_unc | 147 · +0.44 · 51% | 147 · +0.44 · 57% | 147 · +0.98 · 47% | +0.53 [−0.24, +1.39] | −4.1pp [−15.6, +7.7] |
| signal-day, placebo | 5,457 · +0.36 · 48% | 2,536 · +0.44 · 39% | 1,020 · +0.31 · 28% | −0.05 [−0.32, +0.22] | −20.1pp [−23.8, −16.1] |
| signal-week, B_unc | 147 · +0.21 · **65%** | 147 · +0.55 · 51% | 147 · +1.11 · **39%** | +0.89 [−0.00, +1.87] | **−25.2pp [−37.5, −12.6]** |
| signal-week, placebo | 7,518 · +0.38 · 46% | 1,040 · +0.32 · 30% | 453 · +0.45 · 23% | +0.07 [−0.26, +0.43] | −23.2pp [−28.4, −17.6] |
| signal-week, B_cap (n 14/32/21) | +1.80 · 71% | +0.97 · 47% | +0.12 · 33% | −1.68 [−6.87, +2.05] | −38.1pp [−72.7, −2.6] |

Holm across these 4 owner tests [measured]:

| test | Holm p |
|---|---|
| signal-week, stop rate | **0.004** |
| signal-week, R | 0.16 |
| signal-day, R | 0.37 |
| signal-day, stop rate | 0.51 |

- **A weak signal week does stop more often** [measured]. The placebo shows the same drop (−23pp), so it is
  mechanical: a small weekly candle puts the stop (the week low) close to the entry [inferred].
- **On net R the weak tercile is not significantly worse.** The CI touches zero, Holm p is 0.16, and in the capped
  live book the sign reverses [measured].
- The signal day shows nothing.

## 4. Hindsight bounds — labelled HINDSIGHT, not a rule

Bounds are reported for the two owner features only, since there is no candidate. The cut drops every closed B_unc
trade in the weak tercile. [measured, JSON `hindsight_bounds`]

| cut | R "saved" | by entry year 2019 / 20 / 21 / 22 / 23 / 24 | years positive |
|---|---|---|---|
| drop weak signal-week (T1), B_unc | **−31.3R** (costs R) | +22.3 / −59.7 / −8.2 / +9.6 / −2.1 / +6.8 | 3 of 6 |
| drop weak signal-day (T1), B_unc | **−65.4R** (costs R) | −14.4 / −37.4 / −16.2 / +7.6 / −10.6 / +5.6 | 2 of 6 |

Even with perfect hindsight, avoiding the weak-signal tercile **loses** R, and the sign is unstable by year. The
tercile's stops are cheap, and its winners pay for them. This matches Law III and 0121: a worse-than-average cohort
can still be positive-EV [inferred].

## 5. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **window length**: stopped trades are short, so they see less market and fewer events | **ruled out for the tests**: every tested market and event feature uses a fixed 20-session window. Holding-window numbers appear only in the live post-mortem. |
| 2 | **mechanical exit coupling**: tight stops stop more for any entry | **this is the finding**: the DiD against the same exits removes every Δ_SW. |
| 3 | **overlapping trades, one market path, shared placebo history** | handled by the entry-week cluster bootstrap with seeds pooled per week. Still a single 2019–24 path, so the CIs are conditional on that history (not ruled out). |
| 4 | **degenerate-R outliers** (VMART −389.75R; 574 placebo stops under 0.5%) | ruled out: excluded under the live guard's 0.5% floor, and counted. |
| 5 | **open trades at the cut** | ruled out for R: open trades are excluded. **Not ruled out for the live stop rate**: 27 of 66 live calls are still open, so the live stopped-share of closed trades (85%) is inflated by the winners still running. Live is description only. |
| 6 | **placebo geometry differs** (median placebo stop 2.4% vs 7.5% real) | not ruled out: the DiD compares S−W gaps at different stop levels, so it is weakest on the two stop-geometry features. The real book's own Δ_SW on stop % (−1.39pp) is also small next to its 7.5% median. |
| 7 | **uncapped vs funded seats** | B_cap is described beside B_unc. It agrees on gap share and the tally mix, and reverses on the signal-week R sign (n = 67). |
| 8 | **live price vendor** (yfinance-adjusted cache, TRI to 2026-11-13) | trade returns use ledger fills. Market and cluster parts use vendor closes. No live stop exits after the TRI's last date. 7 live trades lack the 20-session window. |
| 9 | **CA coverage** | the backtest CA register is demergers only, so splits and bonuses are invisible (vendor-adjusted). The CA feature is effectively zero in B and uninformative. |

## 6. Independent re-derivation (rule 3)

A fresh `blind-replica` sub-agent got the METHOD document and fills-only ledgers, wrote its own code
(`2026-12_stop_forensics/replica/replica.py`, nothing imported from `nq/` or the study script), and used its own
bootstrap seed. [measured, `replica/replica_results.json`]

| number | original | replica | diff |
|---|---|---|---|
| anchor, B_unc filtered marked-at-cut | 650.2R | 650.19R | 0.00% |
| Δ_SW and DiD, all 15 features | table §2 | identical | max relative 2e-16 |
| candidate set | none | none | same |
| live tally market / gap / stock / noise | 16 / 9 / 5 / 3 | 16 / 9 / 5 / 3 | same, 33 of 33 per-trade causes agree |
| owner terciles (n, mean R, stop rate) | §3 | identical to 3 dp | — |
| Holm p (bootstrap, different seeds) | e.g. clx20 Δ_SW 0.052 | 0.030 | resampling noise; DiD null either way |

**Reconciled before reporting (rule 3).** The first comparison disagreed on the live tally: market 15 vs 16, because
GLENMARK's share was 0.571 vs 0.603. The cause was my β: it paired stock returns with TRI returns on TRI's own
calendar. The TRI has a session the vendor stock series lacks (2026-02-01, the Sunday Budget session), so one stock
return spanned two TRI sessions. The replica's as-of alignment is correct. `beta_at` now samples TRI as-of each stock
bar, and the whole study was re-run; the numbers in this report are the corrected run. The fix moved only the β-based
quantities (`mkt20_beta`, the market share, and therefore the tally). No candidate verdict changed. The other
interpretations the replica had to make are in `replica/RESULT.md`. Four live calls sit within ±0.03 of the 0.60
market threshold (GLENMARK 0.603, LINDEINDIA, ANGELONE, OBEROIRLTY about 0.48–0.50): their cause label is fragile to
β or peer choice [inferred].

## 7. Hypotheses for January pre-registration — none is a candidate flaw

Listed so January can choose with the evidence in hand. **No rule change is proposed.**

| hypothesis | economic reason | prior it must beat | evidence here |
|---|---|---|---|
| Size or stop by regime (entries near Midcap150 highs stop more) | stops are path-driven and cluster in market slides | 0109 disaster floor KILL, 0154 drawdown governor (System 6) | Δ_SW +18.9pp trend-up, but placebo +15.5pp: a market property, not selection |
| Minimum stop width in ATR | a tight stop sits inside noise | 0106 widen-stop KILL, 0105 hard-stop KILL; the degenerate guard (live) | Δ_SW −1.39pp stop %, DiD n.s.; only 3 live stops "inside noise" |
| Gap budget (the weekly-close trigger loses ~half the stop's R beyond the stop) | a next-open fill after a weekly close | 0105 (an intraday stop was worse: whipsaw > recovery), 0147 (−0.05R on the funded book then) | gap share 47–53% in every set, live included: by design, not a live defect |
| Skip weak signal weeks | a small candle gives a near stop | 0104 ext_cap KILL, 0117 (post-entry hindsight-only), Law III / 0121 | stop rate −25pp (mechanical, same in placebo); hindsight bound −31R |

All four prior KILLs (0104, 0105, 0106, 0109) are quoted as **KILL (2026-07 epoch, v1 book) — not re-tested under the
current harness**.

## 8. Owner decisions

1. **Merge the PR?** It adds the study, the owner-only display, and a gated API field.
   - Yes: the display is admin-only even when the book is public, and changes nothing the book does
     [measured, `test_stop_causes_are_owner_only_even_when_the_book_is_public`].
   - No: keep the study on its branch.
2. **January: carry any §7 hypothesis to pre-registration?**
   - None: no candidate survived.
   - Or pick one, accepting it starts from a null DiD here.
