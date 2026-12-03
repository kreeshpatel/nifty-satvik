# Sizing engine in SHADOW (SYS-04, Build 1): report, revision 2

**Class: ENGINE (shadow), with a measurement report.** No live behaviour changes. No fill, stop or live size moves,
and the ₹2L call-record sizing and the ₹10L book are untouched. No trial counter moves. **Standing counts: screens 25 ·
sealed opens 4 · n_trials 3.**

**Goal line.** This is the first component of the complete model (ROADMAP "Build track", item 1). Sizing is the lever
the owner chose on 2026-12-02 (decision B: a 1.0% hybrid-R risk budget). The merge starts the SYS-04 L4 26-week shadow
clock. No component gets capital without that record.

**Revision 2 (owner, 2026-12-03).** The first revision wrote one output, `shadow_*`, which ran the heat cap over the
call record. The call record follows every card, so heat bound on 35 of 51 calls and sized 27 at zero. That read the
record, not a capital book. It is replaced by two labelled outputs, and the gap stress now uses each stock's own price
band. The `shadow_*` fields are removed from the record.

## 1. Spec (pre-stated by the owner, 2026-12-03; not tuned)

`nq/risk/sizing.py`, `size(card, book_state, market_data)`:
- **R_unit** = max(entry − stop, 1.0 × weekly ATR13 at the signal week), per share.
- **shares** = floor(min of the limits that apply):
  - 1.0% of book equity / R_unit;
  - 0.20 × equity / price;
  - 0.02 × median 20-session traded value / price;
  - heat headroom / R_unit, where heat headroom = 6% of equity − the open hybrid risk (book output only).
- **Gap stress, report only:** the loss at a stop gap of 2× and 3× R_unit, and over 3 sessions locked at the lower
  circuit band, each as a multiple of the 1% budget.

`scripts/shadow_sizing.py` writes two outputs:

| output | what it sizes | heat cap | stop | open risk |
|---|---|---|---|---|
| `standalone_size_*` | every issued call | **OFF** (a member with a fresh book) | stop0 if filled, else the card stop | none |
| `book_size_fills` | every fill of the ₹10L paper book (`results/paper_trades_10l.jsonl`) | **ON**, 6% | max(card stop, 0.9 × fill) when the fill joins an issued call; else the book's last-seen stop | the book's ACTUAL open positions on the fill date: real shares × hybrid R unit |

- Price is the fill for a filled call or book fill, the card entry otherwise. Equity is the ₹10L base
  (`call_metrics.EQ0`) for both; for the book this is **[assumed]**, because the book's daily NAV is not committed.
- **Price band.** From `results/surveillance_record.json`, the latest band list on or before the signal (issue) date.
  A name with no band there gets 20% and is flagged `band_source = "fallback_20"`. The record starts on 2026-11-23,
  and F&O names carry no fixed band.
- `book_size_fills` is written on the issued call the fill belongs to (the `book_10l` join). Fills that join no call
  (before the record began on 2026-07-24, or not joined) are reported in `per_book_fill.csv` only.
- Both prefixes are owner-only. The API strips them for every non-admin (`routers/signals.py`), and the member cards
  never carry them.

## 2. Backfill as of 2026-11-27

[measured, `diagnostics/research/2026-12_sizing_shadow/report.json`, `per_call.csv`, `per_book_fill.csv`; built by
`pipelines/diagnostics/backfill_shadow_sizing_2026_12.py` on the live cache, sha256 in the report]

| | live (₹2L rule), filled calls | standalone (heat OFF), all 51 calls | book (heat ON), 10 ₹10L fills |
|---|---|---|---|
| which limit binds | — | risk budget **48**, notional **3**, liquidity 0, heat 0 | risk budget **5**, heat **5** |
| sized at zero | 0 | **0** | **3** (POWERINDIA, OBEROIRLTY, IIFL) |
| rupee risk, max / min | **4.6×** designed (₹4,327 to ₹20,000); 3.0× in hybrid units | **1.19×** (₹8,378 to ₹10,000); p90/p10 1.09× | 2.1× over the 7 sized (₹4,755 to ₹9,991) |
| gap 3× loss / budget, max | — | 3.0× | 3.0× |
| circuit-lock loss / budget, max | — | **9.76×** (20% fallback); **5.86×** where the band is on record | **9.34×** (20% fallback, all 10) |

