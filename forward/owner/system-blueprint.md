# nifty-satvik — System blueprint (compiled 2026-12-02)

*One page that pulls together every idea from the brainstorm chat (mind map IDEA-01..28), the deep-research report and the repo's measured findings, and says what we adapt, change, park or drop, and how the codebase becomes a clean system. Tasks live in `claude/research-plan.md` (RP-xx); ids live in `claude/mind-map.md`. Nothing here is adopted until the January review; the hard rules (research freeze, no live change without the owner's go-ahead, pre-registration, one Claude Code session) still apply.*

---

## 1. The honest target
- **Mission (unchanged until January):** beat the Nifty Midcap150 Momentum 50 TRI after costs and tax over rolling 3 years, p95 drawdown ≤ 25%, ≤ 1 hr/week; otherwise 60/40 index/arbitrage.
- **What the evidence says is reachable:** roughly 13–17% after tax at a −25% cap (research projection, not a measurement). A −50% cap buys roughly the momentum index's own return (~22% pre-tax since 2005, before decay), **not** 40–50%. RP-02 prices each cap with our own bootstrap; RP-26 is the owner's decision.
- **Where the edge must come from:** owning the cheap factor premia tax-efficiently, plus at most one genuinely different information source. Not from weekly timing: entries are ~random (ST-04), post-entry price paths carry no information (ST-10), and stop losses are mostly market beta (ST-13).

## 2. The system we build (target architecture)

```
               ┌──────────────── CAPITAL (live, after January) ────────────────┐
               │ A. Momentum 50 index fund   B. Quality/low-vol index fund     │
               │ Ballast: arbitrage fund     weights from RP-02, fixed, yearly │
               └───────────────▲───────────────────────────────▲───────────────┘
                               │ must beat to earn capital     │ new-cash tilt ±10pp (RP-36)
   ┌──────────── CHALLENGERS (paper only, pre-registered) ─────┴──────────────┐
   │ B+ Quality-at-a-discount 12-month book (RP-35)                           │
   │ C  Company/information engine 0153 (L1 trend, L5 crash, insider/pledge)  │
   │ 0001 momentum and the blend (kept as challengers; swing → drop, RP-21)   │
   └───────────────▲──────────────────────────────────────────────────────────┘
                   │ every challenger uses the same shared layers
   ┌───────────────┴──────────── SHARED LAYERS ───────────────────────────────┐
   │ 1 Data platform: raw exchange daily + adjustment factors + known_at      │
   │ 2 Formula library: one tested function per concept, computed once        │
   │ 3 Research workbench: report card (IC, drift, cost+tax, DSR, registry)   │
   │ 4 Risk layer: hybrid R, sizing engine (tests L1–L4), vetoes, heat caps   │
   │ 5 Daily risk scan: mark-to-market, information flags, RED alerts only    │
   │ 6 Scorekeeping: excess R, active share vs Momentum 50, post-trade grade  │
   │ 7 Tax engine: lots, 12-month clock, LTCG reset, loss harvesting          │
   └──────────────────────────────────────────────────────────────────────────┘
```

**Design rules:** index funds are the default and every in-house book is a challenger that must beat its fund after tax; fixed weights beat estimated ones (forecast-combination and 1/N evidence); nothing sells within 12 months unless the reason for owning it breaks; every number is computed once and read everywhere.

## 3. Every idea, sorted

### Adopt (build now under the freeze: engineering or measurement, 0 trials)
| Idea | What | Why it survives | Task |
|---|---|---|---|
| IDEA-12 workbench, IDEA-13 recipe store, IDEA-20 formula library | One PIT data store, one tested function per calculation | Removes duplicated code and look-ahead risk; makes every January test one command | RP-07 + build |
| IDEA-26 hybrid R | R unit = max(entry − stop, ATR floor); report designed, hybrid, money and excess R | Fixes the R denominator problem (ST-12) | RP-05 |
| SYS-04 sizing engine tests L1–L4 | Rule, gap-stress, replay, shadow-forward tests | Equal rupee risk matters because stops are mostly beta (ST-13) | RP-05 |
| IDEA-27 post-trade grade | Process vs outcome on the closed calls | Tells luck from skill on the call record (ST-05) | RP-06 |
| IDEA-23 active share, IDEA-24 excess-R scorecard | How much of the book copies the index; each trade vs the index | Measures the mission directly | build |
| IDEA-28 daily risk scan | Mark-to-market, information flags, heat | A risk job; price-based exits are already killed | build |
| Research tasks | Deflated-Sharpe re-score, drawdown/return grid at −25/−35/−50%, crash correlations, after-tax model, fund comparison | Decide weights and caps from our own numbers | RP-01..04, RP-08 |

