import { outcome, returnCell, summarize, sortRows, matchesFilter, hasReturn, bookLabel, unrecordedExits } from './issuedCalls';

test('a ₹10L trade with no exit on record is surfaced, never dropped', () => {
  const r = { book_10l_held: true, book_10l: [
    { trade_id: 'X:2026-09-14', entry_date: '2026-09-14', exit_recorded: false, exit_price: null },
    { trade_id: 'X:2026-09-15', entry_date: '2026-09-15', exit_recorded: true, exit_price: 95 },
  ] };
  expect(unrecordedExits(r).map((t) => t.trade_id)).toEqual(['X:2026-09-14']);
  expect(unrecordedExits({})).toEqual([]);
});

test('In ₹10L book reads yes / no / unknown', () => {
  expect(bookLabel(true)).toBe('Yes');
  expect(bookLabel(false)).toBe('No');
  expect(bookLabel(null)).toBe('—');
});

// One row per state, the shape scripts/issued_calls.py writes.
const exited = { id: 'A:2026-11-06', ticker: 'A', issued_date: '2026-11-06', state: 'EXITED', exit_reason: 'stop',
  price_return_pct: -6.0, total_return_pct: -5.0, r_multiple: -1.0, corporate_action_pending: false };
const filled = { id: 'B:2026-11-13', ticker: 'B', issued_date: '2026-11-13', state: 'FILLED',
  price_return_pct: 10.0, total_return_pct: 11.0, corporate_action_pending: false };
const caHold = { id: 'C:2026-10-16', ticker: 'C', issued_date: '2026-10-16', state: 'FILLED',
  price_return_pct: -48.0, total_return_pct: -47.2, corporate_action_pending: true };
const notFilled = { id: 'D:2026-11-06', ticker: 'D', issued_date: '2026-11-06', state: 'NOT_FILLED',
  not_filled_reason: 'no_chase_breached', price_return_pct: null };
const windowOpen = { id: 'E:2026-11-27', ticker: 'E', issued_date: '2026-11-27', state: 'WINDOW_OPEN' };
const rows = [exited, filled, caHold, notFilled, windowOpen];

describe('issued calls — each state renders its own cells', () => {
  test('window open: tag and a note instead of a return', () => {
    expect(outcome(windowOpen)).toEqual(['Window open', 'acc']);
    expect(returnCell(windowOpen)).toEqual({ kind: 'note', text: 'Window open' });
  });

  test('not filled: shows the reason, never a return', () => {
    expect(outcome(notFilled)[0]).toBe('Not filled');
    const c = returnCell(notFilled);
    expect(c.kind).toBe('note');
    expect(c.text).toBe('Opened above the no-chase limit');
  });

  test('not filled without a recorded reason says so', () => {
    expect(returnCell({ ...notFilled, not_filled_reason: null }).text).toBe('Reason not recorded');
  });

  test('corporate action pending: replaces the return', () => {
    expect(outcome(caHold)).toEqual(['Corporate action pending', 'warn']);
    expect(returnCell(caHold)).toEqual({ kind: 'note', text: 'Corporate action pending' });
    expect(hasReturn(caHold)).toBe(false);
  });

  test('filled and exited show price and total return', () => {
    expect(outcome(filled)).toEqual(['Open', 'acc']);
    expect(returnCell(filled)).toEqual({ kind: 'value', price: 10, total: 11 });
    expect(outcome(exited)).toEqual(['Stopped out', 'down']);
    expect(returnCell(exited)).toEqual({ kind: 'value', price: -6, total: -5 });
  });
});

