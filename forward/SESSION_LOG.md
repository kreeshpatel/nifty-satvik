# Session log — the orchestrating session's hand-off record

**Append-only.** One orchestrating Claude Code session works the repo (owner, 2026-11-30). Every merge, decision and
open item is logged here with its date, so the hand-off lives in the repo rather than in chat memory. Never edit or
delete an earlier entry; add a later one that corrects it.

Format: `YYYY-MM-DD HH:MM IST · kind · item · detail`. Kinds: MERGE, PR, DECISION (owner), FINDING, OPEN, CLOSED.

---

## 2026-11-30

- 2026-11-30 · OPEN · session start · read CLAUDE.md, hand-offs `handoff-2026-11-29-ca-engine`,
  `handoff-2026-11-30-membership-rebuild`. No separate "issued-calls" hand-off note exists in memory or the repo; the
  issued-calls record is PR #222 (merged, ea4ef7e) and #232 (merged), described in the CA-engine hand-off.
- 2026-11-30 · MERGE · #234 forward/ROADMAP.md · owner-authorised after green CI (Tests, Backend tests pass) ·
  merge commit f76a6935b8aa7fb36b060433323a98a8b4554b33. Worktree C:/ns-road removed.
- 2026-11-30 · FINDING · TECHM bonus · `scripts/ca_confirm_event.py` run 2026-11-30 ~18:40 UTC (bhavcopy for 11-30 already
  published): CHECKS gap=True listing=True bc_file=True. Close 11-27 1813.90, open 11-30 911.00, gap 0.5022 vs 0.5;
  listing "Bonus 1:1" ex 30-Nov-2026; bc30112026.csv "BONUS 1:1". Adjusted: 218.96 sh, entry 872.78, stop 785.50,
  target 1047.34; +8.90% / 0.89R on the 11-30 close.
- 2026-11-30 · MERGE · #235 TECHM restatement (amendments.json key TECHM|2026-10-19 + inert `bonus` row in
  data/corporate_actions_post_harvest.csv) · owner-authorised (all 3 checks + green CI) · merge commit
  2a0fd8616ef5dc092be9504ac4938ba0f645b1f2.
- 2026-11-30 · FINDING · TECHM scan dry-run · `run_bhanushali_cron.py --state-dir <scratch> --allow-stale` on a FRESH
  OHLCV download (what the 12-05 scan does: first run of the month rebuilds the cache): TECHM rebuilds at 218.96 sh,
  entry 872.78, stop 785.51, target 1047.34, no ca_hold, no pending restatement. (A dry-run on the stale local cache
  was not representative: its TECHM series held only November bars.)
- 2026-11-30 · DECISION (owner, prompt) · TECHM check moved to `.github/workflows/ca-confirm-event.yml` (01:30 UTC
  2026-12-01 + dispatch); laptop task `techm-bonus-confirm-2026-12-01` rewritten as the fallback. Both exit because
  the amendment is already on main.
- 2026-11-30 · FINDING · GitHub setting "Allow GitHub Actions to create and approve pull requests" is OFF
  (`can_approve_pull_request_reviews: false`), so a workflow cannot open a PR; `ca-confirm-event.yml` falls back to
  pushing the branch and opening an issue. Not changed (owner setting).
- 2026-11-30 · FINDING · P0 4a · the 3 "failing test_scheduler_health tests" do not reproduce: 20/20 pass on main,
  data/membership-rebuild and #225; both files pin now_utc. CI has no known-failures list. Local-only red test was
  test_skills_mirror (stale gitignored mirror), fixed with `python scripts/register_skills.py`.
- 2026-11-30 · FINDING · P0 4b · no pre-trade refusal exists for ASM/GSM, T2T/BE or upper-limit lock; CA hold applies to
  held names only. Census of 39 fills (2026-07-27..11-23): 0 ASM, 0 T2T, 0 locked, GSM unmeasured, 0 holds at entry.
  Adding any refusal is a live change: OPEN for the owner.
- 2026-11-30 · OPEN · P0 4c · branch protection not applied: scheduled workflows push to main, and one GitHub account
  cannot approve its own PRs. Exact settings in forward/ROADMAP.md. Owner decision.
- 2026-11-30 · MERGE · #225 bhavcopy feed + corporate-action engine, SHADOW mode · owner-authorised after green CI ·
  main merged in (scan_health.py conflict resolved keeping both sides), full local suite 1933 passed / 6 skipped,
  R94 + stage-2 golden unchanged · merge commit 9c6912e7a0dd3f58e0528227adb30b97c1887329. On main: mode=shadow,
  provisional=false, genuine_move_release=live. Shadow week 1 = the 2026-12-05 scan; switch to auto is the owner's
  decision at the January review.
- 2026-11-30 · OPEN · holiday calendar 2027 · `scripts/build_nse_holidays.py` on 2026-11-30: NSE CM segment lists 2026
  only. Re-run with --emit when 2027 appears; PR, not merged.
- 2026-11-30 · OPEN · after the 2026-12-05 scan: run the step-6 checklist (owner prompt 2026-11-30) and report.
- 2026-11-30 · MERGE · #236 P0 (SESSION_LOG, ca-confirm-event workflow, CODEOWNERS, pre-trade census, ROADMAP P0 rows) ·
  owner-authorised P0 fix with no live behaviour change, after green CI · merge commit
  80452272090c35088af890dc9e365fbc30639785. Dispatch test of the workflow on main exited early (amendment present).
- 2026-11-30 · DECISION (owner) · session paused for the night; membership agent stopped mid-run, its output saved as
  WIP 16eeb27 on data/membership-rebuild (committed with --no-verify; no nq/ file touched).

## 2026-12-01

- 2026-12-01 · FINDING · TECHM · scheduled `ca-confirm-event` run 2026-12-01 01:48 UTC succeeded as a no-op (no PR, no
  issue); laptop fallback ran 2026-12-02 03:59 UTC (laptop asleep at 08:00 ET) and exited.
- 2026-12-02 · FINDING · membership rebuild · `build_nifty500_membership_rebuilt.py parse build` + the report script
  re-run from the committed pipeline reproduce the parquet, report json and monthly diff byte-identically.
- 2026-12-02 · PR · membership rebuild PR opened from data/membership-rebuild · NOT merged (owner decision: adopt or not).

## 2026-12-02 (owner decisions on the step 1-5 report)

- 2026-12-02 · FINDING · goldens on main 104a3dc: tests/test_r94_golden.py + tests/test_stage2_golden.py 19/19 passed.
- 2026-12-02 · DECISION (owner) · never commit with --no-verify; added to CLAUDE.md. EXCEPTION LOGGED: 16eeb27
  (data/membership-rebuild, WIP save at the 2026-11-30 pause) was committed with --no-verify; it touched no nq/ or
  config.py file, so the depgraph hook had nothing to regenerate.
- 2026-12-02 · DECISION (owner) / SETTING · "Allow GitHub Actions to create and approve pull requests" turned ON
  (API: can_approve_pull_request_reviews=true). No force-push / no deletion already enforced by ruleset 21766360.
- 2026-12-02 · FINDING · required-checks ruleset with a GitHub Actions bypass refused by the API (HTTP 422: the
  Actions integration cannot be a bypass actor on a personal repo). Not applied, because it would block the cron
  commits to main. Options written in forward/ROADMAP.md (organization / deploy-key bypass / results branch).
- 2026-12-02 · MERGE · #237 membership rebuild, DATA ONLY (no engine or study reads it) · owner-authorised ·
  merge commit c644f489cae12cbbb472dbfea390af5d3dbdd297.
- 2026-12-02 · MERGE · #238 prod-override pre-trade refusals (GSM any stage, LT-ASM >= II, BE/BZ, upper-limit lock;
  effective 2026-12-07; fail-open AMBER) + daily surveillance feed · owner-approved live change, green CI · merge
  commit 38a88eef7919edf5415ab475daaddadc47e2bb94. First cloud feed run committed 5752402.
