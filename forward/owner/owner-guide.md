# nifty-satvik — Owner's guide (plain English)

*Written 2026-12-17 from the repo, its robots and our project notes. Read this first when you feel lost. Technical detail lives in the repo; this page is the map. Companions: `claude/system-blueprint.md` (where we are going), `claude/research-plan.md` (to-do list), `claude/record.md` (decisions so far).*

---

## 1. The whole thing in one paragraph

Your system is a **factory that runs itself on a timetable**. Robots on GitHub wake up at set times each weekday and on Saturday, download Indian market prices, run the strategies, save the results as files in the repo, and raise a red flag if something looks wrong. A website reads those results and shows them to you and to members. Claude Code (the builder) changes the factory only when you approve a change. You do three things: read one weekly summary, approve or reject changes, and make the big decisions (January review).

## 2. The seven places, and what each one is

| Place | Think of it as | What lives there | Who touches it |
|---|---|---|---|
| **GitHub** (repo `kreeshpatel/nifty-satvik`) | The factory and its filing cabinet | All code, all saved results, the history of every change | Claude Code writes; you approve |
| **GitHub Actions** | The factory's robots with alarm clocks | 12 scheduled jobs (timetable in §4) | Nobody, they run themselves |
| **Vercel** | The shop window | The website (the pages members and you see) | Updates itself automatically when a change is approved |
| **Fly.io** (Singapore) | The shop counter behind the window | The "backend": logins, recorded fills, the data the website asks for | **You** must press deploy today (until the FLY_API_TOKEN secret is added) |
| **Supabase** | The customer ledger | Member accounts and the fills they record | Nobody day to day |
| **Zerodha Kite / NSE files / price vendor** | The suppliers | Prices, surveillance lists, corporate actions | Robots fetch them; the Kite login is refreshed by a robot every morning |
| **Your laptop** | The workshop | Where the Claude Code session runs, plus a few long one-off jobs and the Fly deploy | You; this must move off the laptop by 12-30 |

And two places that are **ours, not the factory's**:
- **This Claude project** ("nifty sat"): the brainstorm chat, the prompting chat and four notes (this guide, blueprint, research plan, record).
- **The one Claude Code session**: the builder. It cannot see this project, so everything it must know goes in the prompt or in `forward/` files in the repo.

## 3. The strategies: what is running and what each is for

"**Live**" = calls published on the website. "**Paper**" = pretend money, recorded forward to prove or disprove it. "**Shadow**" = runs silently next to a live rule to compare. "**Research**" = being designed or tested, not running.

| # | Strategy (repo name) | What it does, simply | Status | Where it is heading |
|---|---|---|---|---|
| 1 | **Weekly swing** (Bhanushali pullback, "swing", the call cards) | Every Saturday finds midcap stocks in an uptrend that dipped, publishes a buy zone, stop and target | **Live calls** on the website; paper ₹10L book | Its own pre-agreed kill test fired on 12-08 (net Sharpe −1.30 on the ₹10L book). Entries test as random. Recommendation: stop publishing at the January review, keep as paper |
| 2 | **Core allocator D1** (fund core) | Holds index funds: 20% Midcap150 Momentum 50 fund, 20% Midcap 150 fund, 60% arbitrage fund | **Paper**, daily since 2026-12-07 | The most likely real-money design. Weights are provisional until January |
| 3 | **60/40 benchmark** | 60% momentum index fund / 40% arbitrage fund | **Paper** record since 2026-11-27 | The yardstick everything must beat after tax |
| 4 | **0001 momentum** | Buys the strongest midcaps, rebalances | **Paper**; monthly version starts Jan 2027 | Does not beat the index fund after tax; stays a challenger |
| 5 | **Blend** (swing × low-volatility) | Mixes the swing book with a low-volatility book | **Paper**, watched | Lost all 28 test windows to a simple mix; challenger only |
| 6 | **Breadth-50** | Three paper versions of a broad-market book | **Paper**, watched | Observation only |
| 7 | **Company engine 0153** | Uses quarterly results (earnings trend, surprise, crash risk) to pick stocks | **Research**: data ready (2,215 companies), test harness built, plan **unsigned** | You sign or reject it in January; it is the only candidate for real "edge" |
| — | **Helpers, not strategies** | Daily risk scan, sizing engine, pre-trade grade, informed judge (an AI reading each card), market-sentiment log, prediction ledger, corporate-action checker | **Report-only / shadow** | They watch and record; none of them changes a trade |

