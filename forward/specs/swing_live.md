# Live weekly-swing rule, written from the live code (owner decision 3, 2026-12-04)

**Authority.** The live code defines the rule; this document is written from it. Where the older prose specs
(REPRODUCE, `research/substrate/tv_review/RULES_SPEC_*.pdf`) disagree, **this document and the code win**. The
research engine is conformed later in an owner-approved PR. Every rule carries `file:line`. A rule found only in a
comment or a default is marked **[default]** or **[comment]**.

**Files.**
- `C` = `scripts/run_bhanushali_cron.py` (the weekly scan and its cards).
- `R` = `scripts/run_bhanushali_weekly_rank.py` (`prep_weekly_rank`, `grade_a_entries`, `backtest`, which the cron
  calls for the book and the cards).
- `S` = `scripts/run_bhanushali_sixstep.py` (risk and costs).

**Live configuration.**
- Exit: `LIVE_EXIT = P_EXIT` (`C:215`, `C:206-207`).
- Discipline: `LIVE_DISCIPLINE = dict(ext_cap=0.20, max_risk_pct=0.10, max_notional_pct=0.20)` (`C:91`).
- Guards: `LIVE_FILL_GUARD` (`C:99`), `LIVE_PREP = complete_weeks_only` (`C:125`), CA hold (`C:141`).
- Grade A only (`C:926`).
- `P2_EXIT` (`C:71`) is **not** live. It is the exit of the uncapped substrate export (`pipelines/report/export_all_trades.py:48-50`).

## 1. Prices
- **Vendor:** yfinance, `auto_adjust=True`, back-adjusted for splits, bonuses **and dividends** (`nq/data/ohlcv.py:5`).
  This is what the live scan reads today.
- The owner's standard for any *new* engine is split/bonus-adjusted and not dividend-adjusted (CLAUDE.md, 2026-12-04;
  `forward/FAULT_REGISTER.md` row 28). The live rule is unchanged until an owner-approved PR.
- Corporate actions: a split/bonus re-adjustment guard (`C:1124`, `C:1215`); a demerger B′ path (`R:161-224`); a CA
  hold on a ≥15% gap (`R:138-160`).

## 2. Weekly bars
- **Grouping:** ISO week, labelled by the stock's last session (`nq/data/weekly.py`, the same grouping used inside
  `prep_weekly_rank`).
- **Completeness:** only completed weeks produce a card (`R:538-549`, `complete_weeks_only`).

## 3. Signal (setup week k)
- 44-week SMA of the weekly close: `wsma = rolling(44).mean()` (`R:279`).
- **Slope:** `slope >= SLOPE_MIN` (0.03 over 13 weeks), `R:46`.
- **Quality green week:** `close > open`, range > 0, close in the upper half (`R:289`).
- **Touch:** `low <= wsma*(1+0.07)` and `close > wsma` (`R:290`; `TOUCH_BAND = 0.07`, `R:46`).
- **Relative strength:** `crs_dist = rs/SMA40(rs) - 1` (`R:297-298`; `CRS_LEN = 40`). It is the rank and part of the
  gate (`_rs_term`, `R:387`).
- **Signal:** `wsig = slope & qgreen & touch & close>wsma & rs_term & …`. Every other term is off live (`R:387-388`).

## 4. Order (entry window)
- **Window:** every session of week k+1 (`edays = weeks[k+1]`, `R:526-527`).
- **Band:** `lo` = the signal week's low (the stop array), `hi` = the signal week's high (`R:527`).
- **Card entry:** the signal-week close if it is inside the band, else the band midpoint. **Card stop:**
  `max(lo, entry*(1-0.10))` (`R:1247-1254`).

## 5. Grade A
- Top 5 by `crs_dist` among all windows starting in the same ISO week (`R:553-592`, `top_n=5` [default]).
- Ranking runs over **all** signals before membership (`filter_before_rank=False` [default], `R:560-571`).
- The cards keep only A (`C:926`).

## 6. Fill (each session of the window, in CRS order)
- **Fill price:** the session **open**, filled only if `lo < open < hi` (`R:1297`).
- **Stop guard:** an open at or below the card stop is not filled. The order stays live for later sessions
  (`R:1298-1302`).
- **Extension cap — per session, not per trade:** an open more than 20% above the signal-week SMA is skipped **for
  that session only**. `continue` keeps the order live, so a later session of the same window can fill
  (`R:1311-1317`).
- **Order:** candidates fill strongest-CRS first (`R:1236`, `R:1340-1346`).
- **Membership:** must hold at the fill (`R:1243-1244`).