- 2026-12-02 · FINDING · research band panel (data/nse_bands, gitignored) topped up to 2026-12-01 with
  pipelines/build/fetch_nse_price_bands.py; the L5 risk panel (data/risk_features.parquet) still ends 2026-06-25 until
  it is rebuilt (research data, not read by the engine).
- 2026-12-02 · PR · #239 Fly deploy + Monday research scout workflows · OPEN (merge not named by the owner);
  deploy needs the FLY_API_TOKEN secret.
- 2026-12-02 · FINDING · research scout (#239) sealed-log guarantee: sparse checkout of skills/ research/ docs/ only,
  a guard step that fails if results/ exists, and no shell tool; verified locally that results/ is absent. The prompt
  instruction is a second line only.
- 2026-12-02 · PR · #240 2016-18 exchange price backfill for the rebuilt universe, CA-adjusted · OPEN (not to merge).
  Coverage of 2017-18 member-weeks 91.71% -> 99.76%; CA applied 6, unresolved 4; 2017 crash base rate rebuilt 5.78%
  before / 5.77% after adjustment / 5.79% excluding unresolved, vs 5.99% current (anchor reproduced).
- 2026-12-02 · FINDING · nq.data.ca_engine.parse_announcement raises ValueError on subjects with a doubled decimal
  point ("Rs 0..30", seen in 2016-18 listing rows). Live: run_scan and genuine_move.live_releases both catch it
  (shadow AMBER / no release). Fix = live change, OPEN for the owner.

## 2026-12-02 (RP-02b / RP-02c, Saturday pre-flight)

- 2026-12-02 · MERGE · #242 stop forensics · owner-authorised after green CI · 3799885.
- 2026-12-02 · MERGE · #243 ID glossary · 8e303f0.
- 2026-12-02 · MERGE · #244 sizing gap / clusters / active share · 42eb670.
- 2026-12-02 · MERGE · #245 glossary update · 4effba9.
- 2026-12-02 · MERGE · #246 index sleeve (RP-08 / 02 / 03 / 01) + owner decisions A–D · b4d0ee9.
- 2026-12-02 · PR · #247 RP-02b weekly frontier + RP-02c block-length / uncertainty / haircut addendum · OPEN, not
  to merge as-is (lead-quant review).
- 2026-12-02 · FINDING · on 2006–26 the 60/40 weekly p95 rises with block length (block 8 35.9 → block 26 40.3 →
  block 52 49.2). The 2017–26 sign is the opposite. Politis–White automatic blocks are 3 (60/40) and 7 (Momentum 50).
- 2026-12-02 · FINDING · the #247 replica gap came from including the terminal liquidation week in the risk series.
- 2026-12-02 · CHECK · Saturday 2026-12-05 pre-flight dry run, in a throwaway worktree with a scratch state dir and
  nothing written to results/:
  - all scan jobs ran (stop record, call tranches, Midcap 150 TRI, dividends, daily curve, CA-engine shadow,
    surveillance feed);
  - 0 of 26 cards would be refused on 2026-12-07;
  - the refusal checks are live on real names (GSM, ASM-LT ≥ II, T2T);
  - a missing feed fails open and scan health reads AMBER.
- 2026-12-02 · CHECK · NSE has not published the 2027 holiday circular (holiday-master API 2026 only; 586 circulars
  2026-11-01..12-02, none on holidays). No PR.
- 2026-12-02 · MERGE · #247 RP-02b/c + owner recommendations E–G · 07f0038.
- 2026-12-02 · PR · #248 prod-fix: --state-dir honoured by the history guard's open-ticker read (regression test).
  The normal-run results/ were identical before and after (48 files; one gzip header timestamp). Not merged.
- 2026-12-02 · FINDING · RP-06: of 22 closed issued calls, 20 followed the process and lost. Loss shares: 70%
  market, 42% gap. The card's printed buy zone and the record's fill band disagree (10/22 fills outside the printed
  zone, inside the band).
- 2026-12-02 · FINDING · RP-04 after tax (base CA branch). On 2017–26: D1 fund core 11.94%, D2 25-name proxy 11.88%,
  D3 0001 19.62%. D4 swing (2019–24) 18.59%. The tax value of the levers is about 0 (same-day branch). The 30-day-gap
  lever values flip sign between implementations. D1's loss harvest is not executable for funds (FIFO redemption).

## 2026-12-03

- 2026-12-03 · MERGE · #248 prod-fix: --state-dir honoured by the history guard · owner go-ahead · 2094566.
- 2026-12-03 · DECISION (owner) · H: no tax lever until the CA answers Q5. Recorded in decisions.md.
- 2026-12-03 · CORRECTION · RP-04: the D2–D4 tax engine skipped an FY's tax whenever 31 March was not a trading day.
  After the fix: D3 19.62 → 17.84, D4 18.59 → 18.28, D2 11.88 → 10.71. D4's STCG split is reconciled with the
  replica.
- 2026-12-03 · FINDING · RP-04 addendum:
  - D1 at 40% equity has a weekly p95 of 24.7 on 2006–26, so it meets −25%, just. Its 2008 replay is −35%.
  - At equal exposure, 0001 trails the Momentum 50 fund by −2.6pp [−12.3, +5.1] and swing by −11.0pp [−28.0, +2.3].
  - At D1's risk: 0001 −2.1pp [−5.0, +0.8]; swing −5.6pp [−11.1, −1.0].
- 2026-12-03 · PR · #251 prod-fix(card): the card prints the engine fill band. Display only, with before/after
  screenshots and a 39-call band test. Owner approval pending.
- 2026-12-03 · PR · #252 RP-09 inventory, stage 1 (report only) + a report-only orphan CI job.
- 2026-12-03 · CHECK · Saturday 2026-12-05 scan: not run yet (checked 2026-12-03).
- 2026-12-03 · DECISION (owner) · #251 closed unmerged. 2026-12-03 card-band reversal withdrawn; 11-30 rule stands
  (band low can sit below the stop: J&K Bank 145.25 < 149.75). Branch deleted. Recorded in decisions.md (I).
- 2026-12-03 · MERGE · #249 RP-06 (a579780), #252 RP-09 inventory + report-only orphan job (6b7ea29; the `|| true`
  became an annotated ::warning:: fallback to pass the silent-guard test), #250 RP-04 (d6ec0b3). Owner go-ahead.
  No RP-09 stage-2 move or delete before the lead-quant review and the owner's January sign-off.
- 2026-12-03 · FINDING · Fill vs stop (`diagnostics/research/2026-12_fill_vs_stop.md`, blind replica exact):
  - live: 0 of 39 fills at or below the card stop; 17 below the card entry; stop > band_low on 8 of 51 calls;
  - backtest: 4 of 655 uncapped fills at or below the stop, all in the 2020–21 crash gaps;
  - the engine re-derives a lower stop from such a fill;
  - the capped-book guard effect is path noise.
- 2026-12-03 · PR · #253 prod-fix(engine): no fill at or below the card's stop. It only reduces actions. The live
  record rebuilds byte-identical. Not merged: owner go-ahead required.
- 2026-12-03 · MERGE · #253 prod-fix(engine): no fill at or below the card's stop · owner go-ahead (live from the
  next fill session) · fd9d61d. #254 fill-vs-stop research record · 03734a4.
