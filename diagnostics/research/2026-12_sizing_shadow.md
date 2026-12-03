# Sizing engine in SHADOW (SYS-04, Build 1): first report

**Class: ENGINE (shadow), with a measurement report.** No live behaviour changes. No fill, stop or live size moves,
and the ₹2L call-record sizing and the ₹10L book are untouched. No trial counter moves. **Standing counts: screens 25 ·
sealed opens 4 · n_trials 3.**

**Goal line.** This is the first component of the complete model (ROADMAP "Build track", item 1). Sizing is the lever
the owner chose on 2026-12-02 (decision B: a 1.0% hybrid-R risk budget). The shadow record starts the SYS-04 L4
26-week clock from the first scan after merge. No component gets capital without that record.

## 1. Spec (pre-stated by the owner, 2026-12-03; not tuned)

`nq/risk/sizing.py`, `size(card, book_state, market_data)`:
- **R_unit** = max(entry − stop, 1.0 × weekly ATR13 at the signal week), per share.
- **shares** = floor(min of four limits):
  - 1.0% of book equity / R_unit;
  - 0.20 × equity / price;
  - 0.02 × median 20-session traded value / price;
  - heat headroom / R_unit, where heat headroom = 6% of equity − the open hybrid risk.
- **Gap stress, report only:** the loss at a stop gap of 2× and 3× R_unit, and over 3 sessions locked at the lower
  circuit band. The band is **[assumed] 20%** where unknown.
- **Shadow book.** The scan sizes every issued call against the call record's fixed ₹10L base:
  - a filled call at its fill and record stop (stop0), on its fill date;
  - an unfilled card at its card entry and card stop, on the first session after issue;
  - heat = the shadow risk of the filled calls still open on that date;
  - liquidity = the median Close × Volume of the 20 sessions before that date (`scripts/shadow_sizing.py`).
- **Fields.** The record gains `shadow_size_shares`, `shadow_size_inr`, `shadow_risk_inr`, `shadow_binding_cap` and
  `shadow_gap3x_loss_x_budget`.
  - The API strips them for every non-admin (`routers/signals.py`).
  - The member cards never carry them.

## 2. Backfill: all 51 issued calls, as of 2026-11-27

[measured, `diagnostics/research/2026-12_sizing_shadow/report.json`, `per_call.csv`; built by
`pipelines/diagnostics/backfill_shadow_sizing_2026_12.py` on the live cache, sha256 in the report]

| | live (₹2L rule) | shadow |
|---|---|---|
| filled calls sized above zero | 39 of 39 | 18 of 39 |
| median size, filled | ₹2,00,000 | ₹0 (heat-bound); ₹1,16,468 where heat does not bind (16 calls) |
| rupee risk, max / min, filled | **4.6×** (₹4,327 to ₹20,000, designed); 3.0× in hybrid units | 1.11× where heat does not bind (₹8,991 to ₹10,000) |
| which limit binds, all 51 | — | heat **35**, risk budget **15**, notional **1**, liquidity 0 |
| gap 3× loss / budget, max | — | 3.0× |
| worst stress loss / budget, max | — | **9.7×** (3 sessions locked at an assumed 20% band) |

Every live field in `results/issued_calls.json` is byte-identical. The backfill asserts it before writing, and
`tests/test_shadow_sizing.py` holds it.

**Reading.**
- **The heat cap is the binding limit on the call record** [inferred]. The call record acts on every card, whatever
  capital is free, so it often holds 15 or more open calls. At 1% each, a 6% heat budget admits about six. The
  shadow therefore sizes most later calls at zero (27 of 51). That is the spec working as written, not a defect. A
  capital book would choose which six to hold.
- **Where heat does not bind, the rule equalises risk** [measured]: 1.11× max/min, against 4.6× for the ₹2L rule.
- **The 7.2× in #244 does not reproduce here** [measured]. #244 measured ₹3,035 to ₹21,823 over the 39 calls of its
  own date. Today's record, with the 10% stop floor, gives ₹4,327 to ₹20,000.
- **The hybrid floor binds on 29 of 51 calls** (stop distance under one weekly ATR). On those calls the designed
  stop alone would have over-sized.

## 3. Tests

- **L1 property tests** (`tests/test_sizing_engine.py`, hypothesis, 400 examples): risk ≤ budget; notional ≤ 20%;
  ≤ the liquidity cap; integer shares ≥ 0; zero at zero heat headroom; split-proof within one share; monotone
  non-decreasing in the budget; R_unit is the hybrid floor.
- **L2 gap stress:**
  - a VMART-like card (₹0.05 stop): the ATR floor binds, R_unit = ATR;
  - a plain card's 2× / 3× / circuit multiples;
  - the band changes the stress, never the size;
  - a thin name binds on liquidity;
  - unknown liquidity is noted, not capped.
- **Wiring** (`tests/test_shadow_sizing.py`):
  - only shadow_* keys are written; every live field is byte-identical;
  - all committed calls are backfilled;
  - heat accumulates over open calls and is freed on exit;
  - missing price data carries the prior values;
  - liquidity uses the 20 sessions before the call.
- **API** (`dashboard/backend/tests/test_research_book_10l.py`): members get no shadow_* field; the owner does.

## 4. Artifact checks

1. **The call record is not a capital book.** Heat binding on 35 of 51 calls is a property of the record, which
   follows every card, not of the rule. A shadow on the ₹10L book would bind less. *Stated; the spec names the call
   record.*
2. **The circuit band is assumed (20%).** F&O names have no fixed band, and other names may have 5% or 10%. The 9.7×
   worst case is therefore an upper bound for 20%-band names. *Stated.*
3. **Order of same-day calls.** Heat is filled in date order, then by call id, so a different order on the same day
   would move which calls get the residual headroom. *Stated.*
4. **ATR source.** The live cache's daily bars are used, the same as `weekly_atr13_at` in #257. *Ruled out as a
   definition gap.*
5. **Liquidity PIT.** Only sessions strictly before the call's date are used. *Ruled out by test.*
