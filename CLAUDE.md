# nifty-satvik

## Mission and verification

**Mission.** Build an investment system that, after costs and Indian capital-gains tax, beats the Nifty Midcap150
Momentum 50 TRI on risk-adjusted return over rolling 3-year windows, with a worst drawdown no deeper than −25%,
proven by a forward record rather than a backtest, and needing no more than about 1 hour a week of owner time. The
target system is the 70/30 momentum/swing blend at a 15% volatility target, with total system capital of
₹20,00,000: PILOT ₹2,00,000, SCALE ₹5,00,000, FULL ₹20,00,000. Promotion between stages needs 26 weeks on paper. If
no strategy meets this goal, core capital goes into the index fund.

**Every task must say in one line how it moves the system toward this goal. If it doesn't, say so and ask before
starting.**

**Verification rules — they bind every report.** Procedure and worked examples:
[`skills/verify-before-report`](skills/verify-before-report/SKILL.md).

1. **Method before result.** Every study states, before its results: the exact formula for each metric (with
   `file:line`), the data window, the universe, and how overlapping or dependent samples are handled.
2. **Artifact check.** Before any conclusion, list at least **3 ways the result could be an artifact of the method
   rather than a property of the market** (e.g. cumulative vs marginal returns, overlapping windows, survivorship,
   look-ahead, cap or sizing binding, single path, open trades counted at cutoff). For each one, say whether it was
   ruled out and how.
3. **Independent re-derivation.** Any number that drives a decision (a verdict, a pass mark, a change to live or to
   capital) is recomputed by a **fresh sub-agent that has only the spec, not the original code**. Report both numbers.
   If they differ by more than **5% relative**, stop and reconcile before reporting.
4. **Anchors.** Every study reproduces one known published number first (e.g. live A = **650.2R (filtered,
   marked-at-cut)**, 0001 = **21.73% / 1.130**). If it doesn't match, stop.
5. **No silent scope changes.** Horizons, settings or windows added after seeing results are listed as **"added after
   first look"**, with the reason, and they count toward multiplicity.
6. **Label every claim** in a final message as **[measured]** (with artifact path), **[inferred]** or **[assumed]**.
   No unlabelled facts.
7. **Corrections are loud.** When a later finding overturns an earlier claim, the final message opens with
   **"Correction:"**, naming the claim, the PR and what replaces it. Every future correction also gets a row in
   [`forward/FAULT_REGISTER.md`](forward/FAULT_REGISTER.md), in the same PR (owner, 2026-12-03).
8. **Owner decisions are listed separately at the end**, each with the options and the evidence for each. Do not
   merge, sign or change capital without the owner's explicit word naming the item.

## Owner mode

The owner is not a programmer and writes in plain words. Owner-level documents live in
[`forward/owner/`](forward/owner/README.md). For **every** owner request:

1. Call the [`lead-quant`](.claude/agents/lead-quant.md) subagent to plan. Show the owner the plan and the approval
   list. For MEASUREMENT or DOCS work with no approvals needed, proceed without waiting; otherwise wait for "go".
2. Build on a branch, with tests.
3. For any number that drives a decision, call `blind-replica` (and `overfit-skeptic` or `red-team` when a strategy
   result is involved).
4. Call `lead-quant` to review the finished work against the repo.
5. Reply to the owner with lead-quant's verdict (at most 15 lines, plain English, decision list). No raw logs unless
   asked.
6. Update [`forward/owner/record.md`](forward/owner/record.md) (decision log, PR ledger, open items),
   [`forward/owner/mind-map.md`](forward/owner/mind-map.md) (only the nodes affected) and
   [`forward/SESSION_LOG.md`](forward/SESSION_LOG.md) in the same PR.

**Approvals that stay with the owner:** merging, any live-behaviour change, signing a registry entry, opening a sealed
holdout, money. Check main's CI status before every merge command, never in the same command.

**Glossary for owner replies:** use the words in [`forward/owner/owner-guide.md`](forward/owner/owner-guide.md) §7;
explain any other term in one line.

## Dependency map maintenance

After editing any `nq/**` module or root `config.py`, regenerate the import map and
commit the result:

```
python scripts/gen_depgraph.py
```

This rewrites [docs/DEPENDENCY_MAP.md](docs/DEPENDENCY_MAP.md) (a Mermaid graph of
first-party `nq/` ↔ `config` wiring). The regenerator is stdlib-only and deterministic,
so re-running produces byte-identical output. A committed pre-commit hook in `.githooks/`
does this automatically when `core.hooksPath` is set — enable once per clone with:

```
git config core.hooksPath .githooks
```

## Output style — ALWAYS use the `caveman` skill

**Always use the [`caveman`](.claude/skills/caveman/SKILL.md) skill: terse, token-efficient
responses** — minimal words, full technical accuracy ("why use many token when few do trick").
Applies to conversational / working output.