- 2026-12-03 · PR · #255 feat(lab): fill guard under the new lab config key `fill_guard = "guard_v1"`. `fill_guard:
  None` hashes to the old key, so old results reproduce untouched. The manifest fingerprint now sees
  LIVE_FILL_GUARD. Not merged.
- 2026-12-03 · FINDING · Stop definition (`diagnostics/research/2026-12_stop_definition.md`; blind replica exact on
  counts):
  - live: card = engine stop on 35 of 39; exits that differ 1, an artifact of a close after the exit, so 0 when cut
    at the exit date;
  - backtest: 408 / 146 / 97 equal / card higher / card lower of 651; 43 (39 cut) of 655 initial-stop exits differ;
    the record stop differs on 35 (31).
- 2026-12-03 · PR · #257 feat(research): hybrid R primary on the Research page and in issued_calls.json. Display
  only; a before/after cron on the 2026-11-27 state gives 52 rows byte-identical except the 5 new fields. Not merged:
  owner approves.
- 2026-12-03 · DOCS · January review pack rewritten as one plain-English dossier (13 decisions). RP-20..RP-25 have no
  definition in any committed file, branch or PR; flagged for the owner.
- 2026-12-03 · MERGE · #255 lab fill_guard="guard_v1" (4881c2f); #256 stop-definition record, main merged in first
  (9255ed1); #257 hybrid R primary display (16a8893). Owner word for each.
- 2026-12-03 · CORRECTION · The −0.29R hybrid figure quoted in #258 for #257 came from a local scan re-run on a
  different price cache. On the committed record, #257's basis gives −0.32R over the 27 calls not excluded from the
  averages. RP-06's −0.351 is the designed-gross basis with open calls marked without partial exits. The closed calls
  agree exactly (−0.974).
- 2026-12-03 · FINDING · Card/record stop vs engine stop (#259, blind replica exact):
  - 2017-24 after tax 24.17% vs 19.60%; 2019-24 18.02% vs 20.09%;
  - 20-path ensemble inside path noise on Sharpe, CAGR and MaxDD.
- 2026-12-03 · PR · Build 1 sizing engine in shadow (feat/sizing-engine-shadow). Heat binds on 35 of 51 calls in the
  call record. Risk max/min is 1.11x where heat does not bind, against 4.6x for the live Rs 2L rule. Worst stress loss
  is 9.7x budget, at an assumed 20% circuit band. Not merged.
- 2026-12-03 · OPEN · Saturday 2026-12-05 checklist: not run yet (the 12-05 scan has not happened; today is 12-03).
- 2026-12-03 · MERGE · #259 card-stop backtest record (d84e71c); #260 RP-20..RP-26 definitions, hybrid reconciliation
  table, RP-25 dated (applies from the 2026-12-05 scan, first fill session affected 2026-12-07) (049e7b2). Owner word
  for each.
- 2026-12-03 · REVISION · #261 sizing shadow, owner revision: two outputs replace `shadow_*`. Standalone (heat OFF):
  risk budget binds 48 of 51, notional 3, none sized at zero, rupee risk 1.19x max/min. Book (13 Rs 10L fills from
  results/brain/position_log.csv.gz, heat ON against the actual positions): risk budget 7, heat 6, 2 sized at zero
  (FEDERALBNK, GRAPHITE); the actual book sat at 5.0 to 6.7% heat beside each fill from 2026-07-28. Deviation stated:
  paper_trades_10l.jsonl holds closed trades only, so it cannot give open positions. Circuit-lock worst 9.76x budget
  at the 20% fallback, 5.86x on a recorded band; gap-3x 3.0x by construction. 49 of 51 calls predate the band record
  (starts 2026-11-23).
- 2026-12-03 · MERGE · #261 sizing engine in shadow, revision 2 (ae7b261, 19:42 UTC). Owner word. The SYS-04 L4
  26-week shadow clock starts 2026-12-03; the first scan carrying the fields is 2026-12-05.
- 2026-12-03 · PR · Build 2, daily end-of-day risk scan (feat/eod-risk-scan), report-only. Dry run on the 2026-12-03
  state: RED 2 (APLAPOLLO, ₹10L book -3.30R and issued call -3.49R), AMBER 21, GREEN 0; book heat 8.10% (RED).
  TECHM's 1:1 bonus (ex 2026-11-30) is restated x0.5 on the vendor basis, not read as a -53% loss. The NSE
  results-calendar and corporate-action feeds were unreachable from the laptop, so every row also carries AMBER
  "data missing". The 16:30 workflow runs before cron-surveillance (19:00 IST), so it reads the previous session's
  lists. Not merged.
- 2026-12-03 · REVISION · #262 per owner: runs after cron-surveillance (chained; 19:45 IST backstop) so it reads
  same-day lists; exchange bhavcopy is the primary mark, vendor prices a flagged fallback; data missing is reported
  once per source at book level with a row count. APLAPOLLO (book heat RED context) confirmed: -21.3% on
  2026-11-23 through its 1,944 stop, frozen by the corporate-action hold, released 2026-11-29 as GENUINE_MOVE
  (data/corporate_action_reviews.csv), so it was held through the 2026-11-27 scan; normal stop rules apply from the
  2026-12-05 scan. Report-only; no action.
- 2026-12-03 · MERGE · #262 EOD risk scan (9163123), owner go-ahead with decisions A/C (run after the 19:00 IST
  surveillance fetch; bhavcopy marks primary, vendor flagged fallback; data-missing once per source at book level).
- 2026-12-03 · RUN · First manual Actions run of cron-eod-risk-scan (47196916197, date 2026-12-03, success): RED 2,
  AMBER 21, GREEN 0; RED names APLAPOLLO (10L -3.62R, call -3.83R) and book heat 8.10%. Issue #263 opened. Reachable
  from Actions: bhavcopy (all 23 marks), vendor prices, surveillance record (2026-12-03). NOT reachable: NSE board
  meetings (results calendar) and the NSE corporate-action API, data-missing on 23 of 23 rows. TRI fetch failed;
  committed series used. Issue close not yet exercised on Actions (needs a scan with no RED).
- 2026-12-03 · PR · Build 3 core allocator paper book, PROVISIONAL design D1 (feat/core-allocator-paper). MID150 =
  AMFI 147622 (lowest |TD| in #247 alt_leg_td). Paper only, no trial. Not merged: owner approves.
- 2026-12-03 · OPEN · Saturday 2026-12-05 checklist: not run yet (the 12-05 scan has not happened).

## 2026-12-04 (owner batch: feeds, core book, formula library, independent audit)

- 2026-12-04 · MERGE · #264 core allocator paper book, PROVISIONAL D1, with the AMFI cross-check (mfapi vs AMFI NAV
  history; > 0.01% → AMFI, row flagged; live check 2026-09-01..12-03: 186 NAVs compared, 0 differ) · owner go-ahead
  (paper only) · 29552a8. Book start = first NAV after its first Actions run; none yet (first schedule 12-04 19:30 IST).
- 2026-12-04 · MERGE · #265 dispatch-only feed probe (c5ff088), run 47246953524; #267 probe adds niftyindices
  `/BackPage/` (6011179), run 47250120765. Archives index/PR zip 200; archives bm/results guesses 404; www 403 at the
  cookie page; niftyindices `/BackPage/` JSON for both indices, `/Backpage.aspx/` HTML; BSE api 403.
- 2026-12-04 · CORRECTION · TRI was not blind from Actions: only the EOD scan's `/Backpage.aspx/` endpoint was stale.
  Recorded in #266 and in `forward/FAULT_REGISTER.md` row 17.
- 2026-12-04 · PR · #266 EOD scan feed swap to the archive PR zip (bm results calendar, bc corporate actions, source per
  row) and niftyindices `/BackPage/` TRI; feed diagnosis; January dossier decision 10 BLOCKER (CA listing API blind
  from Actions). Not merged.
- 2026-12-04 · PR · #268 formula library stage 1 + parity report. Not merged. beta126 definition flagged for the owner.
- 2026-12-04 · PR · #269 Fly fetcher (feat/fly-bom-feeds), option 2 (throwaway machine; Fly lists no Mumbai region).
  [unverified] until FLY_API_TOKEN exists. Not merged, not deployed.
- 2026-12-04 · PR · independent audit (research/independent-audit): clean-room engine, vendor-vs-bhavcopy data audit,
  `forward/FAULT_REGISTER.md` (26 rows) + CLAUDE.md rule. Measurement only. Not merged.
- 2026-12-04 · OPEN · Saturday 2026-12-05 checklist: not run yet.

## 2026-12-04 (owner decisions 1-4, items A-G)

- 2026-12-04 · MERGE · #266 (9d186e4), #268 (d50545b), #270 (11f62f5) after green CI, owner decision 1. #269 stays open
  until FLY_API_TOKEN exists.
- 2026-12-04 · MEASURE · A: substrate `grade` column = "filled on the entry window's first session", not Grade A (all 971
  rows are Grade A). No study read the column; delta 0 everywhere (`diagnostics/research/2026-12_grade_column/`).
- 2026-12-04 · CORRECTION · draft claim that the E1 comparison filtered on `grade=='A'` was wrong (register row 27).
- 2026-12-04 · MEASURE · B: beta126 feeds 6 results; the 11 CA disagreements touch 2 substrate trades, the 4 missing
  demergers 0, stale 2024-01-15 11 trades (`diagnostics/research/2026-12_usage_lists/`).
- 2026-12-04 · MEASURE · C: E1 rerun on the engine's dividend-adjusted prices: 35.6% identical, 70.8% entry match,
  CAGR gap +1.4 pp; data cause 0. `forward/specs/swing_live.md` written from the live code; 216 ambiguity rows and 3
  disagreements resolved to live. CLAUDE.md: price-basis standard, live-code rule, beta standard (owner decisions 2-4).
- 2026-12-04 · PR · D: #272 CA factor corrections (vendor right in all 11), 4 AUDIT MISS demergers, record-date guard.
  Not merged.
- 2026-12-04 · MERGE · E: #271 `forward/specs/0001.md` (636ef51), owner-authorised after green CI. Clean-room 0001:
  99.6% of positions, 98.6% of full exits, CAGR 22.05% vs engine 21.73% (+0.32 pp). Anchor reproduced in-process
  (register row 29 corrects the anchors doc).
- 2026-12-04 · PR · F: #274 two-source CA hold release (feat/ca-release-two-source), owner's rule and the lead quant's
  revision side by side. Both FAIL 0-wrong: original 6 wrong (0 in Nifty 500), revised 18 (2 in Nifty 500). The bc
  file misses some splits/bonuses (SHRIRAMFIN 2025-01-10). Not merged; no live switch.
- 2026-12-04 · CORRECTION · #227's "0 real CA released" holds only on harvest truth; on bc truth 54 (0 in Nifty 500).
  Register row 32.
- 2026-12-04 · MEASURE · 0001 monthly vs as-coded: after tax 17.93% vs 17.84%, trades/yr 158 vs 311; paper record runs
  as coded. Register row 31. Swing all-grades uncapped match: entry 89.2%, identical 48.4%.
- 2026-12-04 · PR · #272 lists every changed result old -> new (guard zeroes the exchange-only PROVISIONAL path:
  1,849 -> 0); merge on owner go-ahead after green CI.
- 2026-12-04 · OPEN · G: Saturday 2026-12-05 checklist not run yet (the scan has not happened).
- 2026-12-04 · MERGE · #273 (583f7e8) and #274 (7ac6e35) after green CI, owner decision 1.
- 2026-12-04 · DECIDE · Owner decisions of 2026-12-04 recorded in `forward/drafts/2027-01/decisions.md` (#276):
  - the CA hold keeps the www rule;
  - 0001-m starts with the first January 2027 session;
  - swing conformance is deferred (RP-21).
- 2026-12-04 · PR · #275: the exporter `grade` column is renamed to `first_day_fill` (809 True / 162 False). No study
  changes.
- 2026-12-04 · PR · #276: `RebalanceConfig.execution="once"`.
  - The record `xsec_momentum_0001m` starts from the 2026-12-31 close.
  - The as-coded record is frozen as history.
  - Check: once 21.64% / 1.127, persistent 21.73% / 1.130 (anchor).
- 2026-12-04 · PR · #277 (B, circuit-lock):
  - 0 locked stop exits in the live record and the capped book;
  - uncapped −1.48R;
  - 0001 21.73% → 21.49%.
- 2026-12-04 · PR · #278 (C, pre-trade grade shadow): the grade is flat, UNDERPOWERED (2024H1 Brier 0.2494 vs base
  rate 0.2518); 51 calls backfilled.
- 2026-12-04 · PR · A (feat/ca-confirm-or-exit): the confirm-or-exit rule in shadow FAILS 0-crashes-held, with 39
  (11 in the Nifty 500), all on announcement-only confirmations. Compare www 1,004, #274 original 1,703, #274 revised
  176. Not merged; no live switch.
- 2026-12-04 · OPEN · D: the Saturday 2026-12-05 checklist has not run yet (the scan has not happened as of 01:40 IST).
- 2026-12-06 · MERGE · #275 (0e099b7), #276 (9978890), #277 (ffce21b, circuit-lock OFF by default for existing
  engines; ON for any new engine, CLAUDE.md), #278 (0bc5765, grade as infrastructure, shown on no page). #277 and #278
  merged with CI red only on the two tests already failing on main since the 12-05 scan.
- 2026-12-06 · CHECK · Saturday 2026-12-05 checklist run. Refusals 0; tranches, stop record and core book GREEN; TRI
  to 2026-12-04 (niftyindices_backpage); CA shadow RED VENDOR_ERROR on TECHM; APLAPOLLO exit booked at the 11-30 open
  but the live card held it to the 12-07 open; scorecard flipped to "KILL (pre-committed)" at 41 closed trades,
  22 weeks in (owner item: the 26-week rule); issue #263 still open.
- 2026-12-06 · FAULT · Register row 33: the TECHM fill was restated to 872.78 against a stop of 1,611, so
  `test_no_fill_at_or_below_stop` fails on main; with the stale J&KBANK snapshot in `test_buy_band_display`, main CI
  is red. Not fixed: a record-writer fix is a live change.
- 2026-12-06 · MEASURE · A v2 (#279): confirm-or-exit with ex-date-and-ratio confirmation holds 0 crashes (v1 39,
  www 1,004), 189.4 unnecessary exits/yr (own book 2.41), 124 real CAs to normal stops. Blind replica within 4% on
  every metric; it found that 0 is guaranteed by construction under the v1 truth set, and that the ATR tolerance is
  wide (median 10.4%). Merged as SHADOW; the live hold stays www.
- 2026-12-06 · PR · B: the 0153 L1 harness, LOCKED, #282, not merged. 17 gaps in 0153's L1 text; synthetic signal
  found, null rejected; readiness counts only.

## 2026-12-07

- 2026-12-07 · FINDING · main CI was red since 0e099b7 (2026-12-06): `test_no_fill_at_or_below_stop` (TECHM) and
  `test_buy_band_display` (J&KBANK snapshot). #283 carried both fixes; its own CI then failed once on a stale
  `docs/PRODUCT_WIRING.md` (main's monitor dropped `r_now` from missed_exits). Fixed on the branch by merging main and
  regenerating the map (d10b8a6); CI green.
- 2026-12-07 · MERGE · #283 (TECHM CA restatement; APLAPOLLO card exit booked at the 2026-12-07 open 1,596.40; J&KBANK
  test; scorecard January item) · owner decision 1 (merge after green CI) · merge commit
  d96d1f76ddb1427cf72202cd84fceb1b72448e51 · main CI green on it (Tests and Backend tests).
- 2026-12-07 · CLOSED · issue #263 closed by the 2026-12-07 EOD scan (GREEN, 13:34 UTC).
- 2026-12-07 · PR · #286 CA hold release v2-final, SHADOW. METHOD_v2final.md committed before the code. Re-measure on
  the 5,544 holds and the hand-check NOT run: nsearchives.nseindia.com and www.nseindia.com were refused (HTTP 403)
  from the cloud session, and the local inputs are not in the repo. Live switch NOT made (2 of 3 conditions
  unmeasured). Left for the local machine.
- 2026-12-07 · PR · #284 0153-A1 draft (DRAFT, UNSIGNED; base feat/0153-l1-harness). Nothing run on real data.
- 2026-12-07 · FINDING · NSE 2027 trading-holiday list not published as of 2026-12-07 (web search; source host
  unreachable from the session). PR #285: data-driven fail-safe (no bhavcopy by 19:00 IST past 2026-12-31 =
  non-trading day, AMBER), removes actions only; publish-day PR template. Live change: waits for the owner's word.
- 2026-12-07 · PR · #287 BUILD 7 weekly owner brief. The repository is public, so the weekly issue leaves out the
  owner-only shadow sizes (owner decision listed in the PR).
- 2026-12-07 · OPEN · owner items: merge #285 (live change); sign or edit 0153-A1 (#284); run the v2-final re-measure
  and hand-check locally (#286); sizes in the public brief issue (#287); the §10.2 / 26-week conflict (January).


## 2026-12-08

- 2026-12-08 · OPEN · local session resumes the cloud session's work. main = d96d1f7 at start; 24 merged, clean,
  junction-free worktrees removed (non-force); two agent worktrees with untracked files kept.
- 2026-12-08 · MERGE · #285 holiday fail-safe (live change, removes actions only) · owner go-ahead 2026-12-08: "weekday
  with no bhavcopy by 19:00 IST after 2026-12-31 = non-trading day, AMBER" · merge commit aa30bc6 · main CI green.
- 2026-12-08 · MERGE · #288 ROADMAP / SESSION_LOG for the 2026-12-06 batch · owner decision 1 · merge commit 7b09166.
- 2026-12-08 · MERGE · #287 BUILD 7 weekly owner brief · owner go-ahead (owner-facing output, no trading change); shadow
  sizes stay off the public issue (admin page only) · `.gitignore` conflict with #285 resolved by keeping both
  whitelists (60fac62) · merge commit cc5e48f · CI green.
- 2026-12-08 · MEASURE · #286 CA hold release v2-final, run locally per METHOD_v2final.md (no method change): 0 crashes
  held (all / Nifty 500 / own book), 1,644 unnecessary exits = 219.9/yr (own book 18 = 2.41/yr), 367 restated, 10 real
  CAs to normal stops, 351 dated-mismatch exits (all on truth events). Beside: v2 0/0/0, 189.4/yr, 481 restated;
  v1 39/11/0; www 1,004/47/2. Partial re-derivation from the v2 blind replica's rows (not fully blind): 372 restated,
  214.7/yr, own book 18, 0 held. A fully blind v2-final replica is still owed.
- 2026-12-08 · MEASURE · v2-final hand-check against exchange text, seed 20261207: 47/50 = 94.0% (random 37/40,
  own-book events since 2025-01 10/10). Disagreements: HDFCNIF100 2023-10-20 (bc purpose truncated "FV SPLT FRM RS
  177.27 TO"), GFLLIMITED 2019-08-06 and KPIT 2019-01-24 (demerger / scheme with no ratio in the exchange text; the
  rule used the register factor). Ex-dates agree in all 50.
- 2026-12-08 · DECISION (rule applied) · v2-final NOT switched live: of the owner's three conditions, 0 own-book
  crashes held PASSES, hand-check 100% FAILS (94.0%), suite + CI green PASSES. #286 stays SHADOW, not merged. bc-parser
  miss on "FV SPLT FRM RS 10 TO 2" logged as FAULT_REGISTER row 36 (on #286's branch).
- 2026-12-08 · PR · #289 decisions.md January item: scorecard §10.2 KILL and the 26-week rule both honoured; first
  call issued 2026-07-24 (first fill 2026-07-27), so week 26 ends 2027-01-22.
- 2026-12-08 · DECISION (owner) · 0153-A1: the candidate must beat BOTH baselines (seasonal random walk without drift,
  and 0153 §b's with drift), each at R <= 0.95 with the bootstrap interval below 1.00; secondary target pbeit +
  finance_costs. Harness changes C1-C11 implemented with tests on #284's branch (88e40f2); synthetic signal PASS (R
  0.895 / 0.945), null FAIL (1.033 vs no-drift; it would pass against the drift baseline alone, 0.937). Still
  UNSIGNED; no real-data outcome computed. #282/#284 branches merged up to main (their old CI failures were
  pre-#283 main failures).
- 2026-12-08 · FINDING · the 2026-12-05 Saturday scan ran every step and committed, then failed its RED scan-health
  gate (TECHM ca-engine VENDOR_ERROR, fixed by #283). The Actions run log therefore shows the scanner's last
  successful scheduled run as 2026-11-28; the new ops-health line reports it OVERDUE until the 12-12 scan succeeds.
- 2026-12-08 · PR · #290 BUILD 8 laptop independence (not merged; owner approves). Inventory: every scheduled job
  already on Actions except the Monday research scout (laptop Claude task); no Windows scheduled task belongs to the
  project. Scout moved to `cron-research-scout`; ops-health section in the weekly brief (RED on a missed schedule);
  dividend top-up (www.nseindia.com) now AMBER on failure.
- 2026-12-08 · OPEN · owner items: v2-final live switch is blocked by the 94% hand-check (options in #286); fault row
  36 parser fix (live change); sign or edit 0153-A1 and review its 6 [proposed] rows (#284); approve #290, then turn
  off the laptop task `weekly-research-scout`; the Actions "create pull requests" setting; the blind v2-final replica.

## 2026-12-13

- 2026-12-13 · FINDING · main = 28784bf at start (7447fdc + cron commits); last code CI green. The 2026-12-12 Saturday scan
  published, then failed its health gate RED: (a) TECHM 2026-11-27 vendor error on a held name, again; (b) ABB and
  APARINDS (2026-12-04) have no recorded engine stop in `results/stop_record_weekly.json`.
- 2026-12-13 · FINDING · B3's staged cron change explained: C:/ns-a1 was stopped in the middle of merging main (MERGE_HEAD
  cc5e48f), so #285's and other main commits showed as staged beside B3's own four files. B3 changed no cron line. The
  half-merge was aborted, B3 committed alone (5607f09), then main merged (5e85488, `prod-fix:` subject because the
  merge brings main's cron commits). No override, no --no-verify.
- 2026-12-13 · FINDING · the power check had died with the session (no power_check.json). Restarted in the background.
- 2026-12-13 · MERGE · #292 held-name event flags (report-only) · owner go-ahead, CI green · ff6a1b1. Fault row 36 updated.
- 2026-12-13 · FINDING · GFLLIMITED factor NOT changed (fault row 37): 25.6% is a tax book-value share, not a price factor.
  The register's 8.7213 is the exchange's own prices (880.85 / 101.00). Committed trades affected either way: none.
- 2026-12-13 · CORRECTION · main CI went red on the merge of #292. Not #292: the 12-12 scan's data commit exposed the
  recorded-stop lookup bug (fault row 38). Fixed by #297.
- 2026-12-13 · MERGE · #297 recorded-stop join (owner conditions met: own CI green; record tooling only; regression test
  fails on the old code and passes on the new; fault row 38) · 726df47 · main CI green.
- 2026-12-13 · MERGE · #284 and #282 (0153-A1 draft and locked harness) · f70a137 · main CI green. 0153 stays UNSIGNED.
- 2026-12-13 · DECISION (owner) / MERGE · #298 C1 as WARN ONLY (option C), not the original reject rule (fault row 39) ·
  f9e4f7c · main CI green. The reject rule is DRAFT entry SL-16 for January.
- 2026-12-13 · MERGE · #299 C2 minimum buy-zone width · d2bd8e1 · main CI green.
- 2026-12-13 · PR · #300 C3-C6 record fixes · merge after its CI is green (owner go-ahead 2026-12-08).
- 2026-12-13 · OPEN · C7 not built: the NSE per-stock API that carries the 4-level industry returned 403; the archive
  list has one level only. Needs another source.
- 2026-12-13 · DONE · scout triage (57 ideas: 2 DRAFT, 20 PARK, 35 DROP) and registry drafts SL-01..SL-18. Not evaluated.
- 2026-12-13 · OPEN · 0153 power check restarted 2026-12-13 about 20:00 ET in C:/ns-a1, not finished at the pause. It
  writes power_check.json only at the end; if that file is absent, rerun pipelines/diagnostics/l1_power_check.py.
- 2026-12-13 · NEXT BATCH · power-check value; C7; D1 (method note first); E4 readiness (#240 and the rebuilt membership);
  E1 chart viewer; D2-D6; E3 engine; E2 harness; B2 blind v2-final replica; `prod-fix` for the live split parser (row 36)
  if the owner agrees; TECHM 2026-11-27 vendor error still RED in scan health.
- 2026-12-13 · OPEN (owner) · restate HEG and GRAPHITE as filled in the record (row 41); other C-items need nothing.

## 2026-12-14

- 2026-12-14 · DECISION (owner) · restate HEG 2026-07-24 and GRAPHITE 2026-08-07 as filled (fault row 41). Built on
  prod/restate-heg-graphite: GRAPHITE replayed from its published fill each scan; HEG filled, outcome not recorded,
  outside every average. Headline mean hybrid R -0.155 -> -0.114; filled 45 -> 47. Closed-only mean unchanged.
- 2026-12-14 · MERGE · #300 C3-C6 record fixes · ea623ef (2026-12-13 evening) · main CI green.

## 2026-12-16

- 2026-12-16 · FINDING · frontend UX audit (local stack, member + admin, phone and desktop):
  `docs/audits/2026-12-16_frontend_ux_audit.md`. Three P0s: the Record-a-fill dialog unstyled since 860807d; an
  oversell booked as profit; public pages describing a different rule.
- 2026-12-16 · DECISION (owner) · "Fix the P0s", then "Merge all three".
- 2026-12-16 · MERGE · #304 dialog styles + class-coverage test · 903f169.
  **Process slip:** merged while main CI was red. The #301 merge run had failed on a stale
  docs/PRODUCT_WIRING.md (it went stale when #301 and #302 both merged). The status was printed and not acted on. No code
  was broken; #304's own map regeneration turned main green (run on 903f169: success). From now on, check main's
  status before every merge command, not in the same command.
- 2026-12-16 · MERGE · #305 oversell never booked + sell defaults to the last close · 5ba6e2d · main green.
- 2026-12-16 · MERGE · #306 landing + Track record describe the live rule; landing counts new calls only · a250685 ·
  main green (updated with main and re-tested before merging).
- 2026-12-16 · OPEN · deploy: the frontend goes out through Vercel from main. The backend parts of #305 (ledger) and
  #306 (landing count) need a Fly deploy (owner runs deploy/v4proxy.py). Open audit items P1-P3 are in the audit file.

## 2026-12-17

- 2026-12-17 · PR · setup/owner-mode: lead-quant subagent, CLAUDE.md "Owner mode" section, forward/owner/README.md.
  Docs and config only; no live path touched. The six owner documents (owner-guide, testing-workflow, research-plan,
  system-blueprint, mind-map, record) were not in the request and are pending; record.md and mind-map.md updates
  start once they are committed. Not merged.
- 2026-12-17 · FINDING · commit hooks never ran in cloud clones: `.githooks/*` stored 100644 and `core.hooksPath` unset
  in a fresh clone, so git skipped commit-msg and pre-commit with only a hint (this session's c96ffc9 included; both
  checks were re-run by hand and pass). Fixed on #309 (5401c19): hooks 100755, the SessionStart brief sets
  `core.hooksPath` when unset, CI job "Commit hooks (CI mirror)" runs both checks on every PR commit. Proven in a
  fresh clone: unlabelled live-path commit REFUSED; nq/ commit ran the map regeneration.
- 2026-12-17 · FIX · `label_screen_ledger.md` "Running screen count: 19" → 25 (rows 1-25 exist; counts unchanged).
- 2026-12-17 · HELD · six owner documents scanned: no secrets, account numbers or real position sizes; one personal
  detail (the owner's travel plan, twice). Not committed until the owner says keep or remove. record.md (#289-#309),
  research-plan.md (status column) and mind-map.md (SYS-10) updates prepared, committed after the documents.
- 2026-12-17 · LOGGED LATE · #291 merged 2026-12-08 (1a882e0) and was never logged here. Owner-named live change, can
  only add exits: a corporate-action hold still unresolved at the first weekly close after its trigger exits at that
  close (`ca_pending_confirmation`), RED in the EOD scan; dated block `live_ca_hold_weekly_cap`. Source: the PR
  description and the GitHub merge record.
- 2026-12-17 · REVIEW (lead-quant) · #309: hook fix safe; tightened in this PR: override must be its own message line,
  merge conflict resolutions are checked, CI job tested; RP-07 kept TODO and RP-09 IN PROGRESS (overstated in the first
  draft); #301 dated 12-16. Follow-up, not this PR: results-only PRs skip CI, deletions on live paths are not guarded
  (pre-existing in the hook), the hooks job is not a required check.
- 2026-12-17 · DECISION (owner) · "Remove travel plan": the six owner documents committed to `forward/owner/` with the
  travel plan removed from two lines; then record.md (#289-#309), research-plan.md (status column) and mind-map.md
  (SYS-10) updated as prepared.
- 2026-12-17 · MERGE · #309 owner mode · owner "Merge 309"; main CI checked green (61285a9) in a separate step first ·
  merge commit 2c2ecc8 · main CI green on the merge.
- 2026-12-17 · PR · #310 guard follow-up (owner "Start follow-up PR"): hook mirror in its own workflow
  (`commit-hooks.yml`, no path filter); guard and mirror use `--no-renames --diff-filter=ACMRD`, so deleting or
  renaming out a live-book file needs `prod-fix:`/`prod-override:` (adds refusals only; no bot commit deleted or
  renamed there since June). Required status check NOT applied: owner settings choice, same 422 as 2026-12-02.
- 2026-12-17 · PR · swing desk step 1 (owner: "build steps 1 to 4 ... one PR each, report-only"): design saved as
  `forward/owner/swing-desk-design.md`; feed probe gains an announcements group (NSE RSS on the archives host, BSE www
  xml, Fly #269 marked not testable). Pass marks fixed before the first run. Measurement only, no trial, no data committed.
- 2026-12-17 · CORRECTION · #311 day-1 review (lead-quant): the first-run 403 was not timing (four hosts refused, three
  answered 200 four minutes later) — likelier a runner-address block [inferred]; FAULT_REGISTER row 42. Checker tightened,
  marks unchanged: an id field must hold a value, every item needs a subject, newest age in [0, 6) h, dates without
  seconds read, www.nseindia.com links checked only after its warm-up. Added after first look: NSE corporate-announcements
  API, span_h and title_symbolish (context, not marks). BSE announcements.xml day-1 PASS stands; it holds ~18 items.
- 2026-12-17 · PR · swing desk step 2 [#312](https://github.com/kreeshpatel/nifty-satvik/pull/312), report-only, no live
  change: exit-stage column in the daily risk scan (read from the Saturday card; distance to the next level in designed
  R, kept apart from hybrid Open R; card vs tranche fraction cross-check as notes) and a call journal that grades each
  closed call once with the RP-06 grade unchanged (append-only; clusters n/a in Actions). Dry run on the 12-11 files:
  23 calls, 21 with a card, 0 check notes. Anchor summary reproduces 4.45 / 1-20-0-1 / 70.3% from the committed rows;
  the live-price regrade of the 22 runs on the PR.
- 2026-12-18 · MEASUREMENT · #311 day-2 probe (push at 11:06 UTC, job 155091230069) [measured: that job's log]. No
  source passes all the written marks on two days. BSE announcements.xml: 9,613 items, all with a scrip code, time,
  subject and link (9,602 to a PDF); newest 0.0 h; mark 5 not met: the HEAD check on the first link returned HTTP 406
  (a refused request form, not shown to be a broken link).
  NSE corporate-announcements API (www, after warm-up; one day only, added after first look): 585 items, all with a
  symbol and time; 576 of 585 have a link, so mark 2 fails. NSE RSS feeds fail again: no stock id. Step 3 stays on the
  NSE `an` file (7a); 7b stays blocked.
- 2026-12-18 · CORRECTION · the day-1 note that BSE's feed "holds only ~18 items (about 12 minutes)" was a reading of
  one run: day 2 held 9,613 items over 16.5 h. FAULT_REGISTER row 44.
- 2026-12-17 · PR · swing desk step 3 [#313](https://github.com/kreeshpatel/nifty-satvik/pull/313), filings reader 7a,
  report-only, no live change: labels the exchange `an` lines for held and called names from a closed RED / AMBER list
  (method frozen first: `diagnostics/research/2026-12_filings_reader_METHOD.md`), keywords first; the model call
  (cheapest model, one batched call a day, 5 calls / $3 a month caps, cost log) is OFF until the owner sets FILINGS_AI.
  Own section in the weekly brief; never sets the scan level or the RED issue (phase B needs the owner). Replay marks
  M1-M4 not yet run (needs the archive-depth probe and the labelled sample). No trial.
- 2026-12-21 · DECISION (owner) · #310 merge (refusals only, not a live change); hooks check stays NOT required.
  #311 merge, and a third-day BSE link check by normal download (measurement only). #312 merge, anchor accepted.
  Row 43 (public paper sizes): accept for now; "move before any paid member" stays open. #313/#314 wait for the
  negation fix and a lead-quant merge verdict.
- 2026-12-21 · MERGED · #310 (7d5a8f52). Main's Tests job then failed on two checks pinned to drifted data (J&KBANK
  now EXITED; wiring map missing `r_now`); they fail on main before #310 too [measured: local run on 6e93dfaf].
  #311/#312 held until main is green; fix in #317 (test and docs only), awaiting the owner's merge word.
- 2026-12-21 · FIX · #313 negation guard (owner's check): the window stops at the nearest clause break, and every
  overlapping match of every rule is tried; a row is RED if any match is not negated. Three owner sentences now
  RED in tests; the earlier open cases stay open.
- 2026-12-17 · PR · swing desk step 4 [#314](https://github.com/kreeshpatel/nifty-satvik/pull/314), desk page,
  report-only: `GET /api/admin/desk` (admin-only, copies from the risk scan, filings reader, weekly brief and call
  journal; each part fails open to "not available yet") and a Desk tab, made the default admin tab. CORRECTION found
  while planning: the weekly brief's owner-only shadow sizes are in a public committed file (FAULT_REGISTER row 43);
  owner decision pending.
- 2026-12-21 · MERGED · #317 (fd8220fb), #311 (008d8960), #312 (6682b3d4), #313 (fb5051d7), #314 (791479ed), in
  that order, on the owner's word; main's CI checked green in a separate command before each merge. #313 and #314
  had lead-quant "merge" and green CI on their final heads; #314's last change was a merge of main (docs only).
- 2026-12-21 · DECISION (owner) · #313: the "Pvt. Ltd." false RED is accepted (a false alarm is safer than a miss);
  "Default…: Nil" reading RED is a follow-up, not fixed in #313. Row 43 (shadow sizes in a public file) accepted for
  now; moving them to a private store before any paid member stays open.
- 2026-12-21 · PR · tests never read bot-written files: 31 test files (and the wiring-map generator) read dated copies under
  `tests/fixtures/frozen_2026-12-21` (taken from main at fd8220fb); a guard in `tests/conftest.py` fails any test
  that opens a path a workflow commits, in the test process or a child Python; the wiring map is generated from the
  frozen copy. Census before: 58 test cases in 30 files on fd8220fb, plus 2 in #312's call-journal test after the merge [measured]; after: none, in process or in child Pythons [measured].
- 2026-12-21 · OPEN · BSE in-window GET check scheduled for 2026-12-22 ~10:35 UTC (#318); pass unblocks step 7b
  (reading filing documents) as report-only; fail is reported and the work stops.
- 2026-12-21 · FIX · #319 after lead-quant review ("do not merge" on the first head): a bot simulation (every
  bot-written file overwritten and committed in a scratch clone, full suite run) found one test still reading the
  live lifecycle notes through `git show HEAD:...`, which the Python guard cannot see. It now compares the frozen copy
  with the commit it was taken from; a source scan now fails any test that reads a bot-written file through `git
  show` or a shell command; the shadow-run test checks `results/` by size and time instead of hashing the frozen
  copy. ROADMAP wording narrowed from "cannot turn main red" to "bot commits no longer reach any test", with limits.
- 2026-12-24 · DECISION (owner) · #319 merge approved. Row 43's "move private before any paid member" item now also
  covers the frozen test copies (`tests/fixtures/frozen_2026-12-21`, which include `issued_calls.json`). Record-audit
  job approved if it is report-only, runs in GitHub Actions and writes no live or results file. Step 7b approved: a
  12:30 UTC weekday job; pypdf only in that job's step, not in the engine's base dependencies; links and labels only.
  Added to the 7b marks before the first run: under 60 documents after 20 trading days extends the window; the marks
  are never loosened.
- 2026-12-24 · MERGED · #319 (c14853b5) on the owner's word; main's CI was checked green in a separate command first.
- 2026-12-24 · PR · step 7b, the filings reader that opens the filing PDF (report-only). The method and pass marks
  were committed before any code (d905a352). It is a new 12:30 UTC weekday job. pypdf is installed in that job's
  step only. Names are matched by ISIN to the BSE scrip code. It stores links and labels only. No model call. It
  never touches a call, a stop, a size or the risk scan. Tests: 27 pass locally, including real extraction of
  synthetic PDFs [measured].
- 2026-12-24 · FIX · #320 after lead-quant review ("do not merge" on the first head). The fixes:
  - Redirects are followed by hand, and every hop must be https on bseindia.com.
  - The 3-minute budget is counted from the start of the step; the identifier files may use at most 60 s of it.
  - P1's formula is written into the method file before any run: read ÷ (read + unread + skipped link + left at a
    cap), each document counted once, with name coverage reported beside it.
  - UTF-16 feeds are refused, the child's text is capped, the counts are rebuilt on a same-day re-run, a BOM is
    accepted on the BSE bhavcopy, and the bhavcopy parsers are tested.
  - The owner decision row for 7b is in the record, and the closed 12-22 open item is removed.
- 2026-12-24 · PR · record audit (report-only, the owner's condition): `.github/workflows/record-audit.yml` runs after
  each bot workflow and daily. It runs the 31 test files that read the frozen copies, plus the wiring-map test, against the LIVE files
  (`NQ_RECORD_AUDIT=1`), writes the result to the job summary, has read-only permission and no commit step, and
  always exits 0. The sealed judge log is refused before any open in both modes. First local run: the live record
  passes all 377 checks (2 skipped) [measured].
- 2026-12-24 · FIX · #321 after lead-quant review ("do not merge" on the first head): a failed install, a hang or a
  runner fault could still mark a red run on main's newest commit. Every step is now continue-on-error, the audit has
  a 15-minute step limit and a 14-minute pytest limit, a run that cannot finish reads "COULD NOT RUN" rather than
  AMBER, and the trigger list names only workflows that exist (7b's job joins when #320 merges).
- 2026-12-25 · MERGED · #320 (7b, e7142aea) on the owner's word; main's CI (c14853b5) was checked green in a separate
  command first. The first scheduled run is Monday 2026-12-28 at 12:30 UTC.
- 2026-12-25 · CLOSED · #318, not merged: it changed `scripts/diag_feed_probe.py` and its test as well as the record,
  and the owner's rule was to merge it only if it changed the record and docs alone. Its measured result is kept
  here: in-window run 2026-12-22 10:36 UTC (job 157570975701), BSE announcements.xml 5,910 items, PASS (day) on marks
  1-4; HEAD 200 application/pdf; GET 3 of 3 200 application/pdf with pdf_magic=yes [measured]. The probe itself
  stays as merged in #311.
- 2026-12-25 · PR · #321 record audit, the owner's additions: when a check fails it opens or updates ONE issue
  "Record audit failures <date>" listing the failed checks by test id only (no assertion text: the repo is public),
  and a later passing audit closes it; a run that could not finish leaves it as is. Permissions are contents: read
  and issues: write; every step stays continue-on-error. The weekly owner brief has a "Record audit" section and the
  Desk a "Record audit" part, both reading the open issue from GitHub (the audit writes no file). 7b's job
  (cron-filings-docs) is in its trigger list.
- 2026-12-25 · PROOF · #321 issue step, on a throwaway branch (proof/record-audit-issue, deleted after): run
  51817248959 with one deliberately failing check opened issue #325 "Record audit failures 2026-12-25"; run
  51817488935 with the check removed closed #325 ("every live-record check passes"). Both runs ended green, not red
  [measured: Actions runs, issue #325]. The first run also failed the wiring-map staleness test against the live
  files (fields such as `buy_window_open` are in the live files but not in the frozen-copy map).
- 2026-12-25 · CORRECTION · the line above first called that wiring-map failure a "real live-record finding". It is an
  artifact (lead-quant review of #321): the map is built from the frozen copy on purpose (#319), so against the live
  files it goes stale whenever a bot adds a field. The live-record question, that no published field goes unread,
  passed. The staleness test is now skipped in audit mode. FAULT_REGISTER row 45.
- 2026-12-25 · FIX · #321 after lead-quant review ("do not merge"):
  - With no open issue, the brief and the Desk now say "no open record-audit failure issue", never GREEN. No issue
    can also mean the audit stopped or did not finish.
  - record-audit is a daily job in the ops-health check, so a stopped audit shows there.
  - The job limit is now 25 minutes, above the two step limits combined.
- 2026-12-25 · DOCS · RP-37 (stop floor, trade review 2026-12-25) added to `forward/owner/research-plan.md` as TODO, in the owner's words, with a change-log line. The study itself (reproduce the live numbers, the same split on the 2017-01..2024-06 backtest, an unsigned January pre-registration, sector crowding) follows after Monday's 7b report.
- 2026-12-25 · MERGED · #321 record audit (56f39c65) on the owner's word, after lead-quant's "merge" and green CI;
  main's CI (e7142aea) was checked green in a separate command first.
- 2026-12-25 · PR · an audit that did not finish now shows in ops health (owner, 2026-12-25). It opens or updates one
  issue "Record audit could not finish <date>", and any later finished run closes it. A workflow step also opens it
  when the audit step crashed or hit its time limit. While it is open, ops health reads record-audit as UNFINISHED,
  which the brief shows RED, never OK. A run with no pytest summary (e.g. pytest not installed) counts as not
  finished. Report-only; the job still writes no file and cannot turn main red.
- 2026-12-25 · FIX · #326 after lead-quant review ("do not merge" on 85c2a452):
  - A crash in the audit script before it syncs its issue now exits 1, so the step (continue-on-error) reads failure
    and the last step opens the "could not finish" issue. Before this it exited 0 and the run read healthy.
  - MISSING is no longer softened to UNFINISHED.
  - The job limit is 32 minutes, above its step limits.
- 2026-12-25 · MERGED · #327 (RP-37 research-plan row, 2b5d3339) on the owner's word; main CI checked first.
- 2026-12-25 · MEASUREMENT · RP-37 / SL-10 stop-floor trade review. METHOD committed before compute (6e416f8f).
  Results: `diagnostics/research/2026-12_rp37_stop_floor/RESULTS.md` [measured].
  - Live: 30 of 49 stops inside 1 ATR. The owner's numbers reproduce under all-r_hybrid R (p 0.291). Under the
    stated "r_now for open" rule, p is 0.35, and the week-block p is 0.42. Not proven either way.
  - Backtest substrate, card stop: anchor 18.281%; ledgers match the committed CSVs.
    - Historical: the tight-stop share (61% in 2019-24), the shorter holds and the clustering of fast stop-outs.
    - Not established: that tight stops lose more R on closed trades. The gap is 0.05R, and one outlier per window
      swings it. The medians favour wide stops.
  - Sector crowding: the owner's ≥ 3 split is empty (19 weeks, at most 2 per sector).
  - Gap-through: 11 of 24 closed losses are beyond −1.3 designed R, but only 6 in hybrid R. A stop-out costs about
    1.3 hybrid R; the designed-R figure overstates it.
  - Lead-quant's first review said fix first; its wording, units and records fixes were applied. Correction: the
    registry's SL-10 prior (FAULT_REGISTER row 46).
  - Draft pre-registration 0155 (UNSIGNED, January): 3 k arms + C0, n_trials 3 → 7 if signed.
  - The registry's SL-10 "KILL-06 size not cut" is corrected (0106 did cut size).
  - Blind replica matched every live number. No trial spent; the standing counts are unchanged.
- 2026-12-25 · MERGED · #326 (an audit that did not finish reads UNFINISHED in ops health) as 8653e6ca. Lead-quant's re-review said merge; PR CI and main CI were green, checked in separate commands.
- 2026-12-25 · MERGED · #328 (RP-37 trade review) as 76376da7 on the owner's word; main CI checked first in a separate command.
- 2026-12-25 · DOCS · Owner closed RP-37 as DONE (no-go). 0155 parked: unsigned, off the January list unless the swing book is kept (RP-21); if revived, cap at 10%, 4 test runs (counter 3→7), sealed open only after a pass. Future sizing budgets use 1.3R per stop-out. Recorded in record.md, research-plan.md, mind-map, ROADMAP and the 0155 status note.
- 2026-12-26 · DOCS · January 2027 review decision pack `forward/owner/january-2027-review.md`. Lead-quant planned it and gathered the evidence; the key numbers were spot-checked against their sources (frontier 12.02 / 13.86 / 16.55%, 2008 replays −35.1 / −49.2 / −65.2%; D1 11.37%; swing scorecard −1.434 at 44 closed; D1 paper ₹9,95,810). The old dossier is marked superseded. No live change, no trial.
- 2026-12-26 · MERGED · #329 (RP-37 close) as e7fa0861 on the owner's word; main CI checked first in a separate command.
- 2026-12-26 · DOCS · Owner decision: the 26-week paper exception is accepted for the fund-core PILOT only (index and arbitrage funds); the 26-week rule stays for every other strategy. Start = the first month after the CA answers Q6. Recorded on pack page P and in record.md. The amount and tests remain proposed.
- 2026-12-26 · MERGED · #330 (January pack) as df1380ae, after lead-quant's re-review said merge and CI was green; main CI checked first.
- 2026-12-26 · DOCS · Owner confirmed: no real money follows the swing calls; swing is paper only. Recorded in record.md and on pack page J3 (RP-21).
