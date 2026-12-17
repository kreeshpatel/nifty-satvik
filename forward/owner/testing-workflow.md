# nifty-satvik — Strategy testing workflow ("the proving ladder")

*Written 2026-12-17. How any strategy idea is proven or killed, step by step, and how each step plugs into the system. Companions: `claude/owner-guide.md` (what each part is), `claude/research-plan.md` (to-do list), `claude/system-blueprint.md` (target design). Built from what the repo already has; the new part is joining it into one ladder with one list.*

---

## 1. The idea in one sentence

Every strategy climbs the same **seven-step ladder**. It can only move up when it passes a test that was **written down before** the step started, and it can be **killed at any step**. Most ideas should die early and cheaply; only a survivor of every step gets real money, and then only in small amounts first.

## 2. The ladder

| Step | Name | What happens | Pass to move up (written before the step) | Who acts | Where it lives / what runs it | Typical time |
|---|---|---|---|---|---|---|
| 0 | **Idea** | An idea is parked with its economic reason ("who is on the other side, and why do they lose?") | Has a reason; not already killed (program-laws, mind map KILL list); data exists | Anyone (you, me, research scout) | Mind map ideas; `forward/strategy_lab/registry.yaml` as a DRAFT entry | Days |
| 1 | **Spec + signature** | Rules, parameter ranges, universe, costs, tax, benchmark and the kill test are fixed in writing | Spec complete, no blanks; **you sign it**. Signing adds 1 to the lifetime trial count | **You sign**; I review; Claude Code drafts | `registry.yaml` entry → `status: SIGNED`, `signed_by`, `signed_on` | 1–2 weeks |
| 2 | **Build + prove the code** | The strategy is coded, then rebuilt independently from the spec alone | Two independent builds agree on ≥ 95% of trades; known anchor numbers reproduce; no-peek, split-proof and data checks pass | Claude Code (builder + a separate fresh builder) | Engine code in `nq/`; tests in CI | 1–3 weeks |
| 3 | **Historical test** (development window, to 2024-06 only) | Run on past data, after costs and tax, against the benchmark | Deflated Sharpe at lifetime trial count ≥ 0.95; beats the benchmark after tax; p95 weekly drawdown within the cap; parameter plateau (±10/20% does not flip the result); overfitting probability (PBO) < 35%; low correlation to momentum if it claims to diversify | Claude Code runs; **I verify against the repo**; you read a one-page verdict | Workbench report card → a `research/findings/NNNN-*.md` file | 1–2 weeks |
| 4 | **Sealed holdout** (2024-07 to 2026-06, read once) | The untouched recent years are opened one time | Same pass rule as step 3, stated before opening; counts as a sealed open | Claude Code runs; you approve the opening | Holdout guard in the lab; sealed-open counter | 1 day |
| 5 | **Forward paper** | Runs on live data with pretend money, appended weekly, never rewritten | Read once at 52 weeks, not before 26: kill if deflated Sharpe < 0.95 and excess return not clearly above zero; kill at any time if weekly drawdown passes −25% | Robots run it; you read it in the weekly brief | A paper book + `forward/records/`; GitHub Actions schedule | **26–52 weeks** |
| 6 | **Real money, in stages** | PILOT ₹2,00,000 → SCALE ₹5,00,000 → FULL ₹20,00,000 | 26 weeks at each stage with the same kill test; capital governor 0154 (≥ 40 closed trades before allocation, ≤ 50% of capital per strategy); changes only at quarterly reviews | **You** place money; robots track it | Broker fills recorded; owner page | 26 weeks per stage |
| ✕ | **Retired** | Killed at any step | — | Claude Code | Finding written; mind map KILL entry; code moved to `archive/` in the same change (no dead code) | Same day |

**Honest timing:** a good idea signed in January reaches PILOT money no earlier than about **9–15 months** later (build and tests ~1–2 months, then 26–52 weeks of paper). That is the price of not fooling ourselves.

## 3. How the ladder connects to the whole system

- **One list rules everything.** `forward/strategy_lab/registry.yaml` gets a `stage` field (0–6 or retired) and links to its spec, finding, paper book and kill test. Today the same information is spread over ~20 pre-registration files, 94 findings and several paper books; the registry becomes the index to all of them.
- **Robots read the list.** A strategy at step 5 or 6 is picked up automatically by the scheduled jobs; nothing at step 0–4 can touch a live path (CI blocks it).
- **You see the ladder.** The weekly owner brief and the owner page get a "Strategy ladder" section: each strategy, its step, the date it moved, and the next decision date. A step change raises a GitHub issue for you.
- **The shared layers are reused, never rebuilt per strategy:** the data store and formula library (prices, adjustments, known-at times), the sizing engine and hybrid R, the cost and tax engine, the daily risk scan. A strategy is only its rules; everything else is common.
- **Counts are automatic.** Signatures, sealed opens and the lifetime trial count are read from the registry and the ledger, so the deflated-Sharpe hurdle can't be argued down.
- **Killing is cheap and clean.** A kill writes the finding, adds the KILL line, moves the code to `archive/` and removes the robot schedule in one change.

## 4. Where today's strategies sit on the ladder

| Strategy | Step today | Next gate |
|---|---|---|
| Fund core D1 (index funds + arbitrage) | 5 (paper since 2026-12-07) | January: sign weights (RP-20/26); then PILOT with real money in stages |
| 60/40 benchmark | 5 (paper since 2026-11-27) | Yardstick only, no promotion |
| Weekly swing | 5, kill test **fired** 2026-12-08 | January review → retired (keep the record) |
| 0001 momentum (monthly version) | 5 from Jan 2027 | 52-week read; must beat the momentum fund after tax |
| Blend, breadth-50 | 5 (watched) | Recommend retire at January (blend lost 28/28 windows) |
| Company engine 0153 | 1, unsigned (harness built = part of step 2) | Your signature in January |
| 18 strategy-lab drafts (SL-01..18) | 0–1, none signed | Pick at most 2–3 to sign in January; each signature costs a trial |
| Quality-at-a-discount (RP-35), group model grading (RP-36) | 0 | Spec in January if you want them |

## 5. Gaps to fix so the ladder actually works

| Gap | Fix | Allowed before January? |
|---|---|---|
| Registry has no `stage` field or links | Add `stage`, `spec`, `finding`, `paper_book`, `kill_test`, `next_decision` fields; back-fill the strategies above | Yes (documentation) |
| No single owner view of the ladder | "Strategy ladder" section in the weekly brief and owner page | Yes (display only) |
| Independent re-build is a rule but not a gate (the December clean-room check matched only 27% of trades) | Step 2 requires ≥ 95% trade agreement before any step-3 number counts | Yes (test tooling) |
| CI does not stop a step 0–4 strategy reaching a live path | CI check: only registry entries at step ≥ 5 may be scheduled | Yes |
| `CLAUDE.md` still names the 70/30 blend as the target system | Update after the January review to the fund core + challengers | January (owner decision) |
| Many paper books with no promotion or retirement date | Every step-5 entry gets a read date (26 and 52 weeks) in the registry | Yes |

## Change log
- 2026-12-17 — Created: seven-step proving ladder joined to the registry, robots, weekly brief and shared layers; current placement of every strategy; six gaps.
