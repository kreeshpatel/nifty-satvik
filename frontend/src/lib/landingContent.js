/** Reviewed landing copy and fallback data (moved out of LandingV3, 2026-11-05). Compliance
 * wording here is load-bearing: change it only with the owner. Rewritten 2026-12-16 (owner: "fix the P0s", audit
 * docs/audits/2026-12-16_frontend_ux_audit.md) so every rule described matches forward/specs/swing_live.md. Figures come from
 * GET /api/landing-stats; FALLBACK is the reviewed copy shown only when the API is down. */
export const FALLBACK = {
  backtest: { cagr_pct: 24.7, sharpe: 1.13, win_rate_pct: 59.2, total_trades: 255,
    max_drawdown_pct: -42.4, mult: 8.11, dsr: 0.894, period: '2017–2026' },
  live: { since: '2026-06-30' },
  yearly_returns: [
    { year: '2017', net_pct: 31.8, partial: true }, { year: '2018', net_pct: 11.6 },
    { year: '2019', net_pct: 30.8 }, { year: '2020', net_pct: 11.4 }, { year: '2021', net_pct: 34.5 },
    { year: '2022', net_pct: 34.8 }, { year: '2023', net_pct: 66.5 }, { year: '2024', net_pct: 9.9 },
    { year: '2025', net_pct: -13.0 }, { year: '2026', net_pct: 31.3, partial: true },
  ],
  // Exact per-exit-year figures from research/exports/bhanushali_weekly_rank_0094_trades.csv
  // (same helper as /api/backtest/bhanushali). Fallback only; the API serves the live copy.
  yearly_r: [
    { year: '2017', trades: 8, win_rate: 87.5, total_r: 6.49 },
    { year: '2018', trades: 28, win_rate: 50.0, total_r: 13.43 },
    { year: '2019', trades: 21, win_rate: 81.0, total_r: 16.58 },
    { year: '2020', trades: 37, win_rate: 48.6, total_r: 8.68 },
    { year: '2021', trades: 26, win_rate: 61.5, total_r: 17.61 },
    { year: '2022', trades: 33, win_rate: 54.5, total_r: 14.76 },
    { year: '2023', trades: 22, win_rate: 86.4, total_r: 21.84 },
    { year: '2024', trades: 34, win_rate: 50.0, total_r: 12.23 },
    { year: '2025', trades: 28, win_rate: 39.3, total_r: -7.57 },
    { year: '2026', trades: 18, win_rate: 77.8, total_r: 18.65 },
  ],
  equity_bt: [
    { t: '2017-01', s: 99.1,  b: 100.0 }, { t: '2018-01', s: 140.6, b: 109.3 },
    { t: '2019-01', s: 152.9, b: 102.8 }, { t: '2020-01', s: 210.4, b: 113.9 },
    { t: '2020-04', s: 174.2, b: 92.9 },  { t: '2021-01', s: 219.2, b: 132.0 },
    { t: '2022-01', s: 297.9, b: 176.1 }, { t: '2023-01', s: 383.6, b: 178.4 },
    { t: '2024-01', s: 666.6, b: 238.7 }, { t: '2024-07', s: 827.2, b: 285.3 },
    { t: '2025-04', s: 604.1, b: 268.5 }, { t: '2026-06', s: 811.5, b: 283.9 },
  ],
};

export const STEPS = [
  ['Scan', 'Every Saturday evening we rebuild the weekly book from point-in-time prices across the Nifty 500 large- and mid-cap universe, using only completed weeks. No lookahead.'],
  ['Find', 'A setup is a strong week that pulls back to a rising long-term average and closes above it. The exact rule is frozen — fixed before the paper record began, never re-fitted since.'],
  ['Rank', 'The week’s setups are ranked against each other on relative strength. Only the top five become calls. Some weeks there are fewer; occasionally none.'],
  ['Plan', 'Each call ships as a complete plan — a buy band, a stop, a first target and the exit rules — with a size set from a fixed risk budget and capped at 20% of capital in one name.'],
];

