# Feed diagnosis: what the scans can reach from GitHub Actions (2026-12-03)

**Goal line.** This is Build track item 2 (EOD risk scan), and it feeds item 3 (core book) and the corporate-action
decision in January. A report-only scan is worth something only if its inputs can be reached from where it runs.

**Method.** The evidence comes from two Actions runs on 2026-12-03:
- the first `cron-eod-risk-scan` run, 47196916197;
- `diag-feed-probe`, run 47246953524, which made one request per URL at ≤ 1 per second, stopped a host at its first
  403, and recorded only the status, the content-type and a structural note.

The 2026-11-29 `ca-reachability` probe, run 46295790015, is used for comparison. Laptop checks are labelled as such.

## Feed table

| feed | consumers | host | runs today | reachable from Actions 2026-12-03 | current fallback |
|---|---|---|---|---|---|
| Exchange bhavcopy (sec_bhavdata_full / cm zip) | EOD marks (primary), CA engine gap signal (a), GENUINE_MOVE, surveillance bands | nsearchives.nseindia.com | Actions | **y** (23/23 marks) [measured] | vendor yfinance close, flagged |
| PR zip: bc (record / ex-dates), bm (board meetings) | CA engine source (b2); **after this PR** the EOD results calendar and CA events | nsearchives.nseindia.com | Actions | **y** (members an, bc, bh, bm, …) [measured] | www APIs below |
| NSE corporate-actions listing API | CA engine source (b1), GENUINE_MOVE release, dividends feed, EOD CA events (before this PR) | www.nseindia.com | Actions (weekly, EOD) | **n**: HTTP 403 at the cookie page [measured]; 200 on 11-29 [measured] | bc file (CA engine). GENUINE_MOVE: none, fails safe (holds stay). Dividends: file left as is |
| NSE board-meetings API | EOD results calendar (before this PR), earnings harvest | www.nseindia.com | Actions | **n** (host 403) [measured] | **after this PR: PR-zip bm file** |
| NSE GSM/ASM APIs + sec_list band file | surveillance record | www + nsearchives | Actions (19:00 IST) | record reached, list dated 2026-12-03 [measured] | record marked stale |
| niftyindices TRI | weekly TRI top-up (`/BackPage/`), EOD excess vs Midcap 150 (`/Backpage.aspx/` before this PR), issued-call TRI columns, daily curve | www.niftyindices.com | Actions | **`/BackPage/`: y** (JSON, Momentum 50 and Midcap 150; probe run 47250120765) [measured]; **`/Backpage.aspx/`: n** (HTML) [measured] | committed TRI CSVs. **This PR moves the EOD scan to `/BackPage/`** |
| Daily index-close file | none yet (TRI candidate) | nsearchives.nseindia.com | — | y, but **no total-return column** [measured] | — |
| BSE corporate actions / results / board meetings | none yet (route (ii)) | api.bseindia.com | — | **n**: HTTP 403 [measured] | — |
| Vendor OHLCV (yfinance) | weekly scan prices (all signals), EOD fallback, CA engine signal (c) | query*.finance.yahoo.com | Actions | y [measured, EOD run] | none for the weekly scan |
| AMFI NAVs (api.mfapi.in; AMFI history report) | core book, 60/40 benchmark | api.mfapi.in, portal.amfiindia.com | Actions | mfapi y on 11-27 (60/40 ledger) [inferred]; AMFI not yet run on Actions | each is the other's fallback (#264) |

## What this means

- **Route (i), the archive host, covers two of the three blind feeds.** The results calendar comes from the PR zip's
  `bm` files and corporate actions from its `bc` files: the last 30 days of zips, 21 of 23 read on a laptop run
  for 2026-12-03, in 15 s [measured]. This PR swaps the EOD scan to them, keeps the www APIs only as a fallback, and
  records the source on every event and in `sources.feeds`.
- **Correction (same day): TRI was never blind from Actions.** The first probe tested only `/Backpage.aspx/`, the
  endpoint the EOD scan used, which returns HTML. The weekly scan's `/BackPage/` endpoint answers Actions with JSON
  (probe rerun 47250120765). It also topped up the Momentum 50 TRI on 2026-11-28. The EOD scan now uses it. The
  archive index-close file has no TRI column, and BSE does not publish Nifty TRI, so neither is needed or usable.
- **What is left for route (iii):** only the www.nseindia.com APIs. These are the CA listing (the CA engine's second
  source, GENUINE_MOVE release, dividends feed) and the board-meetings API (now only a fallback).
- **The CA engine (#225)** keeps signal (a), the bhavcopy gap, and signal (b2), the bc file, and (c), the vendor. It
  loses (b1), the listing API: the two-source ratio cross-check cannot fire. GENUINE_MOVE release needs (b1), so from
  Actions it releases nothing and holds stay: fail-safe, only ever adds a hold. A blocker line is added to the
  January dossier, decision 10.

## Artifact check

1. **One run is one day.** The www 403 could be transient: 11-29 returned 200. Not ruled out; the probe is
   dispatch-only and can be rerun.
2. **The probe's request shape differs from the code's.** For niftyindices, both the probe and the production flow
   (`fetch_benchmark_tri`, EOD run) failed the same way. For www, the probe stopped at the cookie page; the
   production calls failed silently on 12-03. Consistent, but the exact production status was not logged.
3. **bm is intimations only.** A postponement is a new intimation, and the old date stays in the window until it
   passes [assumed]. A meeting intimated more than 30 days ahead is missed until the window reaches it [assumed;
   results intimations are usually 1–3 weeks ahead].