Keep FULL prose for artifacts that must stay readable, NOT caveman-terse: commit messages (the
git log is investor-facing), PR summaries, compliance-safe product copy, and committed docs.

## Route the task before doing it

Run [`/session-router`](skills/session-router/SKILL.md) first. It classifies the work as
**MEASUREMENT / RESEARCH / ENGINE / REFACTOR / PRODUCT** and names the gate that class must clear.
Almost every expensive mistake here has been a category error, not a reasoning error — a trial run
as a measurement, a re-anchor run as a config change — and the class is chosen in the first thirty
seconds, silently, by whoever starts typing.

Read [`forward/ID_GLOSSARY.md`](forward/ID_GLOSSARY.md).

Read [`forward/ROADMAP.md`](forward/ROADMAP.md); every task's goal line names the roadmap item it serves; update that item's status in the same PR.

A `SessionStart` hook (`scripts/session_brief.py`) puts the live standing state in front of every
session, generated from the ledgers rather than recited from prose.

## The rules that bind every task

**Never commit with `--no-verify`** (owner, 2026-12-02). The hooks are part of the governance: the pre-commit hook
regenerates the dependency map, and skipping it once (16eeb27, 2026-11-30, logged in `forward/SESSION_LOG.md`) is how
a stale map or an unchecked file reaches main. If a hook fails, fix the cause or ask.

**Promotion gate (owner, 2026-12-02).** A candidate is promotable only on its **deflated Sharpe at the lifetime trial
count** (N = 141 by ledger, `nq.validation.dsr.lifetime_n_trials()`), with the post-reset N = 3 reported beside it. The
mission's −25% drawdown is the **weekly 156-week p95** (block bootstrap); monthly 36-month figures are labelled and
never used for a pass/fail.

**Reproduce-before-trust.** A number that informs a decision must be reproducible from the committed
pipeline, never from a chat transcript. Two hard-won corollaries:
- **Sub-period gates are a CONTINUOUS SLICE of one full run**, never a fresh-capital re-run from the
  window start — that resets the equity peak and manufactures a pass (phantom 2022-26 base 0.762 /
  −40% vs the correct slice **0.570 / −46.3%**, which produced false KILLs). Use
  `nq.runner.research.evaluate_overlay`, which slices.
- Trust ≥2019 folds and the 63d horizon only; old v1 7–14d kills do not transfer.

**Engine invariant.** Any overlay must be cfg-gated so the golden master
(`tests/test_stage2_golden.py`) stays byte-identical when off. After editing `nq/**` or `config.py`:
regenerate the depgraph (above) **and** run the full suite before pushing.

**Price basis for any new engine, 0153 included (owner, 2026-12-04).** Signals, stops and fills run on exchange
prices adjusted for splits and bonuses and **not** adjusted for dividends. Dividends are credited as cash on the
ex-date. The current swing engine runs on dividend-adjusted vendor prices (`forward/FAULT_REGISTER.md` row 28). It is
conformed only in an owner-approved PR.

**Circuit-lock realism for any new engine, 0153 included (owner, 2026-12-06).** New engines run with realistic
lock handling ON: a buy at an upper-locked open is refused (the order stays live), and an exit on a lower-locked
session is deferred to the first session trading above the lower band (`nq/engine/circuit_lock.py`; evidence
`diagnostics/research/2026-12_circuit_lock`). Existing engines keep it OFF by default (`lock_exit=None`,
`RebalanceConfig.lock=None`), so their golden masters are unchanged.

**The live code defines the swing rule (owner, 2026-12-04).** When the written spec and the engine disagree, the
weekly scan/card code is the rule. [`forward/specs/swing_live.md`](forward/specs/swing_live.md) is written from it,
with `file:line` for each rule. The research engine is conformed later in an owner-approved PR.

**beta standard (owner, 2026-12-04).** `nq.formulas.library.beta` (one consistent set of days for the covariance and
the variance) is the definition from now on. `risk_features.beta126` keeps its mixed-sample definition until an
owner-approved switch. Its consumers are listed in `diagnostics/research/2026-12_usage_lists/README.md`.

**Live-change go-ahead (owner, 2026-11-29).** Any change to live behaviour — anything that alters what
the live or paper book does, including a tightening, a safety fix or a fail-safe — needs the owner's explicit
go-ahead naming that change **before it is merged**. A standing authorisation for one PR does not cover a
follow-up fix to it. Open the PR, state the trigger, and state whether the change can only reduce or only add
actions; then wait for the owner's word. (Why: #227 tightened the live GENUINE_MOVE release after #226 had been
authorised; it was a fix, but it was still a live change.)