export const PLAN_PARTS = [
  ['Ranked, then cut to five', 'Setups are ranked against each other every week; only the five strongest are published as calls.'],
  ['Entry, stop, target', 'Concrete prices — a buy band for the week, a stop under the signal week’s low (never more than 10% away) and a first target at twice the risk — not “buy at CMP”.'],
  ['Position size', 'Scaled to your account and capped so risk per trade stays bounded. You place the order yourself and record the fill you actually got.'],
  ['Exit logic', 'A rule for every share: 40% at the first target, 40% on an exhaustion week once the trade is well up, and the last 20% when a weekly close breaks the long-term average. The stop exits everything. There is no time limit.'],
];

export const IS = [
  ['Relative strength', 'Each week’s setups are ranked against each other; only the strongest five clear the bar.'],
  ['Asymmetry by construction', 'The stop caps each loss, while winners keep running on the exit rule — so a few large wins carry the book, and most trades can lose.'],
  ['Restraint', 'Most weeks bring only a few new calls. Not trading the marginal setups is part of the design.'],
];

export const ISNT = [
  ['Not a direction oracle', 'About 59% of trades won in the 2017–2026 backtest. The live paper record since mid-2026 is weaker — fewer than half have won so far — and members see it in full. Neither promises that any single stock goes up.'],
  ['Not AI sector rotation', 'It doesn’t decide which sector leads. That layer is still in shadow research, graded before it can touch a trade.'],
  ['Not a guarantee', 'Backtests flatter, the drawdown is deep, some years are flat, and the live record is still being earned.'],
];

export const FAQ = [
  ['Is Nifty Satvik SEBI-registered?', 'No. Nifty Satvik is not a SEBI-registered investment advisor or research analyst. We publish research and decision-support signals — not personalised investment advice — and we never manage your capital. Every order is placed by you, in your own broker account.'],
  ['Do I need a Zerodha Kite account?', 'No. Nifty Satvik does not connect to your broker and does not place orders. You read the plan here and place every order yourself, in whatever broker you already use, then record what you actually filled so the track record reflects your trades rather than ours.'],
  ['What’s the minimum capital to start?', 'There’s no hard floor, but we recommend ₹2,00,000 minimum. Position sizes scale with your equity, and small accounts have trouble respecting stops on higher-priced names like NESTLEIND or BAJFINANCE.'],
  ['How is this different from a Telegram tip channel?', 'Three differences. (1) Every signal has explicit entry, stop, and target — no “buy at CMP”. (2) Every call comes from one frozen rule, tested on 2017–2026 history before the paper record began — no “this stock looks good”. (3) Every trade is logged with timestamps, fills, and P&L — no screenshots, no selective memory.'],
  ['What does it cost?', 'Nothing today. Nifty Satvik is private and invite-only — not a paid subscription. You keep your own broker account; we don’t charge a fee or manage your money. Revoke access anytime — your journal and track-record data stay readable.'],
  ['What happens in a quiet or falling market?', 'The book is rescored once a week, on Saturday evening. Some weeks bring one or two new calls, occasionally none, and the app says so plainly. Weekday closes only re-price what you already hold. Patience is part of the design.'],
];

export const METHOD = [
  ['Frozen, then tested forward', 'The rule was fixed before the paper record began and is not re-fitted to recent results. The forward record, not the backtest, is the test.'],
  ['Costs are baked in', 'Brokerage and STT are modelled into every backtested trade. The numbers you see are after costs, not before.'],
  ['The live record is the judge', 'Backtests can flatter. Live trading began recently and the forward record only grows — that’s the test we hold ourselves to.'],
  ['We kill our own ideas', 'Every research idea is pre-registered with a pass/fail bar before we see results. Most get killed. Only what survives reaches your dashboard.'],
  ['Survivorship-corrected', 'The backtest universe is reconstructed from historical index membership and puts delisted and merged names (Yes Bank, Suzlon, Jet Airways) back in — it can’t quietly keep only the winners.'],
  ['One codebase, no skew', 'A single source of truth computes the features for both the backtest and the live signal. What we measure is what we serve.'],
];

export const ACCESS = [
  ['No subscription', 'No monthly plan, no paywall. Access is granted, not purchased.'],
  ['Your account, your orders', 'We never connect to your broker, place an order, or hold your capital. You trade your own account and tell us what filled.'],
  ['Small by design', 'Onboarded in small batches, so the dashboard stays fast and the feedback loop stays real.'],
  ['Leave anytime', 'Nothing to disconnect, because nothing was connected. Your journal and track-record data stay readable.'],
];
