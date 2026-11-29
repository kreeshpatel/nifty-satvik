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
