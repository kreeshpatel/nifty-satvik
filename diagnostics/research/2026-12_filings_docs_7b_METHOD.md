# Filings reader 7b: method (frozen before build and before the first run)

*Written 2026-12-24 for swing desk step 7b. The owner unblocked it on 2026-12-21 ("if it passes, unblock 7b (reading
filing documents) as report-only"). The check passed on 2026-12-22 (#318). The owner approved the plan on 2026-12-24,
covering the job, the dependency and the storage rule. Plan: lead-quant, 2026-12-22.*

*Class: ENGINE work (report tooling), at ladder step "build + shadow". It is not a trial: it spends no trial and opens
no sealed set. Standing counts at writing: screens 25, sealed opens 4, n_trials 3 (`diagnostics/research/n_trials.json`,
`diagnostics/research/label_screen_ledger.md`).*

This file is committed **before** the first run. The marks below are not revisited after any result is seen.

## What it is

7a labels the exchange's one-line announcements. 7a's METHOD file lists the gap this leaves as artifact 3: "one-line
text hides the event. 7b answers it." 7b opens the filing document itself (a PDF) for names we hold or have called. It
labels the PDF against **the same closed RED / AMBER list**, using 7a's own rules unchanged (`label_keywords`: the
NOISE strip, the negation guard and the closed list).

7b is **report-only**. It never changes a call, an exit, a stop, a size, the risk scan's level or the RED issue. It
writes `results/filings_docs.json` and `results/filings_docs_seen.json`, and nothing else.

## Source and matching

- **Feed.** One GET of `https://www.bseindia.com/data/xml/announcements.xml` per run. This feed passed the step-1
  marks on three days, and on 2026-12-22 it passed inside the 10:00–13:00 UTC window. Each item carries a BSE scrip
  code, a title, a description, a time and a link to the filing PDF.
- **Names.** The held and called names come from 7a's `watched_names()`: issued calls that are FILLED or WINDOW_OPEN,
  plus the ₹10L book's holdings.
- **Matching uses identifiers only, never a company name.** An NSE ticker is mapped to its ISIN through the NSE
  bhavcopy (UDiFF), and the ISIN is mapped to the BSE scrip code through the BSE bhavcopy (UDiFF). The map is kept in
  `results/filings_docs.json` with the date it was built. A name with no BSE scrip code is listed as
  "data-missing: no BSE id" and is not read.
- **Links.** Only an `https` link on a `bseindia.com` host is fetched. Any other link is skipped and counted.
  Redirects are followed by hand, at most 3 hops, and every hop must pass the same check (added before the first run).

## Caps (fixed)

| cap | value |
|---|---|
| PDFs downloaded per run | 15 |
| bytes per PDF | 5 MB. The download is streamed and stopped at the cap, and the document is marked unread |
| time per download | 20 s |
| time for the whole step | 3 min, counted from the start of the step, identifier files and feed included (the identifier files may use at most 60 s of it). The workflow step also has a hard 5-minute limit |
| pages read per PDF | first 10 |
| time per text extraction | 30 s, in a separate isolated process (`python -I`) |

A reply is accepted only if it starts with `%PDF`. A document read before, identified by the sha1 of its link, is not
read again. The PDFs are kept in memory only and are never written to disk or to the repo.

## What is stored (the owner's rule, 2026-12-24: links and labels only)

For each document the record keeps:
- the ticker and the BSE scrip code;
- the link and the time;
- the sha256 of the PDF bytes;
- the page and character counts;
- the **headline label**: 7a's rules run on the feed's own title and description;
- the **document label**: 7a's rules run on the PDF text;
- the rule that fired, and a status.

**No company text is stored: not the PDF text, not a snippet, not the headline.** The repository is public and the
filings are the companies' copyright. A test checks this.

A scanned PDF with no text, or a parse failure, reads **AMBER "document_unread"**. There is no model call. The
FILINGS_AI path stays off, 7b adds no call of its own, and 7a's $3 a month cap is untouched.

## Isolation from the engine (the owner's rule, 2026-12-24)

pypdf is installed **only in the 7b workflow step** (`.github/workflows/cron-filings-docs.yml`). It is not in
`pyproject.toml`, so the engine's base install, the golden masters and the main test job are unchanged. The
extraction tests that need pypdf skip where it is absent, and the 7b workflow runs them with pypdf installed before
each run. The risk scan's code and workflow do not reference 7b, and a test checks this.

## Schedule

A separate weekday job runs at **12:30 UTC (18:00 IST)**. That is inside the window where the download check passed,
after the market closes and before the 19:45 IST risk scan. A run that fails writes one data-missing line and exits 0
(fail-open).

## Measurement against 7a

For each document read, the record compares the **headline label** with the **document label**. The order is
OTHER < AMBER < RED; a headline the rules leave open counts as below OTHER, and so does a document the rules leave open
(recorded as OPEN; added before the first run, while writing the code). The counts are: raised, lowered,
unchanged, and unread. The owner checks every document RED by hand, and that check is logged.

## Pass marks (fixed now; verdict after 20 trading days of runs)

- **P1:** at least **90%** of matched documents are fetched and parsed.
  *Formula (added before the first run, after lead-quant's review of #320):* P1 = read ÷ (read + unread + skipped_link
  + left over at a cap). Each document is counted once across all days, by its link. A link already read on an earlier
  day is excluded, and a document left over at a cap is counted on the day it is finally read or found unread. The share
  of watched names that have a BSE id (`names.with_bse_id ÷ names.watched`) is reported beside P1, never folded into it.
  The link ids (sha1, no text) of documents left at a cap or skipped for a bad link are recorded each day
  (`not_read_ids`), so the once-per-document count is exact on any day.
- **P2:** false RED in at most **2%** of the documents read, as judged by the owner's hand-check of every RED. This is
  the same standard as 7a's M2.
- **P3:** the step's 3-minute limit is never hit.

**Kill result, written now.** If P1 is below 70%, or false RED is above 5%, 7b is switched off and 7a stands alone.

**Too few documents (owner, 2026-12-24).** If fewer than **60** documents have been read after 20 trading days, the
window is **extended** until 60 have been read. The marks are **never loosened**. Below 30 documents the result is
UNDERPOWERED, a first-class outcome, and is reported as such.

**What a pass does not allow.** No action on a trade. Exiting on information stays with IDEA-02, which gets its own
pre-registration in January. Showing 7b on the desk page and the owner brief is a separate, later PR.

## Ways the result could be an artifact of the method (checked at the verdict)

1. **Wrong company matched.** Mitigation: ISIN-only matching, plus a hand check of every match on day 1.
2. **The same filing counted twice.** Mitigation: links are deduplicated by sha1, and the PDF bytes are recorded by
   sha256.
3. **Boilerplate in the PDF body firing RED.** For example, the regulation a filing is made under, or a standard
   "no default" statement. Mitigation: 7a's NOISE strip and negation guard; P2 measures what gets through.
4. **Selection.** Only held and called names are read, so the result says nothing about other names.
5. **Time of day.** BSE may refuse GitHub's servers at other hours. The run is fixed at 12:30 UTC, and every refusal
   is counted.
