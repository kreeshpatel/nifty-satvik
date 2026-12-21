/**
 * Owner page, Risk scan tab: the daily end-of-day risk scan renders from its JSON, report-only, and shows the
 * empty state before the first scan.
 */
import { render, screen } from '@testing-library/react';
import { RiskScanTab } from './AdminV2';

let mockScan = { data: null, isLoading: false };
jest.mock('@/hooks/queries/useAdmin', () => ({
  __esModule: true,
  useAdminRiskScan: () => mockScan,
  useAdminUsers: () => ({}), useAdminAuditLogs: () => ({}), useAdminKiteStatus: () => ({}),
  useAdminSystemHealth: () => ({}), useAdminAccessRequests: () => ({}), useAdminUserMutation: () => ({}),
  useAdminCreateUserMutation: () => ({}), useAdminRefreshKiteMutation: () => ({}),
  useAdminRunScanMutation: () => ({}), useAdminAccessRequestMutations: () => ({}),
}));
jest.mock('@/hooks/queries/useSignals', () => ({ useSignals: () => ({}) }));

const LATEST = {
  date: '2026-12-03', level: 'RED', counts: { RED: 1, AMBER: 1, GREEN: 0 }, red_names: ['TECHM'],
  book: { as_of: '2026-11-27', heat_pct: 8.1, level: 'RED', data_missing: { 'results calendar': 2 },
    flags: { red: ['book heat 8.10% > 8%'], amber: ['data missing: results calendar (2 of 2 rows)'] }, largest_name: { ticker: 'TECHM', risk_pct: 2.347 },
    largest_cluster: { cluster: 'IT', risk_pct: 2.347, basis: 'sector' } },
  positions: [
    { book: '10L', id: 'TECHM:2026-10-19', ticker: 'TECHM', level: 'RED', last_close: 906.5, pnl_pct: -48.1,
      pnl_inr: -91000, open_r: -1.62, excess_pct: -50.2, stop_dist_pct: -2.1, stop_dist_atr: -0.4,
      flags: { red: ['open loss -1.62R, beyond 1.5R (gap through the stop)'], amber: [], info: [] } },
    { book: 'call', id: 'ACE:2026-10-16', ticker: 'ACE', level: 'AMBER', last_close: 1335, mark_source: 'vendor', pnl_pct: 13.8,
      pnl_inr: 9000, open_r: 1.5, excess_pct: 9.1, stop_dist_pct: 21.8, stop_dist_atr: 2.7,
      flags: { red: [], amber: ['results on 2026-12-09 (within 5 sessions)'], info: [] },
      exit_stage: { stage: '1 of 3: full position', next: 'sell the target tranche at the +2R resting limit',
        next_level: 1392.72, r_to_level: 0.55, fraction_remaining: 1.0, checks: [] } },
  ],
};

test('the latest scan renders its level, book heat and each position', () => {
  mockScan = { data: { latest: LATEST, history: [] }, isLoading: false };
  render(<RiskScanTab />);
  expect(screen.getByText('Scan 2026-12-03')).toBeTruthy();
  expect(screen.getByText('8.10%')).toBeTruthy();
  expect(screen.getAllByText('TECHM').length).toBeGreaterThanOrEqual(2);       // KPI context and the table
  expect(screen.getByText('ACE')).toBeTruthy();
  expect(screen.getByText(/open loss -1.62R/)).toBeTruthy();
  expect(screen.getByText(/results on 2026-12-09/)).toBeTruthy();
  expect(screen.getByTestId('risk-data-missing').textContent).toContain('results calendar (2 of 2 rows)');
  expect(screen.getByText(/1335.00 \(vendor\)/)).toBeTruthy();
  const stage = screen.getByTestId('exit-stage').textContent;       // calls only; the ₹10L row shows a dash
  expect(stage).toContain('1 of 3: full position');
  expect(stage).toContain('1392.72');
  expect(stage).toContain('0.55R away');
});

test('before the first scan the tab shows the empty state', () => {
  mockScan = { data: { latest: null, history: [] }, isLoading: false };
  render(<RiskScanTab />);
  expect(screen.getByText('No risk scan yet')).toBeTruthy();
});