**Headline numbers you should know** (from our tests, after tax, long history 2006–26): a fund-only design earns about **12.0% a year if you accept a −25% bad-year fall, 13.9% at −35%, 16.6% at −50%**, with ±7–11 points of real uncertainty. No in-house strategy has yet beaten the plain index funds after tax.

## 4. The daily and weekly timetable (India time)

| When (IST) | Robot | What it does |
|---|---|---|
| Weekdays 06:15 | Kite refresh | Renews the Zerodha market-data login |
| Sun–Fri 09:00 | Watchdog | Checks yesterday's jobs actually ran |
| Weekdays 16:15 | Daily monitor | Re-prices the swing cards, flags stop/target touches |
| Weekdays 16:30 | Shadow scan | Silent daily scan to compare with the weekly one |
| Weekdays 18:30 | Forward wall | Steps the momentum paper books forward |
| Weekdays 19:00 | Surveillance | Downloads NSE's watch lists (ASM/GSM, price bands) |
| Weekdays 19:45 | Risk scan + core book | Marks every position, raises RED issues, updates the fund-core paper book |
| **Saturday 18:00** | **Weekly scan** | New call cards, stop/exit updates, 60/40 record, then the **weekly owner brief**, the informed judge and the shadow record |
| Monday 09:00 | Research scout | Collects new research ideas for review |
| Every change | CI (checks) | Runs ~170 test files before any change is merged |

## 5. How a change happens (the workflow)

1. **You say what you want, in plain words**, in either chat.
2. **I turn it into a precise prompt** for Claude Code.
3. **You paste it** into the one Claude Code session.
4. **Claude Code builds it on a side copy** and opens a **PR** (a proposed change, numbered like #305). The checks run.
5. **You paste Claude Code's report back to me.** I check it against the repo and tell you "merge", "don't merge" or "fix first", and why.
6. **You say "merge"** to Claude Code. The website updates itself; the backend needs a Fly deploy.
7. I log it in `claude/record.md`.

Rule that protects you: **nothing that changes a live call, stop, size or fill happens without your explicit go-ahead.**

## 6. Your job, in about one hour a week

- **Sunday:** read the **weekly owner brief** (owner page on the website, also posted as a GitHub issue). Look for anything marked **RED**. If there is one, paste it to me.
- **When Claude Code reports:** paste the report to me and say merge or not based on my reply.
- **Owner-only tasks open now:** add the `FLY_API_TOKEN` secret (makes backend deploys automatic), SEBI lawyer question, CA tax questions, January decisions.

## 7. Words you will see

| Word | Meaning |
|---|---|
| Repo | The project's folder on GitHub, with full history |
| Commit | One saved change |
| Branch | A side copy where a change is built before joining the main copy |
| PR (pull request) | A proposed change waiting for approval, numbered #… |
| Merge | Approving a PR so it joins the main copy |
| Main | The official copy everything runs from |
| CI / checks | Automatic tests that must pass (green) before merging; red = something broke |
| Workflow / cron | A robot and its alarm-clock schedule |
| Deploy | Copying the latest code onto a server so it is live |
| Backend / frontend | The server behind the website / the pages you see |
| Live / paper / shadow / research | See §3 |
| R | Profit or loss measured in units of the risk taken (−1R = lost exactly what you planned to risk) |
| Hybrid R | Our fairer version of R that does not explode when a stop is very tight |
| p95 drawdown | A fall from a peak that is worse than 95% of simulated bad periods; our risk yardstick |
| Pre-registration | Writing the test and its pass/fail rule down before running it, so we cannot fool ourselves |
| Kill test | The pre-agreed result that stops a strategy |
| TRI | Total-return index: the index including dividends |

## 8. What is messy today, and the fix

| Problem | Fix | Status |
|---|---|---|
| Backend deploy depends on you and your laptop | Add `FLY_API_TOKEN`; a robot deploys after every merge | Waiting on you |
| Claude Code and long jobs run on your laptop | Move research jobs to GitHub Actions (BUILD 8) before 12-30 | To prompt |
| ~360 old scripts sit beside the live code | Archive them (repo clean-up RP-09, stage 2) | Stage 1 (inventory) done |
| Two website folders (`frontend`, `frontend2`) | Keep the live one, archive the other at January | January |
| Too many paper books to follow | After January: run only the fund core, the benchmark and at most two challengers | January |
| You cannot see everything in one place | Owner page shows every strategy with a status light, linked from the weekly brief | To prompt |

## Change log
- 2026-12-17 — Created from repo main (cc54825), its 15 workflows and the project record.
