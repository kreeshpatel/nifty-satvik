# nifty-satvik — Swing trading desk design

*Written 2026-12-17. The desk = everything that happens to a trade from signal to journal: news, entry, size, risk, exit, review. Built as strategy-agnostic machinery, so it serves whichever strategy survives the January review (swing on paper, the company engine 0153, or a later challenger). Companions: `claude/owner-guide.md`, `claude/testing-workflow.md`.*

---

## 1. Two facts that shape the design

1. **Exits are not "wait for target or stop".** The live rule already books 40% at +2R (resting limit), 40% on a blow-off top (armed at 2.5R), and trails the last 20% on a weekly close below the 44-week average; a weekly close below the stop exits everything (`forward/specs/swing_live.md` §8).
2. **A daily chart-based "sell or hold" rescan has been tested twice and does not help.** After entry, the price path carries no forward information (F0117: day-10 strength vs the rest of the trade −0.029, zero or negative in 6 of 6 years), and a profit-lock ratchet cut CAGR (F0148). So the daily review watches **risk and information**, not chart wiggles. What can legitimately change an exit day to day is **new information** (results miss, pledge invocation, surveillance stage, corporate action) — that is IDEA-02, to be pre-registered and tested in January.

And one about the strategy itself: the swing book's own kill test fired on 2026-12-08 and it trails the fund core after tax. The desk is still worth building because every future active strategy needs it, but the swing book stays on paper until something earns capital.

## 2. The desk, module by module

| # | Module | What it does | Runs | Cost | Status today |
|---|---|---|---|---|---|
| 1 | Signal scan | Finds candidates, prints buy zone, stop, target | Saturday 18:00 IST, code | Free (GitHub Actions) | Live |
| 2 | Pre-trade refusals | Blocks GSM, ASM-LT ≥ 2, BE/T2T, upper-locked fills | With the scan, code | Free | Live since 12-05 |
| 3 | Pre-trade grade | Scores each candidate on 7 fixed factors; may only skip the bottom grade | With the scan, code | Free | Shadow (display off); no selection signal yet |
| 4 | Sizing | Shares = 1% of equity ÷ hybrid R unit, capped at 20% notional and liquidity | With the scan, code | Free | Shadow since 12-03; making it live is an owner go-ahead |
| 5 | Position book | One ledger: every open position, fills, tranches, stop, R | Daily, code | Free | Live (issued calls + paper book) |
| 6 | Daily position review | Marks every position; shows stop distance, open hybrid R, which exit stage is armed; RED/AMBER flags | Weekdays 19:45 IST, code | Free | Live as the EOD risk scan; add the exit-stage column |
| 7 | News and filings reader | For **held names only**, fetches new exchange filings; an AI reads only the new ones and classifies them (results beat/miss, pledge, fraud/regulatory, order, other) and whether the trade's reason is broken | Weekdays after close; AI only when a filing appears | Small: cheapest model, held names only (~5–10), hard daily call cap, results cached | **Missing**; blocked on a reachable announcements source (NSE's announcements API and BSE refuse GitHub robots; archives host works for board meetings and record dates) |
| 8 | Exit engine | Executes the pre-stated exits (stop, +2R, blow-off, trail). Information exits (module 7) only raise RED to you until IDEA-02 passes its test | Daily/weekly, code | Free | Live for price exits; information exits = alert only |
| 9 | Journal and grader | After exit: process score, outcome split (market / sector / stock / gap / slippage), luck vs skill | On exit, code | Free | Built (RP-06); make it run on every close |
| 10 | Desk page | One owner screen: positions, exit stage, flags, news lines, size, week's decisions | Website, admin-only | Free | Partly (owner brief, admin risk scan); merge into one page |

**Cost rule:** every number (price, R, size, stop, drawdown) is computed by code, never by an AI. The AI is used only to read text (filings, news) and only when something new appears for a stock you hold. That keeps the bill to cents a day, not a model running per position. [inferred]

## 3. Build order (each step is one PR, tested, nothing live without your go-ahead)

1. **Source probe:** find an announcements feed the robots can reach (NSE archives, RSS, BSE via the Fly machine #269). Without this, module 7 cannot exist.
2. **Exit-stage column** in the daily review (module 6) + journal on every close (module 9). Display only.
3. **Filings reader** (module 7) in report-only mode: writes classifications to a file, raises RED on thesis-breaking events, with a hard AI call cap and a cost log.
4. **Desk page** (module 10) combining brief, risk scan and news lines.
5. **January:** pre-register IDEA-02 (information exits) and the sizing switch; test them on the ladder; only then can either act on trades.

## 4. How the thinking agent and the working agent run together

PR #309 ("Owner mode") puts both inside the one Claude Code cloud session: the **lead-quant** subagent plans every request and reviews every result from a fresh context; the main session builds and tests. You talk only to Claude Code in plain words and receive a 15-line verdict with a merge recommendation; you no longer paste reports into this chat. This chat stays available for an outside second opinion on big decisions.

## Change log
- 2026-12-17 — Created: 10-module desk, current status of each, cost rule, build order, two-agent arrangement.