### Adapt with changes (January pre-registration; changes what gets traded)
| Idea | Change made | Task |
|---|---|---|
| STRAT-A momentum leg | Own the index fund, not in-house momentum | RP-20 |
| STRAT-B quality/low-vol | Index fund first; in-house version is a 24-month paper challenger | RP-20, RP-30 |
| Owner's hybrid-investor idea | Quality at a discount + improving fundamentals, 12-month+ hold for LTCG; stories/hype excluded | RP-35 |
| Owner's model-weighting idea | Fixed weights + new-cash tilt; grading by stock group with shrinkage; equal-weight default | RP-36 |
| STRAT-C information engine | Paper only; ≤10% if it ever passes; may double-count insider buying and earnings surprise | RP-23, RP-34 |
| IDEA-16 corroborated surprise, IDEA-18 promoter cluster buying | Inside C only; must survive the liquid slice (₹5 cr+ turnover) | RP-32 |
| IDEA-17 pledge veto, GSM/ASM veto | Exclusions on every sleeve, not alpha | RP-25, RP-31 |
| IDEA-19 crash-state scaling | Only steers new cash and the yearly rebalance (selling triggers 20% STCG) | RP-20 |
| IDEA-21 gap-adjusted loss, IDEA-25 net-expectancy gate | Only for any discretionary book that survives; removes trades, never enlarges | P2 |
| IDEA-22 tax clock | Becomes a rule of the tax engine (12-month minimum hold) | RP-04 |
| IDEA-02 reason-based exits | Exit when the thesis breaks on new information; never hold past a stop | P2 |
| IDEA-27 pre-trade grade | Hygiene only (≤10 min/week); may skip the bottom grade, never upsize | P2 |
| IDEA-14 parameter averaging | Default for any signal with a length parameter | build into library |

### Park (keep in the mind map, no work now)
IDEA-01 written predictions, IDEA-03 meta-labelling (must beat the killed selectors), IDEA-04 champion/challenger (already the design), IDEA-05 daily analyzer, IDEA-06 forced-flow calendar, IDEA-07 Indian crisis rehearsal (folds into RP-02's 2008/2020 replays), IDEA-08 abstention, IDEA-09 adviser weighting, IDEA-15 option skew (US-only evidence), index-exclusion rebound (RP-33), catalyst drift (open question 7).

### Drop
Weekly pullback swing as a capital strategy (RP-21); ERC/inverse-vol sleeve weighting; best-model-per-stock; frequent regime switching; 35%+ CAGR as a target at a −25% cap; plus everything already in the kill list (KILL-01..20).

## 4. Clean system, not dead code

### What the audit found [measured, repo main 2026-12-02]
- **~128,000 lines of Python in ~715 files.** `nq/` (the library, 80 files) is fully imported, so it is healthy.
- **About 360 scripts are run by no workflow and imported by nothing:** 265 of 270 in `pipelines/` (173 are one-off diagnostics), 65 of 94 in `scripts/`, all 29 in `diagnostics/`. Most exist to reproduce a past finding, so they are reference material, not live code, but they sit beside live code and look the same.
- **Three front-end trees:** `frontend/` (React, live on Vercel), `frontend2/` (a parallel buildless rebuild "to cut over later") and `frontend pictures/`.
- **Non-code folders mixed into the root:** `boodlebox/`, `long_horizon/` (documents only), `docs/` 14 MB, `diagnostics/` 30 MB.
- (The backend under `dashboard/backend` is started by uvicorn from the Dockerfile, so the import check does not see it; it is live.)

### The target layout
| Folder | Holds | Rule |
|---|---|---|
| `nq/` | The library: data, formulas, engine, risk, tax | Only code that live jobs or tests import; 100% under tests |
| `jobs/` | Every scheduled or live entry point | Each file is named in a workflow or the Dockerfile |
| `app/` | Backend + ONE frontend | After cut-over, the other frontend is archived |
| `research/` | Pre-registrations, findings, the workbench | Reproduction scripts live next to the finding they reproduce |
| `archive/` | Retired scripts and strategies, read-only | Kept for history; nothing imports it; CI checks that |
| `data/`, `results/`, `docs/` | As now, with one index file each | |

### Rules that keep it clean
1. **Every Python file has exactly one status:** live (in a workflow or the Dockerfile), library (imported by live code or tests), test, reproduction (linked from a finding with its reproduce command), or archived. A CI "orphan check" fails on any file that is none of these.
2. **Retire, don't comment out.** A killed strategy or idea moves to `archive/` in the same PR that records the kill.
3. **One definition per concept.** Weekly candles, beta, R, ATR and tax lots each exist once in `nq/`; duplicates are deleted when the formula library lands (IDEA-20).
4. **One front-end.** Decide `frontend/` vs `frontend2/` at January; archive the loser.
5. **Lean dependencies stay.** New tools (DuckDB, Streamlit) go in optional extras, never the engine's base install; goldens stay byte-identical.
6. **Clean-up is mechanical and reversible.** Moves are `git mv` only, tests and goldens must pass unchanged, and nothing on a live path moves without the owner's go-ahead.

## 5. Sequence
| When | What |
|---|---|
| December (freeze) | RP-02 drawdown/return grid first; RP-01 deflated re-score; formula library + PIT store; hybrid R + sizing tests; post-trade grade; repo clean-up stage 1 (inventory + orphan check in report-only mode + archive moves of pure reproduction scripts) |
| January review | Decide the drawdown cap (RP-26), adopt A + B funds with weights (RP-20), drop swing (RP-21), challengers to paper (RP-22, RP-23), vetoes (RP-25), one frontend; sign 0153/0154 |
| Q1 2027 | Pre-registered challengers: B+ quality-at-a-discount (RP-35), C engine (RP-34), group-level model grading (RP-36); orphan check switched to blocking |
| Before real money | 26 weeks of paper on the final design; broker fill capture; after-tax comparison against 60/40 at a quarterly review; SEBI and CA questions closed |

## Change log
- 2026-12-02 — Created: compiled IDEA-01..28, the deep-research report, RP-01..41 and a measured dead-code audit into one blueprint.
