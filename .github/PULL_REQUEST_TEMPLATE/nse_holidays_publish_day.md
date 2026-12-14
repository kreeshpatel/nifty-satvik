<!--
Publish-day PR for the NSE trading-holiday list (owner decision 6, 2026-12-06).
Open with: https://github.com/kreeshpatel/nifty-satvik/compare/main...<branch>?template=nse_holidays_publish_day.md

Steps, about 10 minutes, on a machine that can reach www.nseindia.com:
  1. git checkout -b data/nse-holidays-<YEAR> origin/main
  2. python scripts/build_nse_holidays.py --emit --verify
       read the diff; every date must come from the NSE CM-segment holiday master.
  3. Paste the emitted <YEAR> dates into config.NSE_HOLIDAYS and set
       NSE_HOLIDAYS_COVERED_THROUGH = '<YEAR>-12-31'.
     Add any announced special session (Budget day, Muhurat) to
       nq/data/trading_calendar.py SPECIAL_SESSIONS.
  4. Check data/nse_no_bhavcopy_days.csv: every 'no_bhavcopy' row dated <YEAR> should now be a listed holiday.
     A row that is NOT on the list is a day the fail-safe closed that NSE says traded: list it below.
     Leave the rows in place: inside the covered window the trading calendar ignores them.
  5. python scripts/gen_depgraph.py
  6. python -m pytest -q        (full suite)
  7. Commit (never --no-verify) and open this PR. This is a live change: wait for the owner's word naming it.
-->

**Goal line.** Build track item 2 (EOD risk scan) and the live swing book's session arithmetic: loads the official
NSE <YEAR> trading-holiday list, so no fill, stop or buy window rests on the bhavcopy fail-safe for <YEAR>.

## Source

- NSE circular: <circular number and date>, <URL on nsearchives.nseindia.com>
- Holiday master fetch: `python scripts/build_nse_holidays.py --emit --verify` on <date>; output pasted below.

```
<paste the script's diff here>
```

## What changes

- `config.NSE_HOLIDAYS`: + <n> dates for <YEAR> (<n weekday> on weekdays).
- `config.NSE_HOLIDAYS_COVERED_THROUGH`: '<YEAR-1>-12-31' → '<YEAR>-12-31'.
- `SPECIAL_SESSIONS`: <none | dates added>.

## Fail-safe reconciliation (`data/nse_no_bhavcopy_days.csv`)

| date | fail-safe status | on the official list? |
|---|---|---|
| <date> | no_bhavcopy | yes / **NO** |

Any **NO** row was a real session the fail-safe treated as closed: actions withheld that day are listed here.

## Live change statement

This is a live change (it alters which days the live and paper books treat as sessions). Direction: it **adds**
listed holidays as non-sessions, and it **returns** any fail-safe-closed day that NSE says traded to a session. It
needs the owner's go-ahead naming it before merge.

## Checks

- [ ] `scripts/build_nse_holidays.py --verify`: each disputed date checked against bhavcopy
- [ ] `python scripts/gen_depgraph.py` run, `docs/DEPENDENCY_MAP.md` committed
- [ ] full suite green locally and on CI
- [ ] `forward/ROADMAP.md` and `forward/SESSION_LOG.md` updated

🤖 Generated with [Claude Code](https://claude.com/claude-code)