- **Bands found:** 2 of 51 calls have a band on record at the signal date (both 20%, issued 2026-11-27); 49 use the
  flagged 20% fallback. All 10 book fills predate the record and use the fallback.
- **Book heat at each fill** [measured]: 0.0, 2.0, 3.2, 4.2, 4.3, 5.4, 5.5, 7.2, 6.6, 7.9% of ₹10L. The actual ₹10L
  book has run above the 6% heat cap since 2026-09-21. The shadow rule would have taken no new name after that until
  a position closed.
- Every live field in `results/issued_calls.json` is byte-identical. The backfill asserts it before writing, and
  `tests/test_shadow_sizing.py` holds it.

**Reading.**
- **Standalone, the rule equalises risk** [measured]: 1.19× max/min, against 4.6× for the ₹2L rule. The notional cap
  binds on 3 calls; liquidity never binds on this record.
- **In the book, heat is the binding limit from the seventh fill** [measured]. That is the 6% cap working against
  the book's real positions, each sized at 20% notional by the live rule.
- **The gap-3× multiple is 3.0× by construction** wherever the risk budget binds (3 × shares × R_unit / budget). The
  circuit lock is the real tail: about 5 to 10 times the budget for a full-size position.
- **The hybrid floor binds on 29 of 51 calls** (stop distance under one weekly ATR). On those calls the designed
  stop alone would have over-sized.

## 3. Tests

- **L1 property tests** (`tests/test_sizing_engine.py`, hypothesis, 400 examples): risk ≤ budget; notional ≤ 20%;
  ≤ the liquidity cap; integer shares ≥ 0; zero at zero heat headroom; split-proof within one share; monotone
  non-decreasing in the budget; R_unit is the hybrid floor.
- **L2 gap stress:** VMART-like card (ATR floor binds); a plain card's 2× / 3× / circuit multiples; the band changes
  the stress, never the size; a thin name binds on liquidity; unknown liquidity is noted, not capped.
- **Wiring** (`tests/test_shadow_sizing.py`):
  - both outputs on every committed call, no `shadow_*` left;
  - only the shadow keys are written, every live field is byte-identical;
  - standalone ignores heat with 12 open calls;
  - the book sizes zero on heat when its actual open positions exceed 6%;
  - an exited book position frees its heat;
  - the band comes from the record on or before the signal date, else the flagged fallback;
  - missing price data carries the prior;
  - liquidity uses the 20 sessions before the call.
- **API** (`dashboard/backend/tests/test_research_book_10l.py`): members get no `standalone_size_*` or `book_size_*`
  field; the owner does.

## 4. Artifact checks

1. **Bands are mostly the fallback.** 49 of 51 calls and all 10 book fills predate the band record. The 9.76× and
   9.34× circuit multiples are 20%-band upper bounds; on recorded bands the worst is 5.86×. *Stated; the record fills
   forward from 2026-11-23, so new calls get real bands.*
2. **Book equity is a constant ₹10L.** The book's NAV moved over the period, so the budget and heat cap in rupees are
   approximations. *Stated, [assumed].*
3. **Book stops for unjoined fills.** Five fills join no issued call, and use the book's last-seen stop, which can be
   a trailed stop above the initial one. That understates their R unit and the heat they carry. *Stated.*
4. **Order of same-day fills.** Three fills on 2026-07-06 are taken in trade-id order. *Stated.*
5. **Liquidity PIT.** Only sessions strictly before the call's date are used. *Ruled out by test.*
6. **ATR source.** The live cache's daily bars, the same as `weekly_atr13_at` in #257. *Ruled out as a definition gap.*
