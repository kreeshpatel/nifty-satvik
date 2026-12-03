# RP-06 — post-trade grade of every closed issued call — 2026-12

**Class: MEASUREMENT (a record).** No rule proposed, no trial, no sealed read, no live change. **Standing counts:
screens 25 · sealed opens 4 · n_trials 3.**

**Goal line.** RP-06 / SYS-12 (IDEA-27): was the live loss process or outcome?

**Files.**
- Method, committed before compute: [`2026-12_rp06_post_trade_METHOD.md`](2026-12_rp06_post_trade_METHOD.md) (`3b3aa0e`).
- Script: `pipelines/diagnostics/diag_rp06_post_trade_2026_12.py`.
- Outputs: [`2026-12_rp06_post_trade/`](2026-12_rp06_post_trade/): `per_call.csv`, `rp06.json`.

**Inputs.**
- `results/issued_calls.json` as of 2026-11-27, main `07f0038`.
- **22 closed calls**: 18 stop, 2 stop_part, 2 sma_break. 5 of them were held by the ₹10L book.
- `results/stop_record_weekly.json` is not on main yet; stop checks use the record and prices, as the method states.

## 1. Process vs outcome

[measured, `rp06.json`]

| | good outcome (R > 0) | bad outcome |
|---|---|---|
| **good process (score ≥ 4)** | **1** (SAIL, +0.03R) | **20** |
| **bad process** | 0 | **1** (MANAPPURAM, score 3) |

- **Average process score: 4.45 of 5.**
- **20 of 22 closed calls followed the process and still lost.** The live loss is an outcome problem, not an
  execution problem [inferred from the 2×2].

**Pass rate per process point** [measured]:

| point | pass rate | note |
|---|---|---|
| inside the stated buy zone | **54.5%** (12/22) | see below |
| size matched the rule | 100% | |
| stop honoured (weekly close, next-open fill) | 95.5% | M&MFIN: stop0 vs card stop > 0.5% |
| exit followed the rule | 100% | |
| slippage within the tier band | 95.5% | MANAPPURAM: fill vs vendor open outside the 0.05% large-cap band |

**The zone point is a record/card inconsistency, not a trading lapse** [measured, per-call check]:
- All 10 "misses" are inside the engine's band (signal-week low to high), which is the rule the record fills on.
- They are outside the **narrower zone printed on the card** from 2026-08-12, which runs from the card entry to the
  week high.
- 8 of the 10 filled **below** the printed zone, at a better price than the card asked for. 2 filled marginally
  above (HINDALCO 1053.40 vs 1051.08; UNIONBANK 183.69 vs 183.49).
- **The card's printed buy zone and the record's fill band disagree.** That is a product/record fix for the owner's
  queue, not a strategy question.

## 2. Where the loss came from, in R

Per call, components sum to the designed R.

| | R | market (β × Midcap 150) | cluster | stock-specific | gap beyond stop | entry slippage |
|---|---|---|---|---|---|---|
| **all 22 closed calls, sum** | **−30.45** | **−25.84** | +0.73 | **+10.15** | **−13.86** | −1.63 |
| share of the loss over the 21 losing calls | 100% | **70.3%** | −4.1% | **−14.6%** | **42.5%** | 5.9% |

[measured, `rp06.json` `loss_share_over_losing_calls`; per call in `per_call.csv`]

- **Market** is the largest source (70%).
- **Gap-through beyond the stop** is the second (42.5%). CHOLAFIN alone is −3.53R of gap.
- **Stock-specific moves net to about zero.** The −15% share is one call, USHAMART (§4). Clusters added −4%.
- The book lost because it carried market beta into a falling midcap market, and because the weekly-close stop
  filled gaps.

Same reading as #242 (ST-13) and #244 [inferred].

**Mean R across closed calls** [measured]:

| designed R | hybrid R | excess R vs Midcap 150 |
|---|---|---|
| **−1.38** | **−0.97** | **−0.36** |

## 3. Artifact check (rule 2)

| # | could the result be an artifact of… | status |
|---|---|---|
| 1 | **small sample, one regime** (22 calls, 2026-07..11) | not ruled out. This is a record, not an estimate. |
| 2 | **partial exits and tight stops** inflate the price-to-R leverage (SAIL, USHAMART: about 3% stops, market and stock terms about ±5R that offset) | not ruled out. The residual absorbs it. The shares are robust in sign; their size leans on these two calls. |
| 3 | **stop_part checked against stop0** (the ratcheted stop is unrecorded) | stated. Both stop_part calls pass. |
| 4 | **slippage by construction** (paper fills at the open) | stated. The one miss is a data mismatch (fill vs vendor open). |
| 5 | **vendor-adjusted cache vs fills** | not ruled out. It affects β and the cluster returns slightly. |

