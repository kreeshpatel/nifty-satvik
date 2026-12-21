# Filings reader 7a: method (frozen before build and before any replay)

*Written 2026-12-17, swing desk step 3 (owner request: "build steps 1 to 4 ... one PR each, report-only, no live
change"). Plan: lead-quant, 2026-12-17. Class: PRODUCT (report tooling), not a trial. It spends no trial and opens no
sealed set. Standing counts at writing: screens 25, sealed opens 4, n_trials 3 (`diagnostics/research/n_trials.json`,
`diagnostics/research/label_screen_ledger.md`).*

## What it is

Each weekday evening, the reader labels the exchange's one-line announcements for **held and called names** against a
closed list of thesis-breaking events. It is **report-only, phase A**. Its labels go to `results/filings_reader.json`
and appear in their own "Filings" section. They do **not** set the risk scan's level and do **not** open the RED
issue. Phase B, where they would, needs the owner's go-ahead after the marks below pass.

**Source.** The `an` member of the exchange's daily PR zip on the archive host. It carries the symbol, a category and
one line of text, with no filing link and no time of day. It is read by `scripts/eod_risk_scan.fetch_pr_feeds`. The
full reader that opens the filing document (7b) stays blocked on the step-1 source probe.

## The closed list

Keywords decide first. The kinds named here are the ones in `scripts/filings_reader.py`, and a test holds the two in
step.

**RED (thesis-breaking)**
- `auditor_resignation`
- `fraud_forensic` (fraud, forensic audit, siphoning, diversion of funds)
- `default_or_d_rating` (a missed payment, or a credit rating cut to D)
- `insolvency` (IBC or NCLT admission, CIRP)
- `regulator_order` (a SEBI or exchange order, penalty or debarment against the company or its promoters)
- `pledge_invoked`
- `trading_suspended`
- `tax_search` (an income-tax, GST or ED search, raid or survey)

**AMBER**
- `key_officer_resignation` (CEO, CFO, MD or whole-time director)
- `promoter_sale`
- `rating_cut` (a cut that is not to D)
- `material_litigation`

**OTHER.** Everything else. A fixed harmless-category list reads OTHER without a model call: trading window,
newspaper publication, AGM, record date, investor meets, ESOP allotments, compliance certificates and similar.

**Out of scope: a results miss.** The `an` line says only "results for the quarter ended ..." and carries no numbers.
It stays "no feed" until 7b.

## The model

- **Model.** `claude-haiku-5-5`; the design doc says "cheapest model".
- **When it runs.** Only for rows the keywords leave open, normally in **one batched call a day** (a day with more than 60 open rows uses more calls, up to the cap below). The output is held to a
  fixed JSON schema.
- **Off by default.** It runs only when `FILINGS_AI=on` and `ANTHROPIC_API_KEY` are both set, after owner approval.
- **Hard caps.** At most 5 calls a day and $3 a month, read from `results/filings_ai_cost.jsonl` before every call.
- **Fail-open.** With the model off, past the cap, on an error or on bad output, open rows read AMBER "not classified".
- **Dedupe.** `results/filings_seen.json` holds the row ids already labelled, so only new rows are labelled.

## Success marks (fixed now, before any replay)

**Sample.** Every `an` row for every name ever issued as a call, over the last 12 months, plus **at least 30**
thesis-breaking positives from the whole universe. The positives are found **without** these keywords, by random
category strata read by eye and by known events (SEBI orders, auditor resignations). Otherwise keyword recall is
inflated.

**Labels.** A fresh sub-agent labels the sample from the written definitions above before any classifier output
exists. The owner checks every RED label.

| mark | definition | pass |
|---|---|---|
| M1 recall | RED positives caught (keywords plus model, if on) | at least 27 of 30. Fewer than 30 positives found = **UNDERPOWERED**, not a pass |
| M2 false RED | rows labelled RED that are not RED, on held and called names | at most 2% of rows, and at most 1 a month in the replay |
| M3 the model earns its place | positives the model catches that keywords miss, with M2 still met | at least 2 more than keywords alone; otherwise keywords-only ships and the API costs nothing |
| M4 cost | replay spend; normal-day cap | replay at most $2; the cap is never hit on a normal day |

**Kill.** If the model's false RED is above 5%, or M1 fails with the model in, ship keywords-only.

**Before the replay.**
1. Probe how far back the archive host keeps PR zips (unknown).
2. Commit this file before any labelling. Done: this file.

**Look-ahead.** The model may already know how a historical filing turned out. Labels made on old rows must not become
IDEA-02 backtest signals without their own look-ahead check.

## Artifacts this design can produce, and how each is handled

1. **Keyword recall flattered by positives found with the same keywords.** Positives come from category strata and
   known events.
2. **Model hindsight on old rows.** The look-ahead note above; the replay measures labels only.
3. **One-line text hides the event.** Logged as a limit of the `an` source. 7b answers it.
4. **A late-published zip missed.** The reader reads the last 5 sessions of zips, and dedupe drops repeats.

## Added after first look (2026-12-17)

These changes were made after reading the reader's labels on hand-written test rows. None of them came from the
replay, which has not run yet. They are counted as a revision of the closed list before the replay. Marks M1 to M4
are unchanged.

1. **NOISE strip** (commit 30e4e70b). Before the rules run, the reader removes the names of SEBI regulations
   ("SEBI (LODR) Regulations, 2015", "Regulation 30") and the wording of order wins. The reason: every disclosure
   cites a SEBI regulation, and every order win contains "order", so both read as a SEBI order.
2. **Rule refinements** (from the lead-quant review of #313, defects 1 to 6):
   - `regulator_order` now also catches "Securities and Exchange Board of India" and adjudication orders. The bare
     "exchange ... suspension" alternative is gone, because exchange suspension is `trading_suspended`.
   - `default_or_d_rating`: a default category with no text, or with "Nil", stays open. The text has to state the
     default.
   - `auditor_resignation`: internal, cost and secretarial auditors do not count; an auditor not named as one of
     those counts as statutory.
   - `trading_suspended` also catches "suspends trading".
   - `insolvency`: only admission or initiation against the company. A bare "IBC" mention does not count, and nor
     does an acquisition through a resolution plan.
   - **Negation guard**: a negation word (no, not, nil, never, nor, without) in the 40 characters before the matched
     words leaves the row open ("no invocation of pledge", "not aware of any income tax search"). A hedge later in
     the row ("...; no material impact") does not, so it cannot hide a real event (second review, 2026-12-18). The
     window stops at the nearest ". ", ";", ":" or newline, and every match of every rule is checked; the row reads
     RED if any match is not negated (owner's check, 2026-12-21).
3. **Open rows are retried.** A row left "not classified" while the model is off is labelled once the model is
   turned on.
4. **Price.** The cost log uses Haiku 5.5 at $0.10 / $0.50 per million tokens, from the API reference table cached on
   2026-11-03 [assumed]. Check it on the pricing page before the owner turns the call on.
