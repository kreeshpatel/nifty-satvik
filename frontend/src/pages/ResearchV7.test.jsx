/**
 * Research page render tests: every new block renders from fixtures, empty states included, the numbers on the
 * page equal the record's JSON, members get no ₹10L column or panel, and nothing logs a console error.
 */
import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import RECORD from '../../../results/issued_calls.json';
import ResearchV7 from './ResearchV7';
import { Book10lPanel } from '@/components/research/ResearchBlocks';

jest.mock('@/components/charts/LwChart', () => function LwChartMock({ label }) { return <div role="img" aria-label={label} />; });
let mockIssued = { data: null, isLoading: false };
let mockBook = { data: { visible: false } };
jest.mock('@/hooks/queries/useIssuedCalls', () => ({ __esModule: true, default: () => mockIssued, useIssuedCalls: () => mockIssued }));
jest.mock('@/hooks/queries/useBook10l', () => ({ __esModule: true, default: () => mockBook, useBook10l: () => mockBook }));

const R = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(2)}R`;
const show = () => render(<MemoryRouter><ResearchV7 /></MemoryRouter>);
let errors;
beforeEach(() => { errors = jest.spyOn(console, 'error').mockImplementation(() => {}); });
afterEach(() => { expect(errors).not.toHaveBeenCalled(); errors.mockRestore(); });

const BOOK = {
  visible: true, public: false,
  summary: { closed: 10, closed_exit_known: 6, closed_exit_unknown: 4, inferred: 10, recorded: 0, open: 6, position_cap_pct: 20, book_value: 814257.48,
    risk: { n: 6, expectancy_r: -1.813, expectancy_ci90: [-2.9, -1.1], win_rate_pct: 0, avg_win_r: null, avg_loss_r: -1.813, profit_factor: null,
      pnl_inr: -61000, deployed_inr: 1200000, n_closed: 6, ready_closed: 40, too_early: true } },
  benchmark: { start_date: '2026-11-27', rows: [] },
};

test('the committed record renders and its headline equals the JSON', () => {
  mockIssued = { data: { ...RECORD, book_10l_visible: false, source: 'backend' }, isLoading: false };
  mockBook = { data: { visible: false } };
  show();
  const rs = RECORD.risk_summary;
  const ac = RECORD.accounting_summary;
  expect(screen.getByTestId('exp-closed').textContent).toContain(R(ac.closed.expectancy_r_net));
  expect(screen.getByTestId('exp-all').textContent).toContain(R(ac.all.expectancy_r_net));
  expect(screen.getByTestId('win-pf').textContent).toContain(`${ac.all.win_rate_pct.toFixed(0)}% · ${ac.all.profit_factor.toFixed(2)}`);
  expect(screen.getByTestId('cost-split').textContent).toContain('engine-cost net');
  expect(screen.getByTestId('basis').textContent).toContain('Provisional until the 5 Dec 2026 scan');
  expect(screen.getByTestId('excluded').textContent).toContain(`${ac.excluded.n} filled calls are left out`);
  const lo = rs.loss_overshoot;
  expect(screen.getByTestId('loss-overshoot').textContent).toContain(`Average loss ${R(lo.avg_loss_r)} vs designed −1.00R (n ${lo.n_losses})`);
  expect(screen.getByTestId('loss-overshoot').textContent).toContain(`gap cost about ${lo.overshoot_r.toFixed(2)}R per loss; ${lo.stop_gap_cost_r.toFixed(2)}R on the ${lo.n_stop_exits} pure stop exits`);
  expect(screen.getByTestId('too-early').textContent).toContain(`Too early to judge: ${ac.n_closed} of 40 closed calls.`);
  expect(screen.getByTestId('too-early').textContent).toContain('Closed calls skew to losers early: stops exit fast, winners run.');
  // this week's calls: every WINDOW_OPEN row
  const week = screen.getByRole('region', { name: 'This week’s calls' });
  const open = RECORD.rows.filter((r) => r.state === 'WINDOW_OPEN').map((r) => r.ticker);
  open.forEach((t) => expect(within(week).getByRole('link', { name: t })).toBeTruthy());
  // members: no ₹10L column, no ₹10L panel, no plain average-return headline
  expect(screen.queryByRole('columnheader', { name: 'In ₹10L book' })).toBeNull();
  expect(screen.queryByRole('region', { name: '₹10L paper book' })).toBeNull();
  expect(screen.queryByText('Filled calls, avg return')).toBeNull();
  expect(screen.getByRole('columnheader', { name: 'Risk at entry' })).toBeTruthy();
  expect(screen.getByRole('columnheader', { name: 'Excess vs index' })).toBeTruthy();
  expect(screen.getByLabelText('Definitions').textContent).toContain('Issued');
});

test('empty states: no calls this week, no filled calls', () => {
  mockIssued = { data: { as_of: '2026-11-27', rows: [], risk_summary: { closed: { n: 0 }, all: { n: 0 }, n_closed: 0, ready_closed: 40, too_early: true }, breakdowns: { month: [], grade: [], sector: [] }, equity_curve: { record: [] }, source: 'backend' }, isLoading: false };
  show();
  expect(screen.getByText(/No calls this week/)).toBeTruthy();
  expect(screen.getAllByText('No filled calls yet.').length).toBeGreaterThanOrEqual(2);
  expect(screen.getByTestId('too-early').textContent).toContain('0 of 40');
  expect(screen.getByText('No calls match.')).toBeTruthy();
});

test('owner view: ₹10L panel, positions line, benchmark empty state, no closed trades recorded', () => {
  render(<MemoryRouter><Book10lPanel data={BOOK} /></MemoryRouter>);
  expect(screen.getByTestId('book-capacity').textContent).toContain('6 positions (each capped at 20% of the book)');
  expect(screen.getByTestId('book-capacity').textContent).not.toMatch(/seat|Sharpe/i);
  expect(screen.getByTestId('exp-closed').textContent).toContain('−1.81R');
  expect(screen.getByText('The 60/40 forward benchmark has no weeks recorded yet.')).toBeTruthy();
  expect(screen.getByText(/10 of 10 closed trades were inferred/)).toBeTruthy();
});

test('owner view on the page shows the ₹10L column and panel', () => {
  mockIssued = { data: { ...RECORD, book_10l_visible: true, source: 'backend' }, isLoading: false };
  mockBook = { data: BOOK };
  show();
  expect(screen.getByRole('columnheader', { name: 'In ₹10L book' })).toBeTruthy();
  expect(screen.getByRole('region', { name: '₹10L paper book' })).toBeTruthy();
});

test('recovery line beside the curve drawdown, the explainer, and the owner tax block', () => {
  mockIssued = { data: { ...RECORD, book_10l_visible: true, source: 'backend' }, isLoading: false };
  mockBook = { data: { ...BOOK, tax_fy: { fy: 'FY2026-27', stcl: 111292, stcg: 0, ltcl: 0, ltcg: 0, stcl_available: 111292, ltcl_available: 0,
    tax_value_if_offset: 23149, tax_saved_this_fy: 0, rates: { stcg: 0.2, ltcg: 0.125, cess: 0.04 }, exit_unknown: ['X'], source: 's', caveat: 'CONFIRM WITH CA.' } } };
  show();
  // the call-record panel shows NO drawdown until daily marks exist (owner 2026-11-30)
  const dd = screen.getByTestId('curve-dd').textContent;
  const rc = RECORD.r_curve;
  const f = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}R`;
  expect(dd).toContain(`Closed calls: ${f(rc.closed_total_r)} total (n ${rc.n_closed})`);
  expect(dd).toContain(`open calls marked: ${f(rc.open_marked_r)} (n ${rc.n_open})`);
  expect(dd).toContain('drawdown appears once the 5 Dec 2026 scan supplies daily marks');
  expect(dd).not.toMatch(/max drawdown|Recovery needed|%/);
  expect(screen.queryByTestId('curve-dd-note')).toBeNull();
  expect(screen.getByRole('region', { name: 'Benchmarks' }).textContent).toContain('Benchmarks, not comparable in R');
  expect(screen.getByRole('region', { name: 'Call record in R' }).textContent).toContain('corporate-action-pending calls (TECHM) left out');
  expect(dd).not.toMatch(/Recovery needed|%/);
  expect(screen.getByRole('region', { name: 'Benchmarks' }).textContent).toContain('Benchmarks, not comparable in R');
  expect(screen.getByTestId('tax-caveat').textContent).toBe('Paper book, illustrative: your actual tax position depends on your real trades and gains. CONFIRM WITH CA.');
  expect(screen.getByTestId('tax-fy').textContent).toContain('₹23,149');
});

