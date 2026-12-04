# E2 data audit: vendor (yfinance) close vs exchange bhavcopy close, live universe 2019 to 2026-06

**Goal line.** This is Build track item 1 (data platform) and the owner's independent audit, item E2. Every backtest
and the weekly scan read vendor prices. This audit measures how often the vendor disagrees with the exchange, and
why. It is measurement only: nothing is changed.

## Method (before results)

- **Script:** `pipelines/diagnostics/audit_vendor_vs_bhavcopy_2026_12.py`. Its docstring holds the exact formulas and
  classes.
- **Exchange data:** `data/bhavcopy.parquet` (gitignored, rebuilt 2026-12-03 by `nq.data.bhavcopy.backfill`; series
  EQ/BE/BZ; raw closes).
- **Vendor data:** `data/ohlcv.pkl` Close (yfinance, back-adjusted for splits, bonuses and dividends).
- **Universe:** the 710 names in the point-in-time Nifty 500 membership at any time from 2019. All 710 have exchange
  rows.
- **Window:** 2019-01-01..2026-06-29, the vendor cache's last date. The owner asked for 2019-2026; the last five
  months are not covered because the vendor cache ends there.
- **Metric:** daily disagreement d = (V_t/V_{t-1}) / (C_t/C_{t-1}) − 1, measured on consecutive exchange sessions
  present in both sources. A day is flagged when |d| > 0.5%. The vendor's factor is F_v = 1/(1+d).
- **Samples:** (symbol, day) rows. Adjacent days are dependent. Only counts and lists are given, with no inference.
- **Output:** `summary.json` and `flags.csv` (symbol, date, d %, exchange gap, factors, class). No prices and no
  raw exchange data are committed.

## Results [measured, `summary.json`, `flags.csv`]

**Flagged days.** 4,796 flagged of 1,094,904 stock-days compared (0.44%).

| class | days | what it is |
|---|---|---|
| dividend_sized_unrecorded | 2,616 | 0 < d ≤ 5%: the vendor marked history down, as a dividend back-adjustment does. The repo has no complete 2019–26 dividend record to confirm them [assumed dividend] |
| vendor_stale_bar | 756 | the vendor repeated the previous session's close while the exchange moved. **Whole-market dates: 2025-03-18 (610 names) and 2024-01-15 (86)** |
| vendor_stale_reversal | 731 | the session after a stale bar |
| vendor_one_day_blip | 175 | the vendor printed a non-official close for one session, then returned to the exchange's level (clusters on 2025-05-02, 2025-05-05 and 2019-03-18) |
| vendor_blip_reversal | 175 | the session after a blip |
| standard_bonus / standard_split | 158 / 16 | a standard bonus or split matched by the exchange gap or the vendor factor |
| registered_ca | 14 | within 3 sessions of a CA in the repo's registers |
| **unexplained** | **155** (91 names) | everything else |

**Corporate actions where the vendor's adjustment and our factor disagree.** Of 174 standard-CA events, 11 disagree
(|F_v/F − 1| > 0.5%):
- **3 are false matches by our gap test on the 2020-03-23 crash day** (BRIGADE, HAL, ONGC). Each opened about 16%
  down, which matched a 1:5 bonus, but the vendor factor is about 1, so there was no corporate action. The CA engine's
  PROVISIONAL rule (gap within 3% of one standard ratio, used when no announcement source is reachable) would have
  proposed these [inferred from the rule]. This matters now, because the listing API is blind from Actions (#266).
- **3 are non-bonus events that the gap happened to match:**
  - SIEMENS 2025-04-07 (demerger, vendor 0.587);
  - IIFL 2019-05-30 (demerger, vendor 0.555);
  - PNBHOUSING 2023-04-05 (vendor 0.828; consistent with a rights issue [assumed]).
- **5 are ratio ambiguity or small offsets:**
  - CONCOR 2019-02-04, RITES 2019-08-08 and SONATSOFTW 2022-09-08: the gap is nearer one ratio and the vendor uses
    another;
  - HERITGFOOD 2023-01-20 (1.4% off);
  - BORORENEW 2020-03-06 (0.6% off).

**Unexplained (155 days).**
- **25 are above 30%.** They have two causes:
  - **real bonuses whose ratio is missing from the engine's standard list**, with the vendor matching the exchange
    gap: 1:3 (0.75), 3:2 (0.4), 5:1 (NYKAA), 10:1 (VSTIND), 7:1 (EASEMYTRIP), 2:5 (MSUMI);
  - **4 vendor adjustments one session early**: CGCL, GPIL and MOTILALOFS on 2024-01-01, and TRENT on 2026-01-01.
    On each, the vendor moved by the split or bonus factor while the exchange was flat.
- **116 are between 5% and 30%**, and 110 of these are positive (the vendor marked history down). That is consistent
  with dividends above 5% and demergers or rights issues [inferred]. VEDL (7 days, 6–10%) is the clearest case.
- **14 are at or below 5%** with a negative sign.

## Artifact check

1. **Missing dividend history.** "Dividend-sized" is a sign-and-size class, not a match to a record. Not ruled
   out; it is labelled [assumed]. A dividend file would turn it into explained or unexplained.
2. **Classes added after the first look** (rule 5):
   - the vendor-factor route for standard CAs;
   - stale bars;
   - one-day blips.
   Each is stated in the script docstring with its trigger. They move days *out* of "unexplained" into named vendor
   defects; none moves a day into "agrees".
3. **Gap-matching is itself a method.** The 2020-03-23 false matches show it can call a crash a bonus. These rows
   are reported as disagreements, not hidden.
4. **Same-day double events** (a bonus and a dividend on one ex-date) would show as a small factor offset, for
   example HERITGFOOD's 1.4%. Not separated.

## What this says about the backtests [inferred]

- The vendor's stale and blip days are real price errors in the series every backtest reads. They touch at most
  1,837 stock-days (0.17%), clustered on four dates.
- A one-session-early split adjustment (4 cases) shifts a weekly bar only if it crosses a week boundary.
- Whether any of these days changed a trade is for E1's trade-by-trade comparison, which runs on bhavcopy prices.