## 7. Initial stop and size
- **Stop:** `max(lo, fill*(1-0.10))` (`R:1376-1379`).
- **Size:** risk 2% of equity per fill (`S:46`, `R:1349`), capped at 20% notional per name (`max_notional_pct`).
- **Costs:** per leg, brokerage + STT + ADV-tiered slippage (`S:52-56`).

## 8. Exits (config P, `C:206-207`; the scaled branch `R:1095-1152`)
- **Hard stop:** a **weekly close** at or below the stop queues a full exit (`R:1131-1132`). It fills at the **next
  session's open** (`R:874-876`).
- **Tranche 1, 40% at +2R:** a resting limit. It fills **at exactly entry + 2R**, intraweek, on the first session
  whose high reaches it (`R:1018-1044`; `tp1_r=2.0`, `tp1_frac=0.40`). The card shows +2R as the target (`C:58`).
- **Tranche 2:** `tp2_frac = 0.0`, so it is inert live (`C:206`).
- **Pattern tranche, 40% (blow-off):**
  - armed when MFE ≥ 2.5R, where MFE is the peak of week-end-session highs over initial risk (`R:1099-1100`);
  - fires on a week with a new weekly high that closes in its lower third (`< 0.34` of the range);
  - is queued for the next open (`R:1133-1136`; `pattern_frac=0.40`, `pattern_arm_r=2.5`).
- **Runner, 20%:** exits on a weekly close below the 44-week SMA (`runner_sma_buffer=0.0`), at the next open
  (`R:1137-1140`).
- **No time cap and no 52-week backstop:** the scaled branch `continue`s before the time-cap code (`R:1152`; card
  note `C:64-66`).
- **wk20 trail and the P2 blow-off full exit** are **not live** (`R:1218-1232` run only without `scaled_exit`).

## Resolution of the E1 spec ambiguities and the spec/engine disagreements

E1 rerun on the engine's own prices (`diagnostics/research/2026-12_independent_audit/clean_room_rerun/`, run 2) left 216
spec-ambiguity rows in four rules, and the three spec/engine disagreements of #270. Each resolves to the live code.

| rule (E1 id, rows run 1 / run 2) | prose spec / clean-room reading | live code = the rule |
|---|---|---|
| +2R tranche pricing (A19, 79 / 126) | sell at the next Monday open after a weekly close ≥ entry + 2R (REPRODUCE §3.6, RULES_SPEC §5) | **a resting limit at exactly entry + 2R, intraweek, on the first session whose high reaches it** (`R:1018-1044`). Live books 40% there (`tp1_frac=0.40`, `C:206`); the substrate's P2 variant books half |
| Extension cap (A15, 40 / 47) | skip the trade if the first in-range open is over the cap (RULES_SPEC §3) | **skip that session's open only; a later in-range open of the same window under the cap fills** (`R:1311-1317`, `continue` keeps the order live) |
| Blow-off and 20-week trail arming (A16, 28 / 40) | MFE from intraweek highs; "new high" above all daily highs since entry | **MFE = peak of week-END-session highs over initial risk** (`R:1099-1100` scaled, `R:1209-1210` P2). "New high" = the week's high ≥ the highest prior *weekly* high since entry (`pk_wh`, `R:1133-1134`, `R:1225`). Live (config P): the blow-off is a 40% tranche armed at 2.5R (`R:1133-1136`); **there is no wk20 trail live**. P2: blow-off full exit at 2.5R, wk20 at 2R (`R:1218-1232`) |
| 52-week backstop (A10b, 3 / 3) | first weekly close ≥ 364 days after the fill | **live has none** (`R:1152`). P2: the week counter rises at every week-end session **including the fill week** (`R:1083`), and the exit queues when it reaches 52 (`R:1233-1235`), one week earlier than the 364-day reading |
| Dividend adjustment (#270 disagreement) | prices not dividend-adjusted (RULES_SPEC §8) | **dividend-adjusted vendor prices** (`nq/data/ohlcv.py:5`). Owner standard for new engines is the opposite (CLAUDE.md; register row 28) |
| Extension-cap skip vs roll (#270 disagreement) | = A15 | = A15 |
| +2R half fill (#270 disagreement) | = A19 | = A19 |

**Universe (not a spec rule).** Run 2's remaining 20 engine-only trades are delisted names that the engine read from
`data/ohlcv_backfill.pkl` and the clean room did not (ISEC, THYROCARE, RELCAPITAL, ALLCARGO, …). The 43 rank-4/5
differences are inferred to have the same cause. The engine ledger's universe is `corrected_universe()` (pin plus backfill),
`pipelines/report/export_all_trades.py:39`.

Every row of the rerun's `mismatches.csv` tagged A19, A15, A16 or A10b resolves to the matching row above. The
engine is not changed here.