test('owner page shows the corrected NAV as a labelled line, apart from the official status', () => {
  const NOTES = [{ date: '2026-11-29', strategy: 'live_swing', kind: 'trigger', text: 't',
    corrected: { techm_corrected: { cum_return_pct: -8.64, max_dd_weekly_pct: -12.65 }, ex_graphite: { cum_return_pct: -8.75 },
      recorded: { cum_return_pct: -18.57, status: 'RED' } } }];
  render(<MemoryRouter><Book10lPanel data={{ ...BOOK, lifecycle_notes: NOTES }} /></MemoryRouter>);
  const line = screen.getByTestId('corrected-nav').textContent;
  expect(line).toContain('Corrected NAV (not the official record)');
  expect(line).toContain('−8.64%');
  expect(line).toContain('−8.75%');
  expect(line).toContain('Official status stays RED');
});

test('the CURRENT committed record reaches every block: headline, charts, per-row risk/size/R, buy band, no-chase, sessions', () => {
  mockIssued = { data: { ...RECORD, book_10l_visible: false, source: 'backend' }, isLoading: false };
  mockBook = { data: { visible: false } };
  show();
  const ac = RECORD.accounting_summary;
  expect(ac.closed.n).toBeGreaterThan(0);
  const exp = screen.getByTestId('exp-closed').textContent;
  expect(exp).not.toContain('—');
  expect(screen.getByTestId('exp-closed').parentElement.textContent).toContain(`n ${ac.closed.n}`);
  expect(screen.queryAllByText('No filled calls yet.')).toHaveLength(0);
  expect(screen.getByRole('img', { name: /Distribution of R across \d+ filled calls/ })).toBeTruthy();
  // per-row risk at entry / size / R are filled for filled rows
  const rows = screen.getAllByRole('row').filter((tr) => /lakh|L/.test(tr.textContent || '') && /%/.test(tr.textContent || ''));
  expect(rows.length).toBeGreaterThan(20);
  expect(document.body.textContent).toMatch(/₹2\.00 L/);
  expect(document.body.textContent).toMatch(/benchmark data ends \d{1,2} [A-Z][a-z]{2} \d{2}/);
  // this week: J&KBANK buy zone, no-chase and sessions left from the card
  const week = screen.getByRole('region', { name: 'This week’s calls' });
  const jk = within(week).getByRole('link', { name: 'J&KBANK' }).closest('tr');
  expect(within(jk).getByTestId('buy-band').textContent).toBe('166.39–168.00');
  expect(within(jk).getByTestId('no-chase').textContent).toBe('171.38');
  expect(jk.textContent).toMatch(/[0-5]until/);
});

