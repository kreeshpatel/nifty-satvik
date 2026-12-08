/**
 * Owner page, Weekly brief tab: every section renders from the route's JSON, a failed section reads "data missing",
 * and before the first brief the tab shows the empty state.
 */
import { render, screen } from '@testing-library/react';
import { WeeklyBriefTab } from './AdminV2';

let mockBrief = { data: null, isLoading: false };
jest.mock('@/hooks/queries/useAdmin', () => ({
  __esModule: true,
  useAdminWeeklyBrief: () => mockBrief, useAdminCoreBook: () => ({}), useAdminRiskScan: () => ({}),
  useAdminUsers: () => ({}), useAdminAuditLogs: () => ({}), useAdminKiteStatus: () => ({}),
  useAdminSystemHealth: () => ({}), useAdminAccessRequests: () => ({}), useAdminUserMutation: () => ({}),
  useAdminCreateUserMutation: () => ({}), useAdminRefreshKiteMutation: () => ({}),
  useAdminRunScanMutation: () => ({}), useAdminAccessRequestMutations: () => ({}),
}));
jest.mock('@/hooks/queries/useSignals', () => ({ useSignals: () => ({}) }));

const BRIEF = {
  available: true, as_of: '2026-12-05', title: 'Weekly brief 2026-12-05',
  sections: [
    { key: 'core', title: 'Core book', ok: true, lines: ['No action. Equity share 40.0%'] },
    { key: 'calls', title: 'New calls', ok: true, lines: ['ABB: buy 7,443.00-7,530.00, stop 7,052.00', 'ABB: standalone 12 shares'] },
    { key: 'risk', title: 'End-of-day risk scan', ok: false, lines: ['data missing: FileNotFoundError'] },
  ],
};

test('the sections render, including the owner-only sizes and a data-missing line', () => {
  mockBrief = { data: BRIEF, isLoading: false };
  render(<WeeklyBriefTab />);
  expect(screen.getByTestId('brief-title').textContent).toBe('Weekly brief 2026-12-05');
  expect(screen.getByTestId('brief-calls').textContent).toContain('ABB: standalone 12 shares');
  expect(screen.getByTestId('brief-risk').textContent).toContain('data missing');
});

test('before the first brief the tab shows the empty state', () => {
  mockBrief = { data: { available: false }, isLoading: false };
  render(<WeeklyBriefTab />);
  expect(screen.getByText('No weekly brief yet')).toBeTruthy();
});
