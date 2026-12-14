/**
 * Issued-calls record — pure display logic for the Research page (no React, so it is unit-tested).
 * Source rows: GET /api/signals/issued-calls → results/issued_calls.json (scripts/issued_calls.py).
 *
 * States: WINDOW_OPEN (this week's buy window is still open) · FILLED (bought, still held) ·
 * NOT_FILLED (window closed with no fill; carries not_filled_reason) · EXITED (bought and sold).
 * A row with corporate_action_pending shows "Corporate action pending" instead of a return and is
 * left out of every average. Averages are over FILLED + EXITED rows only.
 */

export const STATE = { WINDOW_OPEN: 'WINDOW_OPEN', FILLED: 'FILLED', NOT_FILLED: 'NOT_FILLED', EXITED: 'EXITED' };

export const REASON_LABEL = {
  outside_band: 'Price stayed outside the band',
  no_chase_breached: 'Opened above the no-chase limit',
  seats_full: 'No free capital',
  guard_refused: 'Refused by a guard',
  open_at_or_below_stop: 'Not filled: open at or below stop',
  pretrade_refused: 'Not filled: surveillance / trade-to-trade / upper-limit lock',
  filled_then_erased: 'Filled, then lost when the ledger was rebuilt',
  published_after_window: 'Published after its buy window closed',
  signal_withdrawn: 'Signal withdrawn: the data vendor removed the bar behind it',
  unknown: 'Reason not recorded',
};

const EXIT_LABEL = {
  stop: ['Stopped out', 'down'],
  stop_part: ['Partial profit, then stopped', 'warn'],
  sma_break: ['Trend-break exit', ''],
  target: ['Target hit', 'up'],
  targets: ['Target hit', 'up'],
  pattern: ['Blow-off exit', 'up'],
  time: ['Time exit', ''],
  eos: ['Time exit', ''],
};

const num = (v) => (v == null || v === '' || Number.isNaN(Number(v)) ? null : Number(v));

/** "In ₹10L book" cell: Yes / No, or — when the record does not say. */
export const bookLabel = (v) => (v === true ? 'Yes' : v === false ? 'No' : '—');

/**
 * The ₹10L closed trades for this call whose exit is not on record (results/paper_trades_10l.jsonl keeps them
 * with exit = null rather than dropping or guessing). The page says "Exit not recorded" for each.
 */
export const unrecordedExits = (r) => (r.book_10l || []).filter((t) => !t.exit_recorded);

export const isFilled = (r) => r.state === STATE.FILLED || r.state === STATE.EXITED;

/** Whether the row's return may be shown and averaged. */
export const hasReturn = (r) => isFilled(r) && !r.corporate_action_pending;

/** [label, tone] for the Outcome tag. */
export function outcome(r) {
  if (r.state === STATE.WINDOW_OPEN) return ['Window open', 'acc'];
  if (r.state === STATE.NOT_FILLED) return ['Not filled', ''];
  if (r.corporate_action_pending) return ['Corporate action pending', 'warn'];
  if (r.state === STATE.FILLED) return ['Open', 'acc'];
  return EXIT_LABEL[r.exit_reason] || [r.exit_reason || 'Closed', ''];
}

/**
 * What the return cells say. kind: 'value' (show price/total numbers), 'note' (show text instead).
 */
export function returnCell(r) {
  if (r.state === STATE.WINDOW_OPEN) return { kind: 'note', text: 'Window open' };
  if (r.state === STATE.NOT_FILLED) return { kind: 'note', text: REASON_LABEL[r.not_filled_reason] || REASON_LABEL.unknown };
  if (r.corporate_action_pending) return { kind: 'note', text: 'Corporate action pending' };
  return { kind: 'value', price: num(r.price_return_pct), total: num(r.total_return_pct) };
}

const mean = (a) => (a.length ? a.reduce((s, v) => s + v, 0) / a.length : null);

/** Headline stats, computed from rows (never trusted from a stale summary). */
export function summarize(rows) {
  const all = rows || [];
  const filled = all.filter(isFilled);
  const notFilled = all.filter((r) => r.state === STATE.NOT_FILLED);
  const scored = filled.filter(hasReturn);
  const pick = (k) => scored.map((r) => num(r[k])).filter((v) => v != null);
  const decided = filled.length + notFilled.length;
  return {
    issued: all.length,
    filled: filled.length,
    open: all.filter((r) => r.state === STATE.FILLED).length,
    exited: all.filter((r) => r.state === STATE.EXITED).length,
    notFilled: notFilled.length,
    windowOpen: all.filter((r) => r.state === STATE.WINDOW_OPEN).length,
    caPending: filled.filter((r) => r.corporate_action_pending).length,
    fillRate: decided ? (filled.length / decided) * 100 : null,
    avgPrice: mean(pick('price_return_pct')),
    avgTotal: mean(pick('total_return_pct')),
    avgR: mean(scored.filter((r) => r.state === STATE.EXITED).map((r) => num(r.r_multiple)).filter((v) => v != null)),
    nAveraged: scored.length,
  };
}

/** Newest issue first; inside a week, by symbol. */
export const sortRows = (rows) => [...(rows || [])].sort((a, b) =>
  String(b.issued_date).localeCompare(String(a.issued_date)) || String(a.ticker).localeCompare(String(b.ticker)));

export const FILTERS = [
  ['all', 'All'], ['open', 'Open'], ['exited', 'Exited'], ['not', 'Not filled'], ['window', 'Window open'],
];

