# Fill versus stop — METHOD

**Committed before any compute.** **Class: MEASUREMENT.** No trial counter moves. No sealed-slice read: every
backtest uses `nq.lab.runs.cut_universe` (bars ≤ 2024-06-30, asserted). **Standing counts: screens 25 · sealed opens 4 ·
n_trials 3** (from `diagnostics/research/n_trials.json` and `label_screen_ledger.md`).

**Goal line.** This serves ROADMAP P2 "Fill-band and minimum-stop questions". It checks whether the live swing book can
buy at or below the stop the card prints. That would be a position that starts already stopped out. The check bears
on the mission's −25% drawdown limit and on the forward record's integrity.

**Why** (owner, 2026-12-03, closing #251): the signal-week band low can sit below the card's stop. J&K Bank: band low
145.25 < stop 149.75. The engine fills on any open strictly inside (band_low, band_high), so an open between band_low
and the card stop is a fill the engine accepts below the printed stop.

## 1. Definitions (with source)

- **Engine fill rule.** Fill at the first window session whose open is strictly inside (lo, hi). The open must also not
  be above SMA_signal × 1.20. Source: `scripts/run_bhanushali_weekly_rank.py` in-range branch (`elif o_["lo"] < opn <
  o_["hi"]`).
- **Engine stop.** `st = max(lo, fill × (1 − max_risk_pct))`, with max_risk_pct 0.10. It is computed *from the fill*
  (same file, sizing block: `en = opn; st = o_["lo"]`, then `st = max(st, en * (1.0 - max_risk_pct))`).
- **Card entry** = the signal-week close if lo < close < hi, else (lo + hi)/2 (`run_bhanushali_cron.py`, the signal
  loop).
- **Card stop** = `max(lo, card_entry × 0.90)` (`_record_stop`). Live rows use the `stop` field as printed.
- **Card zone** (the 2026-11-30 rule) = [card_entry, min(hi, card_entry × 1.03)] (`_buy_guidance`).
- **Fill zones**, from the fill price f:
  - (a) above the card zone: f > min(hi, 1.03 × entry);
  - (i) inside the card zone: entry ≤ f ≤ top;
  - (ii) between stop and entry: stop < f < entry;
  - (iii) at or below the stop: f ≤ stop.
- **Three counts:**
  - fills below card entry (zones ii + iii);
  - fills at or below the card stop (zone iii);
  - calls where card stop > band_low, so a fill below the stop was possible.
- **R.** Live: the record's `r_multiple` (closed) and `r_now` (open, marked at the record's last close).
  Backtest: the ledger's `R` (engine stop0, partial exits included).
- **Hybrid R** = R × (f − stop0) / max(f − stop0, weekly ATR13). This is the #244 definition;
  ATR13 = `diag_sizing_cluster_2026_12.weekly_atr13`, as of the week before the fill.

## 2. Live record

`results/issued_calls.json`, all 51 rows, as of its `as_of`:
- Per filled call (state FILLED or EXITED): fill, card entry, card stop, band_low and zone.
- The three counts.
- Mean R and hybrid R by zone.
- Plain statement of how the record treats a fill at or below the stop. It is read from `scripts/call_metrics.py`
  (`stop0`) and the engine stop rule above.

## 3. Backtest (live swing config)

- `nq.lab` live config: Grade A, PIT membership, LIVE_DISCIPLINE, LIVE_EXIT, LIVE_STALENESS, demerger events,
  costs on.
- `R94.backtest` is called directly, mirroring `nq.lab.runs.replay`. The lab run ledger is not written.
- **Runs:**
  - **2019-24**: start 2019-01-01, the run of record. **Anchor:** 20.47% CAGR / 1.025 Sharpe (lab cache of `{}`),
    and RP-04 D4 after tax 18.28% (base branch). If either fails to reproduce, stop.
  - **Full run**: start 2017-01-01, the earliest start with a 44-week SMA on 2016-01 data. The lab's MIN_START is
    2019. The engine accepts an earlier start, and 2017–18 is labelled **warm-up-adjacent** in the report.
  - **Uncapped ledger** (`uncapped=True`, every Grade-A fill) over both windows, for counts and per-zone R. This is
    the analogue of the live call record. Secondary.
- **Classification.** For every ledger fill:
  - recover the order (lo, hi) from `P[t]["entry_win"]` (the window containing the entry day);
  - card entry from the close of the session before the window;
  - then card stop, zone, the three counts, and mean R / hybrid R per zone.
- **Guards.** Re-run each capped book with a pre-trade refusal hook (the engine's existing `pretrade_refusal`
  interface; the order stays live for later sessions of the window):
  - **G0**: no guard (anchor).
  - **G1**: refuse when open ≤ card stop.
  - **G2** (sensitivity only, not a proposal): refuse when open < card stop + 0.5 × weekly ATR13.
- **Report per guard:**
  - pre-tax CAGR, Sharpe, maxDD;
  - **after-tax CAGR**: RP-04's `trade_after_tax` (base branch: same_day, equity, surcharge 0, scale 2.0 = ₹20L),
    trades from ledger + position log, exactly as RP-04 D4;
  - the number of refused fills;
  - the ledger diff, limited to the refused fills and their knock-on substitutes.

## 4. Statements required

- Whether any fill at or below the stop has ever happened, live or in backtest.
- How the engine treats one today: it does not stop out instantly and does not exclude it. It re-derives the stop from
  the fill. To be confirmed by measurement.

## 5. Artifact checks (to be answered in the report)

1. **The card stop in backtest is reconstructed**, not printed. The cron's card entry uses the scan's last close. In
   backtest that is the signal-week close. A holiday Friday or a Saturday session could differ.
2. **The capped book is a single path.** Refusing one fill frees cash for another name, so the CAGR difference mixes
   the refused trade with substitutes. The uncapped per-zone R isolates the trade itself.
3. **Small n.** The capped 2019-24 book has 77 trades. Zone (iii) may be empty or very small, so mean R there is
   descriptive only.
4. **Live R for open calls** is marked at the last close, not closed.
5. **Cards before D5 printed the raw low as the stop.** For those, card stop = band_low, so a stop-below fill is
   impossible by construction. They are counted separately.

## 6. Replica

A fresh `blind-replica` gets this method only. It recomputes:
- the live three counts and per-zone mean R;
- the backtest zone counts on the 2019-24 capped run and the uncapped run;
- the G1 refused-fill count.

Agreement: counts exact; means within 5%.