describe('issued calls — headline stats', () => {
  const s = summarize(rows);

  test('counts every state', () => {
    expect(s.issued).toBe(5);
    expect(s.filled).toBe(3);         // exited + filled + CA-pending (it WAS filled)
    expect(s.notFilled).toBe(1);
    expect(s.windowOpen).toBe(1);
    expect(s.caPending).toBe(1);
  });

  test('fill rate = filled / (filled + not filled); open windows are undecided', () => {
    expect(s.fillRate).toBeCloseTo(75, 6);
  });

  test('averages exclude not-filled and corporate-action-pending rows', () => {
    expect(s.nAveraged).toBe(2);
    expect(s.avgPrice).toBeCloseTo(2.0, 6);   // (−6 + 10) / 2, not including −48 or the null
    expect(s.avgTotal).toBeCloseTo(3.0, 6);
    expect(s.avgR).toBeCloseTo(-1.0, 6);      // exited only
  });

  test('empty input is safe', () => {
    const e = summarize([]);
    expect(e.issued).toBe(0);
    expect(e.fillRate).toBeNull();
    expect(e.avgPrice).toBeNull();
  });
});

describe('issued calls — ordering and filters', () => {
  test('newest issue first', () => {
    expect(sortRows(rows).map((r) => r.ticker)).toEqual(['E', 'B', 'A', 'D', 'C']);
  });

  test('filters pick one state each', () => {
    expect(rows.filter((r) => matchesFilter(r, 'not')).map((r) => r.ticker)).toEqual(['D']);
    expect(rows.filter((r) => matchesFilter(r, 'window')).map((r) => r.ticker)).toEqual(['E']);
    expect(rows.filter((r) => matchesFilter(r, 'open')).map((r) => r.ticker)).toEqual(['B', 'C']);
    expect(rows.filter((r) => matchesFilter(r, 'all'))).toHaveLength(5);
  });
});

describe('research design helpers', () => {
  const { sessionsLeft, thisWeek, statusChips, todayIST } = require('./issuedCalls');
  const { rBins } = require('../components/research/ResearchCharts');

  test('sessions left counts the window sessions not yet past, today included', () => {
    const r = { window_sessions: ['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04'] };
    expect(sessionsLeft(r, '2026-11-29')).toBe(5);
    expect(sessionsLeft(r, '2026-12-02')).toBe(3);
    expect(sessionsLeft(r, '2026-12-05')).toBe(0);
    expect(sessionsLeft({}, '2026-12-02')).toBeNull();
    expect(todayIST(new Date('2026-11-29T20:00:00Z'))).toBe('2026-11-30');   // 01:30 IST next day
  });

  test('this week lists WINDOW_OPEN rows by symbol', () => {
    expect(thisWeek([{ ticker: 'Z', state: 'WINDOW_OPEN' }, { ticker: 'A', state: 'FILLED' }, { ticker: 'B', state: 'WINDOW_OPEN' }])
      .map((r) => r.ticker)).toEqual(['B', 'Z']);
  });

  test('status chips carry a label and a one-line tooltip', () => {
    const chips = statusChips({ state: 'NOT_FILLED', not_filled_reason: 'outside_band', vendor_data_quarantined: true,
      corporate_action_pending: true, book_10l: [{ trade_id: 'x', exit_recorded: false }] });
    expect(chips.map((c) => c.label)).toEqual(['Not filled: price stayed outside the band', 'Corporate action pending',
      'Vendor data quarantined', 'Exit not recorded']);
    chips.forEach((c) => expect(c.tip.length).toBeGreaterThan(10));
    expect(statusChips({ state: 'FILLED' })).toEqual([]);
  });

  test('R bins separate closed and open calls and leave CA-pending out', () => {
    const b = rBins([{ state: 'EXITED', r_now: -1.2 }, { state: 'FILLED', r_now: 0.3 }, { state: 'FILLED', r_now: 0.4 },
      { state: 'FILLED', r_now: 9, corporate_action_pending: true }, { state: 'NOT_FILLED' }]);
    expect(b.reduce((s, x) => s + x.closed, 0)).toBe(1);
    expect(b.reduce((s, x) => s + x.open, 0)).toBe(2);
    expect(b[0].from).toBe(-1.5);
    expect(rBins([])).toEqual([]);
  });
});