**Pick the process tier before the method** ([`docs/PROCESS_TIERS.md`](docs/PROCESS_TIERS.md), owner
2026-10-19). Exploration in the Strategy Lab and re-runs/measurements need no pre-registration or screen
row; only a result that would change live money pays the full method below. Our own findings can be
wrong: never answer "no" flatly, offer the cheapest test that would change the answer.

**Ordering that cannot be recovered once broken.** Pre-registration written and committed → counter
incremented → *then* the run. Thresholds are fixed in the pre-reg and are not revisited afterwards.
**UNDERPOWERED and KILL are first-class outcomes; never retune toward a pass.** `/pre-register` and
`/verdict` carry the procedure.

**No path is killed without a run (owner amendment, 2026-08-08).** A negative verdict — KILL, or a
bound treated as one — may only come from a pre-registered run under the *current* harness. A prior
verdict is evidence about the regime that produced it, quoted as `KILL (epoch, book) — not re-tested
under the current harness`, and it sets priority, never closure. The apparatus has moved underneath
the ledger (continuous-slice fix, calendar annualisation, the v0→v1 re-anchor, the macro PIT gate,
the survivorship backfill), and only 7 of 108 closed verdicts were measured on the live book. Full
reasoning and its limits: the amendment at the top of [`skills/program-laws`](skills/program-laws/SKILL.md).

**Standing counts: screens 25 · sealed opens 4 · n_trials 3** — state them in every research
readout, and read them from `diagnostics/research/n_trials.json` and
`diagnostics/research/label_screen_ledger.md`, never from memory or from this line.
`tests/test_standing_counts.py` holds every copy of these numbers to those ledgers.

**Two things no session may do from memory:** state a count, and assert that a backtest number is
plausible. The anchors are reproducible (`/plausibility-check`); a recollection of them is not.

## Where everything else lives

| you are about to… | load |
|---|---|
| propose or judge any research idea | [`skills/program-laws`](skills/program-laws/SKILL.md) — standing verdicts with receipts; **cite and narrow, never relitigate** |
| design a study, or decide if it earns a trial | [`skills/verdict-machine`](skills/verdict-machine/SKILL.md) — registry confrontation → coverage/PIT audit → kill-shot screen → activation bound → *only then* a trial |
| report or believe a number | [`/plausibility-check`](skills/plausibility-check/SKILL.md) + [`docs/references/plausibility_anchors.md`](docs/references/plausibility_anchors.md) |
| trust a backtest at all | [`skills/leakage-audit`](skills/leakage-audit/SKILL.md), [`skills/backtest-rigor`](skills/backtest-rigor/SKILL.md) |
| change a value or a formula | [`skills/repo-map`](skills/repo-map/SKILL.md) — blast radius and single source of truth |
| judge a live or paper strategy, promote, fund, change or retire one | [`skills/strategy-lifecycle`](skills/strategy-lifecycle/SKILL.md) — stages, weekly status against frozen bands, **no forward verdict before 26 weeks**, changes only at quarterly reviews |
| record a result | [`skills/research-log`](skills/research-log/SKILL.md), then `/verdict` |
| move the pinned anchor | `/re-anchor` — governance class, owner decision |
| freeze a study or blind evidence | `/seal` |
| read the full research board as it stood | [`docs/PROGRAM_STATE.md`](docs/PROGRAM_STATE.md) (archive; `program-laws` is the maintained authority) |
| find any other procedure | [`skills/README.md`](skills/README.md), via [`skills/skills-first`](skills/skills-first/SKILL.md) |

## Adversarial reads — spend them, they are cheap

Fresh context is the point: a subagent reads the result without the session's accumulated reasons to
believe it. `red-team` (any finished result, especially a flattering one), `flaw-hunter` (leakage /
PIT / train-serve skew on any data or feature path), `backtest-validator` (any harness number),
`overfit-skeptic` (before promoting anything), `blind-replica` (a second implementation from the
spec alone, for differencing). Definitions in `.claude/agents/`.

**When handed an external research doc, be adversarial.** Cross-reference every recommendation
against the registry — an outside chat cannot see it, and most "new" ideas are already tested here.
Correct the doc's premises with our data. Credit only genuinely-new, non-relitigated ideas, and hold
them to the same bar.

## What the hooks enforce, so prose does not have to

`.claude/settings.json` wires two hooks. `scripts/guard_protected_paths.py` refuses the edits that
destroy evidence: the sealed judge log (no read, no write, until the first review read), a
pre-registration whose run has already reported, the frozen cfg, the pinned anchor, and
`forward/prereg.md`. Each denial states the law and the amendment route. It covers the **shell** as
well as the file tools — reads stay allowed, writes do not — because until 2026-09-25 it inspected only
Edit/Write, and a `python - <<EOF … write_text(…)` heredoc walked straight past it. Override with
`NQ_GOVERNANCE_OVERRIDE=1` — one variable, deliberately, and say so in the commit message.
