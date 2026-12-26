# nifty-satvik — Record

*Append-only log of decisions, merged work and open items. Newest at the top of each section. Companions: `claude/mind-map.md` (structure) and `claude/research-plan.md` (living, evidence-graded to-do plan, tasks RP-xx).*
*Standing counts: screens 25 · sealed opens 4 · n_trials 3. Research freeze to 2027-01-01.*

## How the two chats use this
- **Prompting chat:** after each Claude Code report, add merged PRs to the ledger, decisions to the decision log, and update open items.
- **Brainstorm chat:** new ideas go to the mind map's parking lot; research-backed tasks go to `claude/research-plan.md`; an idea moves to "Open items" only when it becomes a prompt.
- Claude Code itself keeps `forward/SESSION_LOG.md`, `forward/ROADMAP.md` and `forward/ID_GLOSSARY.md` (mirror of the ids it needs) in the repo; this record mirrors the owner-level view.

## Open items
| Due | Item | Owner |
|---|---|---|
| owner | Step 7b (read filing documents, report-only): merged #320. Verdict after 20 trading days of runs (under 60 documents extends the window); first-run BSE report due Monday 2026-12-28 | Kreesh |
| follow-up | Filings reader: "Default…: Nil" reads RED (the negation sits after the colon, which ends the window). Fix in its own PR | Claude Code |
| before any paid member | Move the weekly brief's shadow sizes (`owner_lines`) out of the public repo into a private store (fault row 43, accepted for now 2026-12-21). Same PR (owner 2026-12-24): `tests/fixtures/frozen_2026-12-21` holds full copies of results files, `issued_calls.json` included, so scrub or regenerate those copies too, or the sizes stay public in a second place | Claude Code / Kreesh |
| when needed | Refresh the frozen test copies (`tests/fixtures/frozen_<date>`) in a reviewed PR; until then tests and the wiring map see the 2026-12-21 snapshot | Claude Code |
| open | Record vs engine gaps made visible by the exit-stage column (#312): HEG has no Saturday card; GRAPHITE's issued call (fill 08-10) and the engine's card (lot bought 07-27) are different lots. Pre-existing (fault row 41) | Claude Code |
| follow-up | Journal price basis: grade dividend-affected calls on unadjusted opens, or keep the note (#312 marks them) | Claude Code |
| owner | Filings reader (#313): approve the model spend (repository variable FILINGS_AI=on; caps 5 calls a day, $3 a month) and a one-off replay of up to $2; approve the closed RED/AMBER list; phase B (filings RED sets the scan RED and opens the issue) only after marks M1-M2 pass | Kreesh |
| open | RP-05 is IN PROGRESS here (SYS-04 L4 shadow clock) while the mind map SYS-04 node still reads missing / parked: reconcile at the next mind-map pass | Claude Code |
| owner | Required checks on main: choose organisation / deploy key / results branch (ROADMAP "Branch-protection settings"); then the commit-hook check can be made required | Kreesh |
| open | Scan-health issues #293 (TECHM vendor error), #294 / #295 (ABB, APARINDS no recorded stop); RED risk flags #303 | Claude Code |
| owner | Fly deploy for the backend parts of #305 and #306 (deploy/v4proxy.py) until FLY_API_TOKEN is added | Kreesh |
| open | #286 v2-final stays SHADOW (hand-check 94%); fault row 36 split-parser prod-fix if the owner agrees; fully blind v2-final replica owed | Claude Code / Kreesh |
| open | 0153 L1 power check unfinished; C7 needs a 4-level industry source; frontend audit P1-P3 items | Claude Code |
| 2026-12-05 | (dry run passed 12-02) Saturday scan checklist: stop record, tranches, six R mismatches + 17 pre-archive, dividends, TRI, daily curve, CA shadow line, APLAPOLLO exit + hold-week cost, recomputed headline, live buy bands; first live run of pre-trade refusals | Claude Code |
| next | Merge #285 (calendar fail-safe + late-bhavcopy rerun), #284 (0153-A1 draft: verdict baseline = 0153 §b drift version), #288, #287; v2-final re-measure + hand-check as a GitHub Actions research job (cloud session cannot reach nsearchives), then live switch only if conditions met; move owner-only shadow fields out of the public repo; BUILD 8: Actions research runner | Claude Code |
| owner | FLY_API_TOKEN: unblocks #239 and a one-off test of whether NSE answers from Fly sin (Fly has no Mumbai region) | Kreesh |
| 2026-12-05+ | Saturday post-scan checklist (first live refusals, tranches, CA shadow line, TRI/daily curve) | Claude Code |
| in progress | #240 2016–18 leaver price backfill, CA-adjusted; 2017 crash base rate 3 ways | Claude Code |
| in progress | #239 workflows (scout sparse checkout, Fly deploy workflow) | Claude Code |
| decide (January) | Drawdown budget (RP-26); equity leg (lead-quant view: 50/50 Momentum 50 + Midcap 150); round pre-registered equity share; 2008 replay accepted as stated loss | Kreesh |
| owner | FLY_API_TOKEN then merge word for #239 (CI green) | Kreesh |
| when NSE publishes | 2027 holiday calendar PR | Claude Code |
| owner | SEBI lawyer · CA questions (incl. RP-40) · FLY_API_TOKEN secret | Kreesh |
| 2027-01 | January review: answer the pack `forward/owner/january-2027-review.md` (J1–J14, PILOT step P, owner-only items) | Kreesh |

| at the RP-21 review | RP-37 / SL-10: draft 0155 is revived only if the swing book is kept (RP-21). If revived: cap at 10%, 4 test runs (counter 3→7), sealed open only after a pass. Otherwise it stays an unsigned draft | Kreesh |

## Decision log
| Date | Decision |
|---|---|
| 2026-12-26 | Swing is paper only: no real money follows the swing calls (owner). The ₹10L swing book is a paper book; ADR-0020's "at PILOT, capital unchanged" is a stage label, not money. Recorded on the pack's RP-21 page (J3) |
| 2026-12-26 | Merge #329. Fund-core PILOT: the 26-week paper exception is accepted for the fund core ONLY (index and arbitrage funds, no in-house strategy); the 26-week rule stays for every other strategy. Start date = the first month after the CA answers Q6 (arbitrage fund taxation). Amount, weights and tests still to approve in January (pack page P). #330 merges only after lead-quant re-reviews the post-fix version and CI is green |
| 2026-12-26 | Build the January review decision pack (docs only, lead-quant planned): one page per decision with recommendation, evidence ids, yes/no and the exact reply words; PILOT step and owner-only items listed |
| 2026-12-25 | RP-37 closed, DONE (no-go). Merge #328. 0155 stays an UNSIGNED draft and is **not** on the January signing list unless the swing book is kept at the review (RP-21). If revived: cap the stop at 10% (not skip), 4 test runs (counter 3→7), open sealed data only if it passes. Result: tight stops cause faster stop-outs but no proven extra loss (within-week p 0.42; 2017-24 closed-trade gap 0.05R); realised cost per stop-out about 1.3R hybrid, so use **1.3R** for future sizing budgets; no sector crowding above 2 names per week |
| 2026-12-25 | #321 merged. Yes to lead-quant's follow-up: an audit that did not finish shows RED/AMBER in ops health, never as a healthy run (report-only, lead-quant review, merge when CI is green). The owner deletes proof/record-audit-issue. After the first 7b run, report in 3 lines whether the BSE price file answered and how many held names got a BSE id. Then the trade-review task (stop floor, RP-37) |
| 2026-12-25 | Merge #327 and #326 (the latter once lead-quant says merge and CI is green). RP-37 trade review as lead-quant measurement plus an unsigned January pre-registration, under the research freeze, with the owner's definitions written into the method before any run |
| 2026-12-25 | #320 (7b) merged. #321 before merge: one "Record audit failures <date>" issue opened on a failed check and closed by a passing audit (issues: write, contents: read, cannot turn main red), shown in the weekly brief and on the Desk, 7b's job added to its triggers, proved with a deliberately failing check on a test branch. #318 merged only if record and docs only, else closed with a pointer to #311. After the first 7b run, report whether the BSE price file answered from GitHub |
| 2026-12-24 | Step 7b approved, report-only: a new 12:30 UTC weekday job; pypdf only in that job's step, not in the engine's base install, goldens unchanged; links and labels only, no company text. Under 60 documents after 20 trading days extends the window; the marks are never loosened. #319 merged; record audit approved if report-only, in Actions, and writing no live or results file |
| 2026-12-17 | Owner: "Remove travel plan", then "Merge 309": #309 merged 2c2ecc8 after main's CI was checked green in a separate step; main CI green on the merge. Owner: "Start follow-up PR": hook mirror moved to its own workflow so results-only PRs are checked; the live-book guard now refuses unlabelled deletions and renames out of the live paths (adds refusals only). Making the check required is an owner settings choice (organisation / deploy key / results branch, ROADMAP) |
| 2026-12-17 | Owner mode set up (#309, open): lead-quant subagent plans every owner request and reviews every result; owner documents moved into the repo at `forward/owner/` and maintained by Claude Code from now on; CLAUDE.md "Owner mode" section. Commit hooks found never running in cloud clones (stored non-executable, `core.hooksPath` unset): fixed in #309 (executable, set by the SessionStart hook, CI mirror on every PR). Stale "Running screen count: 19" in the screen ledger corrected to 25 (rows 1-25 exist; counts unchanged) |
| 2026-12-17 | Swing desk step 2 opened as #312 (report-only, no live change): the daily risk scan shows each call's exit stage, read from the Saturday card, with the distance to the next level in designed R; a call journal grades every closed call once with the RP-06 grade. Peer clusters are not available in Actions, so the cluster share reads n/a. The full regrade of the 22 anchor calls runs from Actions on the PR |
| 2026-12-17 | Swing desk step 3 opened as #313 (report-only, no live change): a filings reader labels the exchange's one-line announcements for held and called names from a closed RED / AMBER list. Keywords first; the AI call is built but OFF until you approve the spend. Its labels stay in their own section and never raise the scan's RED or the GitHub issue |
| 2026-12-16 | Frontend UX audit (`docs/audits/2026-12-16_frontend_ux_audit.md`), three P0s. Owner: "Fix the P0s", then "Merge all three": #304 903f169 (Record-a-fill dialog styled again + class-coverage test), #305 5ba6e2d (an oversell is never booked as profit; sells default to the last close), #306 a250685 (landing and Track record describe the live rule; weekly count = new calls only); #307 1dee561 log; #308 61285a9 unblocks the Vercel build (stale useMemo deps from #305); #301 784988b registry drafts and scout triage. PROCESS SLIP: #304 merged while main CI was red (stale docs/PRODUCT_WIRING.md after #301 and #302 both merged); no code broken, #304 turned main green. Rule from now on: check main's CI status before every merge command, never in the same command. Backend parts of #305/#306 need a Fly deploy (owner) |
| 2026-12-14 | Owner: restate HEG 2026-07-24 and GRAPHITE 2026-08-07 as filled (fault row 41); #302 660d269. Headline mean hybrid R −0.155 → −0.114; filled 45 → 47; closed-only mean unchanged. #300 C3-C6 record fixes merged ea623ef (decisions logged when made, reconstructed reasons labelled, record-completeness test) |
| 2026-12-13 | 12-12 Saturday scan published, then failed its health gate RED: TECHM 2026-11-27 vendor error again (issue #293) and no recorded engine stop for ABB / APARINDS 2026-12-04 (#294, #295). Main CI went red on the merge of #292; cause was the recorded-stop lookup bug (fault row 38), fixed by #297 726df47. GFLLIMITED factor NOT changed (fault row 37: 25.6% is a tax book-value share). Merged #292 ff6a1b1 (held-name event flags, report-only), #284 + #282 f70a137 (0153-A1 draft and locked harness; 0153 stays UNSIGNED). Owner: C1 as WARN ONLY (option C), #298 f9e4f7c; the reject rule becomes DRAFT SL-16 for January (fault row 39). #299 d2bd8e1 C2 minimum buy-zone width 0.5 × weekly ATR13. C7 (4-level industry) not built: NSE per-stock API 403. Scout triage 57 ideas (2 DRAFT, 20 PARK, 35 DROP) and registry drafts SL-01..SL-18, nothing evaluated (merged 2026-12-16 as #301 784988b). 0153 power check unfinished |
| 2026-12-08 | (later) #285 holiday fail-safe merged aa30bc6 (owner go-ahead; removes actions only), #288 7b09166, #287 cc5e48f (sizes stay off the public issue). v2-final (#286) measured locally: 0 crashes held, 219.9 unnecessary exits/yr (own book 2.41/yr), 367 restated; hand-check 47/50 = 94.0%, so the owner's 100% condition FAILS and it is NOT switched live (stays SHADOW, fault row 36). #289 558a096: scorecard §10.2 KILL and the 26-week rule both honoured; week 26 ends 2027-01-22. Owner on 0153-A1: candidate must beat BOTH seasonal random-walk baselines (no drift and drift), each at R ≤ 0.95 with the bootstrap interval below 1.00; secondary target pbeit + finance_costs; synthetic signal PASS, null FAIL. #290 7447fdc BUILD 8 (scout to Actions, ops-health line, dividend feed AMBER). #291 1a882e0 (owner-named live change, can only add exits): interim cap, a corporate-action hold unresolved at the first weekly close after its trigger exits at that close (`ca_pending_confirmation`), RED in the EOD scan [from the PR description; not in SESSION_LOG] |
| 2026-12-08 | Main CI green again: #283 merged d96d1f7 (TECHM all price fields restated, factor 0.5, ex 2026-11-30; J&KBANK snapshot). APLAPOLLO booked exited at the 12-07 open 1,596.40; issue #263 closed by the 12-07 EOD scan. Scorecard §10.2 = 'kill if net Sharpe < 0' on the capped ₹10L book NAV Sharpe −1.304 (tripped; the −1.28R/4.9% figures were closed-only; all 43 filled calls hybrid −0.172R). v2-final (#286, shadow) built but not measured: Claude Code ran in a cloud session whose proxy refuses nsearchives (403), so no live switch. 0153-A1 draft #284 (17 gaps: 11 owner defaults, 6 proposed). Holiday fail-safe #285 (NSE 2027 list unpublished on 12-07). Weekly brief #287 (sizes kept off the public issue). Lead-quant: §10.2 applies at the January review (a pre-committed kill on the right metric is not amended after it fires; swing becomes paper-only, consistent with RP-21); verdict baseline = 0153 §b drift version (harder, committed), no-drift reported; secondary target pbeit + finance_costs; run the v2-final measurement as an Actions job, not on a laptop; owner-only shadow fields sit in the public results/issued_calls.json and must move to a private store before any paid members (also a SEBI RA point) |
| 2026-12-06 | Merged #275 0e099b7, #276 9978890, #277 ffce21b, #278 0bc5765, #279 5fd6a71 (shadow v2); #277-#279 merged with main CI red on 2 pre-existing failures (TECHM card stop not restated after 1:1 bonus = fault row 33; stale J&KBANK test). v2 CA rule: 0 crashes held (all/N500/own book) but the 0 is structural (truth set contains v2's sources); unnecessary exits 189/yr universe, 2.41/yr own book (www 1.87); 124 real CAs to normal stops; ATR tolerance median 10.4% (too wide). 0153 L1 harness #282 locked by signature line; 0153 leaves 17 gaps (gap 12: holdout scoring to 2026 vs stop at 2024-06); synthetic signal found / null rejected; data ready (2,215 companies, 40,693 quarters, 100% filing timestamps). 12-05 scan ran: scorecard 'KILL (pre-committed)' at 41 closed trades, 22 weeks (conflicts with 26-week rule; −1.28R / 4.9% win is closed-only, loser-biased); APLAPOLLO record exit 11-30 vs card 12-07; issue #263 open. Lead-quant: fix TECHM + test now (owner go-ahead); record follows the card for APLAPOLLO; KILL recorded, no automatic action, January decides (already recommending drop RP-21); v2 live with fixed 2% and mismatch→exit+RED since every v2 outcome is money-safe and holds are capped at one weekly close; gap 12 = develop to 2024-06 then one sealed holdout read 2024-07..2026-06 counted as a sealed open |
| 2026-12-04 | #273 583f7e8, #274 7ac6e35 merged. 0001-m (#276): monthly config key RebalanceConfig.execution='once', record starts Jan 2027, as-coded frozen after 2026-12-31. Grade column renamed first_day_fill (#275). Circuit locks (#277): 0 locked stop exits live/capped; uncapped −1.48R of +249.6R; 0001 21.73→21.49%: negligible, IDEA-33 closed (realistic lock handling ON by default for any NEW engine). Pre-trade grade (#278): flat, Brier 0.2494 vs base 0.2518, UNDERPOWERED: no selection signal (consistent with ST-04). Confirm-or-exit (#279) FAILS: 39 real crashes held (11 Nifty 500), all 'confirmed' only by An announcements; still far better than www (1,004) and #274 rules (1,703 / 176); unnecessary exits 160/yr universe-wide, 0 of 829 source-backed CAs exited. Lead-quant error: my rule let ANY source within ±5 sessions confirm; An carries announcement dates, not ex-dates. v2 = confirmation needs an ex-date source within ±1 session AND announced ratio matching the observed gap; An only raises AMBER. Labelled a post-first-look revision; the forward shadow record is the real test |
| 2026-12-04 | Merged #266 9d186e4, #268 d50545b, #270 11f62f5, #271 636ef51 (0001 spec), #272 9407cbe (CA guard: gap-only factors 1,849 → 0, 1,553 were false; no swing/0001/RP-04 number changes). Grade column mislabelled (export_all_trades.py:67-71) but used by no study: zero impact. E1 on engine's own prices: 35.6% identical / +1.4pp; uncapped entry match 89.2%; swing_live.md resolves 216 ambiguities to live. 0001 monthly vs as-coded: after tax 17.93 vs 17.84%, trades/yr 158 vs 311, gap vs Mom50 fund −2.5pp either way; my 'daily rebalancing explains the STCG share' guess was wrong. F (#274): both two-source release rules FAIL 0-wrong (original 6 wrong, revised 18 incl. SHRIRAMFIN, 360ONE) because the exchange bc file omits some splits/bonuses; my revision assumed bc was complete (lead-quant error). Live www rule frees 54 real CAs on the same truth set (none in Nifty 500): #227's '0 wrong' corrected (row 32). Lead-quant: keep live www rule for now (0 wrong in our universe, fails safe when blind); design a three-source rule with an independent truth set and RED escalation to owner instead of silent release; conform 0001 paper record to monthly as a new version; defer swing engine conformance (swing to be dropped) |
| 2026-12-03 | Independent audit (#270) + feeds (#266) + formula library (#268) + Fly fetcher (#269, Fly has no Mumbai region; app in sin; unverified). Feeds: NSE archives host reachable from Actions and carries board meetings (bm) + record dates (bc); TRI reachable on the weekly-scan endpoint (12-03 'TRI blind' was a stale endpoint, fault row 17); www.nseindia.com and BSE refuse Actions. Only GENUINE_MOVE auto-release goes blind (fails safe: holds stay); dossier blocker added. #264 core book merged 29552a8, AMFI vs mfapi 0/186 mismatches, start expected 12-07. E1 CLEAN-ROOM FAILED: 27.3% identical trades (mark 95%), CAGR gap +6.2pp (mark 1pp), total R 358 vs 391; causes data 173 (engine trades on dividend-adjusted prices), spec ambiguity 150; no signal-maths bug; suspected 'grade' column = first fill day not Grade A; 4 demergers missing; 3 spec/engine disagreements; 0001 spec incomplete. E2: 4,796 of 1.09M stock-days >0.5% vendor vs exchange, 155 unexplained; vendor stale whole-market days (2025-03-18 610 names, 2024-01-15 86); 11 of 174 CA factors disagree, 3 = 2020-03-23 crash read as bonus. Fault register 26 rows, 7 open. Lead-quant reading: index-core conclusions (TRI/NAV based) unaffected; in-house engine point estimates unreliable to ±6pp, so 'swing significantly worse than fund' weakens to 'no evidence it is better' (drop decision unchanged); standing rule for any future engine: signals and stops on split/bonus-adjusted unadjusted-for-dividend prices, dividends as cash |
| 2026-12-03 | #262 EOD scan merged 9163123 (19:30 IST, bhavcopy marks primary). First Actions run: bhavcopy + surveillance reachable; NSE board-meetings + CA API NOT reachable; TRI fetch failed (committed series used). RED APLAPOLLO (CA hold froze it 11-23, released 11-29), issue #263 opened. Core allocator #264 (provisional D1: 150738 / 147622 Motilal Oswal Midcap 150 / 119771 arbitrage), dry-run first line ₹9,99,950 (₹50 = 0.005% stamp duty). Lead-quant: merge #264; fix feeds via a Fly machine in Mumbai with BSE as fallback, not the laptop |
| 2026-12-03 | #259 d84e71c, #260 049e7b2, #261 ae7b261 merged. SYS-04 L4 shadow clock started 2026-12-03 (first fields 12-05 scan; earliest read 2027-06-02). Standalone sizing: budget binds 48/51, risk spread 1.19× (live ₹2L rule 4.6×). Book-aware (₹10L book from position_log): budget 7, heat 6, 2 zero-sized; book heat 5.0–6.7% at fills. Lower-circuit-lock tail 5.9× budget on a recorded band (9.8× at 20% fallback): single-name tail risk to address in any pre-registered sizing. EOD risk scan #262 dry run: RED APLAPOLLO (−3.3R, held past stop by the CA hold week; exits at the 12-05 weekly close), book heat 8.10%; all rows AMBER from laptop feed gaps. Lead-quant: run scan after the 19:00 IST surveillance fetch; marks from exchange bhavcopy, vendor prices fallback only (TECHM/MANAPPURAM artifacts were vendor-adjusted) |
| 2026-12-03 | #255 4881c2f, #256 9255ed1, #257 16a8893 merged. Hybrid R corrected: all-calls net −0.32R (the −0.29 withdrawn), closed −0.974 matches RP-06. Card stop vs engine stop (#259): inside path noise both windows (ensemble Sharpe delta −0.32..+0.59); swing book weekly p95 42–47%, far outside −25%. Lead-quant rec for January: one stop rule = the card stop (what members trade), since performance cannot separate them. Sizing shadow (#261): heat cap zero-sizes 27 of 51 because the call record is a signal list, not a book; fix = standalone size per card + book-aware shadow on the ₹10L book; gap stress must use each stock's real circuit band, not an assumed 20%. RP-25 dating: refusals first applied in the 12-05 scan, first affected fill session 12-07 |
| 2026-12-03 | #253 guard merged fd9d61d (owner go-ahead), #254 merged 03734a4, review pack #258 merged 34c5a8b (13 decisions). Stop definition (#256): live 35/39 card stop = engine stop, 0 live exits differ; backtest 243 of 651 stops differ and 39-43 exits differ: backtest-vs-live drift to settle in January. Hybrid R (#257): closed −1.47 → −1.05R, all calls −0.48 → −0.29R. Owner goal restated: every prompt pairs testing with a BUILD step toward the complete self-running model (sizing engine → EOD risk scan → core allocator → formula library/PIT store → pre-trade grade shadow → 0153 L1 harness) |
| 2026-12-03 | Fill-vs-stop (#254, replica exact): live 0 of 39 fills at/below stop; backtest 4 of 655 Grade-A fills 2017-24 (all 2020-21 crash gaps, mean +7.5R). Engine sets its stop from the FILL (max(band low, 0.9×fill)), card from card entry: small live/backtest stop mismatch. Guard (#253) removes 4 trades (+30.1R) and adds 1 refill (+22.2R): net ~−8R over 7 yrs, noise. Capped ₹10L book CAGR swings 29.6%→19.6% (2017-24) from one refusal reshuffling cash: the swing book's point estimates are extremely path-fragile. VMART −389.75R shows designed-R denominators break on tiny stop distances (hybrid R fixes). Lead-quant recommendation: approve #253 (record = what a member following the card can do); lab replays get the guard under a new config key, never overwriting cached results |
| 2026-12-03 | Follow-ups reviewed. RP-04 corrected (FY-boundary tax bug): neither 0001 nor swing beats the fund after tax; swing trails the fund core significantly at equal risk (−5.6pp [−11.1, −1.0]); D1 40% equity meets −25% only just (24.7%), 2008 replay −35%. RP-06 all-calls hybrid R −0.35. LEAD-QUANT ERROR: I told Claude Code to print the engine band on the card; that reversed the correct 2026-11-30 rule (band low ≈ stop, e.g. J&K Bank 145.25 below stop 149.75). #251 to be closed. Real issue: the record can fill anywhere above band low, which on some calls sits below the stop; measure, then a 'no fill at or below the stop' guard for owner go-ahead |
| 2026-12-03 | #250 RP-04 / #249 RP-06 / #248 state-dir reviewed (lead quant). RP-04: fund core ~11.4-11.9% after tax; 0001 '19.6%' is 100% equity and not risk-matched, so it cannot be compared with the 40%-equity core; needs an exposure-matched Momentum 50 fund comparator and D1's own p95. Tax levers <=0.5pp/yr: adopt none until CA Q5. RP-06: closed-calls-only sample (winners still open), process followed in 21/22, losses ~70% market + ~42% gap. Recommendations: merge #248; fix the card to print the engine's fill band (display, not a fill change) |
| 2026-12-02 | RP-02c (#247): my block-26 'looser' claim was wrong outside 2017-26; on 2006-26 p95 rises with block (60/40 35.9/40.3/49.2 at 8/26/52). Headline block 8 (auto 3–7 wk): frontier 12.0/13.9/16.6% after tax at −25/−35/−50, 2008 replays −35/−49/−65, ±7–11pp real uncertainty; Momentum 50 ties Midcap 150 at a 3.65pp haircut, live gap ~6pp (4.3 yrs). Replica gap traced to its terminal tax-liquidation week (its error). Dry run for 12-05 passed; #238 merged; #239 waits on token; no 2027 holiday circular. Lead-quant recommendations: block 8 as pre-stated (no post-hoc switch), 2008 replay stated as accepted loss; equity leg 50/50 Momentum 50 + Midcap 150; round equity share pre-registered, not the grid optimum |
| 2026-12-02 | #247 RP-02b review (lead quant): weekly frontier used stationary-bootstrap mean block 26 weeks (my prompt's choice), but the mission anchor ST-01 (24.2%) is block 8; at 60/40 2017-26 block 26 reads 22.0 vs block 8 24.5, i.e. ~2.5pp looser. So #247's frontier (11.65 / 13.3 / 15.7 at −25/−35/−50) is NOT on the mission's yardstick and is optimistic; it explains why "weekly" came out above the monthly RP-02 figures. Seed interval is grid quantisation (0.05 weight steps), not uncertainty. Rerun required (RP-02c) before any January use. Real findings that stand: 60/40 on 2006-26 has p95 ≈ 40% and 2008 replay −50.5% (current fallback fails the mission on long history); every frontier cell's 2008 replay is 7–10 pts deeper than its p95 cap; ~0.16pp CAGR per extra drawdown point; Momentum 50 leads plain Midcap 150 by ~1.2pp at equal risk, but its pre-2022-08 history is a provider back-test and #246 measured 1.4–3.8pp/yr live shortfalls on other factor indices |
| 2026-12-02 | Owner confirmed the four #246 decisions (merged b4d0ee9): drawdown = weekly 156-week p95 (monthly labelled only); sizing run 2 parked, 1.0% hybrid-R budget default for future discretionary pre-registrations; weights from frontier after RP-26; promotion gate = DSR at lifetime N=141 with N=3 beside it (CLAUDE.md) |
| 2026-12-02 | #246 results (RP-01/02/03/08 + sizing run 2), see mind map ST-17..ST-21. Headline: on 2005–26 history a −25% p95 cap allows only ~30% equity (best ~11.0% after tax, monthly scale); each extra drawdown point buys ~0.14pp CAGR (−50% ≈ 14.6%); quality/low-vol add ≤0.15pp and correlate 0.85–0.98 in crashes; 0 of 51 scorable candidates pass deflated Sharpe at lifetime N; the 60/40 fallback's 24% p95 came from a 2017–26 window with no 2008-type crash |
| 2026-12-02 | Sizing/cluster study (#244): at today's 20% notional cap, risk-based sizing at matched risk equals current sizing (cap binds on ~100% of fills); rupee risk = 20% × stop width. Cluster caps parked for the 5-seat book; revisit for the 25-name engine. Active share 0.93: same momentum factor through different names |
| 2026-12-02 | ST-13 corrected: "stop losses mostly beta" holds live (48% of stops) but not in the backtest (23%): a live-regime effect, not a property of the book |
| 2026-12-02 | KILL list reworded to match CLAUDE.md (2026-08-08): deprioritised, not prohibited; retry only with a new economic reason and a pre-registered run |
| 2026-12-02 | ID glossary mirrored into the repo (#243, updated #245) because Claude Code cannot read this project |
| 2026-12-02 | Research plan created from the deep-research report (`claude/research-plan.md`). Owner raised accepting a −50% drawdown for a 40–50%/yr aim: recorded as January decision RP-26, not adopted; mission unchanged until then |
| 2026-12-02 | Stop forensics (#242): no stop/entry feature survives the winner AND placebo comparison (0 of 15, Holm). Owner's signal-day/week hypothesis is mechanical. No stop or entry hypothesis goes to January |
| 2026-12-02 | Two chats: one for prompting Claude Code, one for brainstorming; this record + mind map are the shared memory |
| 2026-12-01 | Pre-trade refusals approved as live change from 12-05: GSM any stage, ASM-LT ≥2, BE/T2T, no fill when locked at upper limit; fail-open with AMBER |
| 2026-12-01 | Branch protection: no force-push/deletion; no required checks (Actions can't be exempted); no required review |
| 2026-12-01 | Actions may open PRs; Fly deploy and Monday scout to move to Actions |
| 2026-12-01 | Membership rebuild merged as data only; adoption waits for leaver price backfill |
| 2026-11-30 | One Claude Code session only; SESSION_LOG.md in repo |
| 2026-11-30 | #225 CA engine merged in shadow; auto decision at January review |
| 2026-11-29 | 0153 rule: primary window from 2018-01; also report with 2017; holds-only-with-2017 = fail |
| 2026-11-29 | Any live-behaviour change, even a tightening, needs explicit owner go-ahead (CLAUDE.md) |
| 2026-11-29 | GENUINE_MOVE hold release live (#226, tightened by #227: 0 wrongly released real CAs) |
| 2026-11-29 | Research page: R-based measures, trade-accounting standard, statutory charges in headline, call-record curve in R, no drawdown until daily marks |
| 2026-11-29 | Member buy check uses the card's buy zone; informed judge left unchanged (sealed experiment) |
| 2026-11-29 | 0154 capital governor drafted (≥40 closed trades before allocation; 50% cap per strategy; Kelly ceiling only; March harvesting off until CA) |
| 2026-11-20 | Company engine shape: slow core, fast timing; weekly cadence; holdout 2024-07..2026-06 "regime known"; forward paper decides |
| 2026-11-19 | Core capital default: 60/40 index/arbitrage; blend paper-only challenger; swing and 0001 to January review |
| 2026-11-19 | Stop-domain closed for swing (screen #25) |

## PR ledger (merged unless stated)
| PR | What |
|---|---|
| [#318](https://github.com/kreeshpatel/nifty-satvik/pull/318) | BSE download check inside the window: 3 of 3 PDFs (closed, not merged: it also changed the probe script; result kept in SESSION_LOG; see #311) |
| [#320](https://github.com/kreeshpatel/nifty-satvik/pull/320) | Swing desk step 7b: filings reader opens the filing PDF, report-only, links and labels only (merged e7142aea, 2026-12-25) |
| [#321](https://github.com/kreeshpatel/nifty-satvik/pull/321) | Record audit: the record-consistency tests run against the live files after each bot commit; report only, writes no file, every step continue-on-error; one "Record audit failures" issue, shown in the weekly brief and on the Desk (merged 56f39c65, 2026-12-25) |
| [#326](https://github.com/kreeshpatel/nifty-satvik/pull/326) | Record audit: an audit that did not finish reads UNFINISHED in ops health, never OK (merged 8653e6ca, 2026-12-25) |
| [#319](https://github.com/kreeshpatel/nifty-satvik/pull/319) | Tests read dated frozen copies of bot-written files; a guard fails any test that opens a live bot-written path (merged c14853b5) |
| [#314](https://github.com/kreeshpatel/nifty-satvik/pull/314) | Swing desk step 4: Desk page on the owner page, report-only (merged 791479ed) |
| [#312](https://github.com/kreeshpatel/nifty-satvik/pull/312) | Swing desk step 2: exit-stage column in the daily risk scan and a call journal on every close, report-only (merged 6682b3d4) |
| [#313](https://github.com/kreeshpatel/nifty-satvik/pull/313) | Swing desk step 3: filings reader 7a, report-only, model call off (merged fb5051d7) |
| #310 | Commit-hook mirror on results-only PRs; guard refuses unlabelled deletions/renames on live paths; #309 merge logged (merged 7d5a8f52) |
| #309 | Owner mode: lead-quant subagent, `forward/owner/` documents, commit hooks run in every clone + CI mirror, screen-ledger line (merged 2c2ecc8) |
| #308 | Unblock the Vercel production build, stale useMemo deps from #305 (merged 61285a9) |
| #307 | Session log: 2026-12-16 frontend audit and P0 merges (merged 1dee561) |
| #306 | Landing and Track record describe the live rule; weekly count is new calls only (merged a250685) |
| #305 | An oversell is never booked as profit; sells default to the last close (merged 5ba6e2d) |
| #304 | Record-a-fill dialog styled again + rendered-class coverage check (merged 903f169, while main CI was red: process slip) |
| #303 | Issue: RED risk flags 2026-12-17 |
| #302 | Restate HEG and GRAPHITE as filled, fault row 41 (merged 660d269) |
| #301 | Strategy-lab registry drafts SL-01..18, scout triage, session log; nothing evaluated (merged 784988b) |
| #300 | C3-C6 record fixes: decisions logged when made, reconstructed reasons labelled, completeness test (merged ea623ef) |
| #299 | C2 minimum buy-zone width 0.5 × weekly ATR13, prod-override (merged d2bd8e1) |
| #298 | C1 'Not buyable at current price' warning with the record's fill bounds, warn only (merged f9e4f7c) |
| #297 | Recorded stops found by entry date, fault row 38; turned main green (merged 726df47) |
| #296 | Issue: Weekly brief 2026-12-11 |
| #295 | Issue: scan-health stop-record APARINDS 2026-12-04 |
| #294 | Issue: scan-health stop-record ABB 2026-12-04 |
| #293 | Issue: scan-health TECHM 2026-11-27 vendor error |
| #292 | Held-name material-event flags in the daily EOD scan, report-only (merged ff6a1b1) |
| #291 | Interim cap: no corporate-action hold survives past the next weekly close, owner-named live change (merged 1a882e0) |
| #290 | BUILD 8 laptop independence: scout to Actions, ops-health line, dividend feed AMBER (merged 7447fdc) |
| #289 | decisions.md: scorecard KILL + 26-week rule both honoured; week 26 = 2027-01-22 (merged 558a096) |
| #288 | ROADMAP + SESSION_LOG (merged 7b09166) |
| #287 | BUILD 7 weekly owner brief (merged cc5e48f) |
| #286 | Confirm-or-exit v2-final, shadow; measured 2026-12-08, hand-check 94% so not switched live (open) |
| #285 | Holiday calendar fail-safe (merged aa30bc6; live change, owner go-ahead) |
| #284 | 0153-A1 draft amendment, UNSIGNED (merged f70a137) |
| #283 | TECHM restatement + J&KBANK test, main green (merged d96d1f7) |
| #282 | BUILD 6 0153 L1 harness, locked by signature (merged f70a137) |
| #279 | Confirm-or-exit v2 CA rule, shadow (merged 5fd6a71) |
| #278 | BUILD 5 pre-trade grade, silent, display off (merged 0bc5765) |
| #277 | Circuit-lock setting OFF for old engines, ON standard for new (merged ffce21b) |
| #276 | 0001-m monthly record version from Jan 2027 (merged 9978890) |
| #275 | Rename grade → first_day_fill (merged 0e099b7) |
| #274 | Two-source CA release measurement (merged 7ac6e35) |
| #273 | Audit follow-ups, fault rows 27-32 (merged 583f7e8) |
| #272 | CA factor corrections + record-date guard (merged 9407cbe) |
| #271 | 0001 spec from code (merged 636ef51) |
| #270 | Independent audit: clean-room engine, data audit, fault register (merged 11f62f5) |
| #269 | Fly throwaway-machine fetcher, region-agnostic, unverified (open) |
| #268 | BUILD 4 stage 1 formula library + parity (merged d50545b) |
| #267 | Probe: niftyindices /BackPage/ endpoint (merged) |
| #266 | Archives-host feeds for results calendar, CA record dates, TRI endpoint fix (merged 9d186e4) |
| #265 | Dispatch-only feed probe workflow (merged) |
| #264 | BUILD 3 core allocator paper book, provisional D1 + AMFI cross-check (merged 29552a8) |
| #263 | Issue: RED risk flags (APLAPOLLO) |
| #262 | BUILD 2 daily EOD risk scan, report-only (merged 9163123) |
| #261 | BUILD 1 sizing engine shadow (merged ae7b261; shadow clock 2026-12-03) |
| #260 | Hybrid reconciliation + RP-20..26 glossary + review-pack decisions (merged 049e7b2) |
| #259 | Card-stop vs engine-stop backtest (merged d84e71c) |
| #258 | Plain-English January review pack, 13 decisions (merged 34c5a8b) |
| #257 | Hybrid R primary on Research page + record fields (merged 16a8893) |
| #256 | Stop-definition mismatch measurement (merged 9255ed1) |
| #255 | Lab fill_guard='guard_v1' config key, old caches pinned (merged 4881c2f) |
| #254 | Fill-vs-stop measurement (merged 03734a4) |
| #253 | Guard: no fill at or below the card stop (merged fd9d61d, owner go-ahead) |
| #252 | RP-09 repo inventory, report-only orphan CI job (merged 6b7ea29) |
| #251 | Card prints engine band (CLOSED unmerged; 11-30 rule stands) |
| #250 | RP-04 after-tax by design + corrected tax engine + addendum (merged d6ec0b3) |
| #249 | RP-06 post-trade grade, closed + open calls (merged a579780) |
| #248 | scan --state-dir history-guard read fix (merged 2094566) |
| #247 | RP-02b/c weekly-scale index-sleeve frontier, block-length study, equity-leg head-to-head (merged 07f0038) |
| #246 | RP-01/02/03/08 + sizing run 2 + four owner decisions + CLAUDE.md DSR gate (merged b4d0ee9) |
| #245 | Glossary update (KILL wording, ST-13..16, RP ids) |
| #244 | Sizing gap + cluster concentration + active share |
| #243 | forward/ID_GLOSSARY.md + CLAUDE.md pointer |
| #242 | Stop forensics + owner-only "why each stop happened" table |
| #241 | Docs: no --no-verify rule, ROADMAP, SESSION_LOG |
| #240 | 2016–18 leaver price backfill (open) |
| #239 | Workflows: scout sparse checkout, Fly deploy (open) |
| #238 | Pre-trade refusals + surveillance feed |
| #237 | Membership rebuild data (not adopted) |
| #236 | P0 fixes |
| #235 | TECHM 1:1 bonus restatement (now +8.90%, 0.89R) |
| #234 | ROADMAP.md + CLAUDE.md pointer |
| #233 | Dossier follow-ups, membership note on 0153 |
| #232 | R panel without drawdown; reviewed CA holds count |
| #231 | Robustness and diversification measurements |
| #230 | Renamed-ticker check in verify-before-report |
| #229 | Research page redesign |
| #228 | CLAUDE.md live-change rule |
| #227 | GENUINE_MOVE renamed-ticker tightening |
| #226 | GENUINE_MOVE release live |
| #225 | Corporate-action engine (shadow) |
| #224 | APLAPOLLO reviewed: not a corporate action |
| #223 | Stop record committed by the scanner |
| #222 | Issued-calls record |
| #221 | January review pack |
| #220 | Screen #25 counts + stress suite / frontier record |
| #219 | Phase 0 close-out (risk panel, 60/40 forward record) |
| #218 | Phase 0 (fundamentals panel, event panel, clusters, harness) |
| #217 | Results XBRL dataset |
| #216 | Forward stop record |
| #215 | After-tax frontier |
| #214 | Tax Monte Carlo |
| #213 | Data readiness audit v2 |
| #212 | India tax practices |
| #211 | Robust sizing (11% vol target, bootstrap) |
| #210 | --no-download crash fix |
| #209 | Degenerate-stop guard |
| #159 | Live-switch ablation (record) |
| #156 | Hedge bound + breakout sleeve (open until January) |

*Note (2026-12-17): this record was last updated in the brainstorm/prompting chats on 2026-12-08. Work from 2026-12-08 to 2026-12-17 (#289–#309) is in `forward/SESSION_LOG.md`; from now on Claude Code maintains this file.*
*2026-12-17: #289–#309 added above by Claude Code from `forward/SESSION_LOG.md` and the GitHub PR list (#293–#296 and #303 are issues, not PRs); the open/merged state of #282, #284–#288 brought up to date. Older open items above are left as written; the five newest rows supersede them where they overlap.*
| [#327](https://github.com/kreeshpatel/nifty-satvik/pull/327) | RP-37 stop-floor row and change-log line in the owner research plan (merged 2b5d3339, 2026-12-25) |
| [#328](https://github.com/kreeshpatel/nifty-satvik/pull/328) | RP-37 trade review: stop-floor measurement and unsigned draft pre-registration 0155; registry SL-10 prior corrected, fault row 46 (merged 76376da7, 2026-12-25) |
| [#329](https://github.com/kreeshpatel/nifty-satvik/pull/329) | RP-37 closed DONE (no-go): owner decision on 0155 recorded, result and the 1.3R sizing budget in the record (merged e7fa0861, 2026-12-26) |
| [#330](https://github.com/kreeshpatel/nifty-satvik/pull/330) | January 2027 review decision pack, `forward/owner/january-2027-review.md` (merged df1380ae, 2026-12-26) |
| (this PR) | Swing paper-only confirmation recorded in record.md and on the January pack's RP-21 page (open; merging needs the owner's word) |