test('owner page lists every live stop with its dominant cause; nothing renders without the owner field', () => {
  const C = { title: 'Why each stop happened', rule: 'r', caveat: 'Measurement only.', tally: { market: 1, gap: 1 },
    rows: [{ ticker: 'IIFL', entry_date: '2026-10-12', exit_date: '2026-10-26', cause: 'market', flags: ['market', 'gap'], r: -1.94,
      share_market_cluster: 0.645, stop_atr: 1.79, gap_r: 0.94, sessions: 9, funded_10l: true, notes: ['results broadcast'] },
    { ticker: 'CHOLAFIN', entry_date: '2026-09-14', exit_date: '2026-09-28', cause: 'gap', flags: ['gap'], r: -4.53,
      share_market_cluster: 0.219, stop_atr: 1.08, gap_r: 2.76, sessions: 9, funded_10l: true, notes: [] }] };
  const { unmount } = render(<MemoryRouter><Book10lPanel data={{ ...BOOK, stop_causes: C }} /></MemoryRouter>);
  const t = screen.getByTestId('stop-causes').textContent;
  expect(t).toContain('2 live stops · market 1 · gap 1');
  expect(t).toContain('IIFL');
  expect(t).toContain('65%');
  expect(t).toContain('−4.53R');
  expect(t).toContain('results broadcast');
  unmount();
  render(<MemoryRouter><Book10lPanel data={{ ...BOOK, stop_causes: null }} /></MemoryRouter>);
  expect(screen.queryByTestId('stop-causes')).toBeNull();
});