## 4. Independent re-derivation (rule 3)

A fresh `blind-replica` got this METHOD doc and the raw files only. [measured, `replica/replica_results.json`]

| number | original | replica |
|---|---|---|
| 2×2 (good/good, good/bad, bad/good, bad/bad) | 1 / 20 / 0 / 1 | 1 / 20 / 0 / 1 |
| average process score | 4.455 | 4.455 |
| point pass rates (zone, size, stop, exit, slippage) | .545 / 1 / .955 / 1 / .955 | .545 / 1 / .955 / 1 / .955 |
| loss share: market / cluster / stock / gap / slippage | .703 / −.041 / −.146 / .425 / .059 | .703 / −.041 / −.146 / .425 / .059 |
| mean designed / hybrid / excess R | −1.384 / −0.974 / −0.355 | −1.384 / −0.974 / −0.355 |

**Identical.** The replica added three refinements, all [measured] from its run:
- **MANAPPURAM** fails the slippage point only because its fill and its exit are both exactly 1.00339× the cached
  open. That is a later vendor back-adjustment (dividend), not slippage [inferred from the constant ratio]. Its "bad
  process" cell is a data artifact. Corrected for it, all 22 calls are good process (1 good outcome, 21 bad).
- **USHAMART alone** sets the sign of the stock-specific share: −0.146 with it, +0.025 without it (partial exit,
  long hold, about 3% stop). **Treat the stock-specific share as about zero, not as a help.** The market (70%) and
  gap (42%) shares are robust.
- **Buy-zone reading:** HINDALCO and UNIONBANK (issued 2026-08-07) already carry a printed zone. Using the printed
  zone only from 2026-08-12 gives a zone pass rate of 14/22 and an average score of 4.545. The 2×2 is unchanged.

## 5. Owner queue (no rule proposed)

- **The card's printed buy zone vs the record's fill band.** The card prints entry..high; the record fills anywhere in
  low..high. Choose which is the rule and make the two agree. This is a product change, and a live-behaviour
  question if the record's fill band moves.

## 6. Addendum (2026-12-03) — open calls marked at the last close; an all-calls summary

Method, committed before compute: [`2026-12_rp06_addendum_METHOD.md`](2026-12_rp06_addendum_METHOD.md) (`4864d66`).
Record: `2026-12_rp06_post_trade/rp06_addendum.json`, with `per_call_open.csv` and `per_call_all.csv`.

**The record is not loser-only once the open calls are in** [measured]:

| set | n | mean designed R | mean hybrid R | mean excess R vs Midcap 150 | share R > 0 |
|---|---|---|---|---|---|
| closed only | 22 | −1.38 | **−0.97** | −0.36 | 5% |
| open, marked 2026-11-27 | 17 | +0.65 | +0.46 | +0.69 | 76% |
| **all calls** | 39 | **−0.50** | **−0.35** | **+0.10** | 36% |
| all calls, excluding the 2 flagged artifacts | 37 | −0.33 | −0.18 | +0.30 | 38% |

**Flagged as artifacts in the table** [measured from the price cache]:
- **MANAPPURAM** (closed): fill and exit are both exactly 1.00339× the cached open, a later vendor back-adjustment.
- **TECHM** (open): corporate action pending; the vendor's bonus adjustment halves the cached price, so its −6.2R is
  an artifact (+0.5R on the cache's own basis, per the replica).

**Other measures:**
- **All-calls 2×2** (open: good process = score ≥ 3 of 4; outcome = marked R > 0): good / good **13**, good / bad
  **23**, bad / good **1**, bad / bad **2**. Both bad-process / bad-outcome calls are the flagged artifacts.
- Open calls' process score so far: **3.53 of 4**. Most misses are the printed-zone point (#251 resolves it).
- **The stock-specific share** over losing closed calls is **−14.6% with USHAMART** and **+2.5% without it**: about
  zero either way.

**Replica of the addendum** (rule 3) [measured, `replica_addendum/replica_results.json`]:

| number | original | replica |
|---|---|---|
| open calls | 17 | 17 |
| all-calls mean designed / hybrid / excess R | −0.498 / −0.351 / +0.099 | −0.498 / −0.351 / +0.099 |
| all-calls 2×2 | 13 / 23 / 1 / 2 | 13 / 23 / 1 / 2 |
| stock share with / without USHAMART | −14.6% / +2.5% | −14.6% / +2.5% |

**Identical.** One open choice: excess R for the five calls entered after the TRI's last date (2026-11-13). The index
is held flat there; leaving those calls blank gives an all-calls excess R of +0.144 (n = 34) instead of +0.099.
