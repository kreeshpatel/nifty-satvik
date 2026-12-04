/**
 * Owner page, Core book tab: the PROVISIONAL label, this week's core instruction (no action, or the steps with the
 * tax cost of each), holdings and comparators render from the route's JSON.
 */
import { render, screen } from '@testing-library/react';
import { CoreBookTab } from './AdminV2';

let mockCore = { data: null, isLoading: false };
jest.mock('@/hooks/queries/useAdmin', () => ({
  __esModule: true,
  useAdminCoreBook: () => mockCore, useAdminRiskScan: () => ({}),
  useAdminUsers: () => ({}), useAdminAuditLogs: () => ({}), useAdminKiteStatus: () => ({}),
  useAdminSystemHealth: () => ({}), useAdminAccessRequests: () => ({}), useAdminUserMutation: () => ({}),
  useAdminCreateUserMutation: () => ({}), useAdminRefreshKiteMutation: () => ({}),
  useAdminRunScanMutation: () => ({}), useAdminAccessRequestMutations: () => ({}),
}));
jest.mock('@/hooks/queries/useSignals', () => ({ useSignals: () => ({}) }));

const BOOK = {
  available: true, provisional: true, state: 'RUNNING', label: 'PROVISIONAL: design D1 weights are fixed only until the January pre-registration.',
  start: '2026-12-04', as_of: '2026-12-04', capital_inr: 1000000,
  mark: { value: 999950, after_tax_value: 999950, after_tax_value_debt_branch: 999950, equity_share: 0.46 },
  holdings: { MOM50: { units: 10686.7088, nav: 18.7139, value: 199990, weight: 0.2 } },
  comparators_last: { book_after_tax: { index: 100 }, after_tax_60_40_st01: null, midcap150_momentum50_tri: { index: 100 } },
  instructions: { action: 'rebalance', text: 'Rebalance to 20/20/60 (drift: equity 46.0% outside 35-45%).',
    steps: [{ fund: 'MOM50', side: 'SELL', units: 300.5, value: 5623.4, tax_cost: 1169.67 },
            { fund: 'ARB', side: 'BUY', units: 128.1, value: 5623.0, tax_cost: 0 }] },
};

test('the provisional label, the instruction steps with tax cost, and the holdings render', () => {
  mockCore = { data: BOOK, isLoading: false };
  render(<CoreBookTab />);
  expect(screen.getByTestId('core-label').textContent).toContain('PROVISIONAL');
  expect(screen.getByTestId('core-instruction').textContent).toContain('Rebalance to 20/20/60');
  expect(screen.getByText(/300.500 units · ₹5,623 · tax ₹1,170/)).toBeTruthy();
  expect(screen.getByText('10686.7088')).toBeTruthy();
});

test('before the book exists the tab shows the empty state', () => {
  mockCore = { data: { available: false }, isLoading: false };
  render(<CoreBookTab />);
  expect(screen.getByText('No core book yet')).toBeTruthy();
});