test('hybrid R is the headline when the record carries it; designed and excess R sit beside it', () => {
  const ac = RECORD.accounting_summary;
  const hyb = (b, h, x) => ({ ...b, expectancy_r_hybrid: h, expectancy_hybrid_ci90: [h - 0.2, h + 0.2], expectancy_r_excess_hybrid: x });
  const filled = RECORD.rows.find((r) => r.state === 'EXITED' && r.r_net != null);
  const rows = RECORD.rows.map((r) => (r.id === filled.id ? { ...r, r_hybrid: -0.123, designed_r_flag: 'stop distance < 1 ATR' } : r));
  mockIssued = { data: { ...RECORD, rows, accounting_summary: { ...ac, closed: hyb(ac.closed, -1.053, -0.466), all: hyb(ac.all, -0.292, 0.058) },
    r_curve: { ...RECORD.r_curve, unit: 'hybrid R' }, book_10l_visible: false, source: 'backend' }, isLoading: false };
  mockBook = { data: { visible: false } };
  show();
  expect(screen.getByTestId('exp-closed').textContent).toBe('−1.05R');
  expect(screen.getByTestId('exp-all').textContent).toBe('−0.29R');
  expect(screen.getByTestId('exp-closed-designed').textContent).toContain(`designed R ${R(ac.closed.expectancy_r_net)}`);
  expect(screen.getByTestId('exp-all-designed').textContent).toContain('excess hybrid R +0.06R');
  expect(screen.getAllByText(/Expectancy, closed \(hybrid R, net\)/).length).toBe(1);
  expect(screen.getByText(/cumulative hybrid R \(net\)/)).toBeTruthy();
  expect(screen.getByText(/designed .* stop < 1 ATR/)).toBeTruthy();
});

test('the hybrid R reconciliation table renders from the record block, with its note', () => {
  const c = (m, n) => ({ n, mean: m });
  const blk = (a, b, h, k, n) => ({ designed_gross: c(a, n), designed_net: c(b, n), hybrid_gross: c(h, n), hybrid_net: c(k, n) });
  const t = { closed: blk(-1.384, -1.504, -0.974, -1.05, 22), open: blk(0.473, 0.629, 0.307, 0.437, 17),
    all: blk(-0.575, -0.574, -0.415, -0.402, 39), headline_population: blk(-0.593, -0.573, -0.355, -0.32, 27),
    note: "RP-06's -0.35 is hybrid R on a designed-gross basis" };
  mockIssued = { data: { ...RECORD, hybrid_reconciliation: t, book_10l_visible: false, source: 'backend' }, isLoading: false };
  mockBook = { data: { visible: false } };
  show();
  const box = screen.getByTestId('hybrid-recon');
  const row = within(box).getByText('Closed').closest('tr');
  expect(row.textContent).toContain('−1.38R');
  expect(row.textContent).toContain('−0.97R');
  expect(within(box).getByText('Headline population').closest('tr').textContent).toContain('−0.32R');
  expect(box.textContent).toContain("RP-06's -0.35 is hybrid R on a designed-gross basis");
});

test('a record without the reconciliation block renders no table', () => {
  mockIssued = { data: { ...RECORD, book_10l_visible: false, source: 'backend' }, isLoading: false };
  mockBook = { data: { visible: false } };
  show();
  expect(screen.queryByTestId('hybrid-recon')).toBeNull();
});