export function matchesFilter(r, view) {
  if (view === 'open') return r.state === STATE.FILLED;
  if (view === 'exited') return r.state === STATE.EXITED;
  if (view === 'not') return r.state === STATE.NOT_FILLED;
  if (view === 'window') return r.state === STATE.WINDOW_OPEN;
  return true;
}

// ── Research design (2026-11-29): this week's calls, status chips, the two record panels ─────────────

/** Today's date in India (YYYY-MM-DD): the window's sessions are NSE dates. */
export const todayIST = (now = new Date()) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);

/**
 * NSE sessions left in the buy window, today included (the record lists the window's sessions from the NSE
 * calendar, so holidays are already out). null when the record does not list them.
 */
export function sessionsLeft(r, today = todayIST()) {
  if (!Array.isArray(r.window_sessions)) return null;
  return r.window_sessions.filter((d) => d >= today).length;
}

/** This week's calls: every WINDOW_OPEN row, by symbol. */
export const thisWeek = (rows) => (rows || []).filter((r) => r.state === STATE.WINDOW_OPEN)
  .sort((a, b) => String(a.ticker).localeCompare(String(b.ticker)));

export const NF_SHORT = { outside_band: 'outside band', no_chase_breached: 'no-chase', seats_full: 'no capital', guard_refused: 'guard', open_at_or_below_stop: 'open ≤ stop', pretrade_refused: 'pre-trade check', filled_then_erased: 'filled, then lost', published_after_window: 'published late', signal_withdrawn: 'signal withdrawn', unknown: 'reason unknown' };

export const CHIP_TIP = {
  ca: 'Frozen for a corporate-action review (a bonus, split or demerger the price feed may not have adjusted). Left out of every average until it is resolved.',
  quarantine: 'This week the price feed for this name failed our data checks. No new entry is taken from it until the data heals.',
  exit: 'The ₹10L book closed this trade, but its exit could not be matched in the archives. It is kept without an exit rather than guessed.',
  not_filled: {
    outside_band: 'No session in the buy window opened inside the band.',
    no_chase_breached: 'Every in-band open was more than 20% above the 44-week average (the no-chase rule).',
    seats_full: 'The book had no free capital in the buy window.',
    guard_refused: 'An open qualified, but a guard refused the fill (index membership, a data quarantine, or a restated week).',
    open_at_or_below_stop: 'Every qualifying open was at or below the card’s stop, so the fill would have started already stopped out.',
    pretrade_refused: 'A pre-trade check refused the fill: GSM, long-term ASM stage II+, the trade-to-trade segment, or a session that opened locked at the upper price limit.',
    filled_then_erased: 'The call did fill. A later rebuild of the ledger dropped the trade, so its outcome is not recorded.',
    published_after_window: 'The call was first published after its buy window had closed, so nobody could act on it.',
    signal_withdrawn: 'The data vendor later removed the price bar this signal was built on.',
    unknown: 'The records do not settle why this call was not filled.',
  },
};

/**
 * Status chips for a row: [{ key, label, tip, tone }]. "Exit not recorded" appears only when the ₹10L
 * fields are present (owner view).
 */
export function statusChips(r) {
  const out = [];
  if (r.state === STATE.NOT_FILLED) {
    const reason = r.not_filled_reason || 'unknown';
    // short label; the full reason is the tooltip (long labels overflowed the cell)
    out.push({ key: 'nf', label: `Not filled: ${NF_SHORT[reason] || NF_SHORT.unknown}`,
      tip: r.not_filled_detail || CHIP_TIP.not_filled[reason] || CHIP_TIP.not_filled.unknown, tone: '' });
  }
  if (r.corporate_action_pending) out.push({ key: 'ca', label: 'Corporate action pending', tip: CHIP_TIP.ca, tone: 'warn' });
  if (r.vendor_data_quarantined) out.push({ key: 'q', label: 'Vendor data quarantined', tip: CHIP_TIP.quarantine, tone: 'warn' });
  if (r.excluded === 'partial exits unrecorded (open)') out.push({ key: 'pu', label: 'Partials unrecorded', tip: 'This open call may have booked partial exits that the ledger does not record. It is left out of the averages until the scan records every tranche.', tone: 'warn' });
  if (r.excluded === 'outcome not recorded') out.push({ key: 'ol', label: 'Outcome not recorded', tip: 'This call filled. Its price history was later cut by the data vendor, so no exit or current value can be rebuilt. It counts as filled and is left out of every average.', tone: 'warn' });
  if (r.book_10l_exit_unrecorded || unrecordedExits(r).length) out.push({ key: 'x', label: 'Exit not recorded', tip: CHIP_TIP.exit, tone: 'warn' });
  return out;
}

/**
 * "Call record" panel: every card acted on inside the band. Average return over filled calls (as the
 * headline), win rate over closed calls with a return (price return > 0).
 */
export function callRecordStats(rows) {
  const s = summarize(rows);
  const closed = (rows || []).filter((r) => r.state === STATE.EXITED && hasReturn(r))
    .map((r) => num(r.price_return_pct)).filter((v) => v != null);
  return {
    calls: s.filled, avgReturn: s.avgPrice, open: s.open, closed: s.exited, nAveraged: s.nAveraged,
    winRate: closed.length ? (closed.filter((v) => v > 0).length / closed.length) * 100 : null,
    wins: closed.filter((v) => v > 0).length, nClosedScored: closed.length,
  };
}
