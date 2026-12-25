/**
 * Owner page, Desk tab (swing desk step 4): renders every part from /api/admin/desk and shows "not available yet"
 * for a part whose file does not exist.
 */
import { render, screen } from '@testing-library/react';
import { DeskTab } from './AdminDesk';

let mockDesk = { data: null, isLoading: false };
jest.mock('@/hooks/queries/useAdmin', () => ({ __esModule: true, useAdminDesk: () => mockDesk }));

const FULL = {
  report_only: true,
  positions: { available: true, date: '2026-12-17', level: 'AMBER', counts: { RED: 0, AMBER: 1, GREEN: 0 },
    book: { heat_pct: 6.2, as_of: '2026-12-11' },
    rows: [{ book: 'call', id: 'ACE:2026-11-08', ticker: 'ACE', level: 'AMBER', shares: 12, open_r: 1.4,
      exit_stage: { stage: '1 of 3: full position', next_level: 1392.72, r_to_level: 0.55, checks: ['tranche record differs'] },
      flags: { red: [], amber: ['results on 2026-12-19'] } }] },
  filings: { available: true, rows: [{ symbol: 'ACE', file_date: '2026-12-17', label: 'RED', kind: 'auditor_resignation',
    category: 'Resignation of Statutory Auditors' }] },
  week: { available: true, as_of: '2026-12-12', sections: [{ key: 'calls', title: 'New calls', lines: ['ABB: standalone 10 shares'] }] },
  journal: { available: true, rows: [{ id: 'B:1', ticker: 'BBB', exit_date: '2026-12-10', exit_reason: 'stop', process_score: 4, R: -1.2 }] },
};

test('the desk renders positions, exit stage, news lines, the week and the journal', () => {
  mockDesk = { data: FULL, isLoading: false };
  render(<DeskTab />);
  expect(screen.getByTestId('desk-exit-stage').textContent).toContain('1 of 3: full position');
  expect(screen.getByTestId('desk-exit-stage').textContent).toContain('0.55R away');
  expect(screen.getByTestId('desk-exit-stage').textContent).toContain('check: tranche record differs');
  expect(screen.getByTestId('desk-filings').textContent).toContain('auditor resignation');
  expect(screen.getByTestId('desk-week').textContent).toContain('ABB: standalone 10 shares');
  expect(screen.getByTestId('desk-journal').textContent).toContain('process 4/5');
});

test('a part without its file reads "not available yet"', () => {
  mockDesk = { data: { ...FULL, filings: { available: false, note: 'not available yet' },
    journal: { available: false, note: 'not available yet' } }, isLoading: false };
  render(<DeskTab />);
  expect(screen.getByTestId('desk-filings').textContent).toContain('not available yet');
  expect(screen.getByTestId('desk-journal').textContent).toContain('not available yet');
  expect(screen.getByTestId('desk-positions').textContent).toContain('ACE');
});

test('a missing announcements feed is never shown as an all-clear', () => {
  mockDesk = { data: { ...FULL, filings: { available: true, rows: [], data_missing_days: ['2026-12-16'] } }, isLoading: false };
  render(<DeskTab />);
  const t = screen.getByTestId('desk-filings').textContent;
  expect(t).toContain('feed missing on 2026-12-16');
  expect(t).not.toContain('No RED or AMBER filing');
});

test('open record-audit failures are listed, and none reads as none open', () => {
  mockDesk = { data: { ...FULL, audit: { available: true, open: [
    { number: 9, title: 'Record audit failures 2026-12-25', url: 'https://github.com/x/y/issues/9', n_failed: 2 }] } },
  isLoading: false };
  const { unmount } = render(<DeskTab />);
  expect(screen.getByTestId('desk-audit-open').textContent).toContain('#9 Record audit failures 2026-12-25');
  expect(screen.getByTestId('desk-audit').textContent).toContain('2 failing check(s)');
  unmount();
  mockDesk = { data: { ...FULL, audit: { available: true, open: [] } }, isLoading: false };
  render(<DeskTab />);
  expect(screen.getByTestId('desk-audit').textContent).toContain('No open record-audit failure issue');
});

test('an unreadable issue list reads "not available yet", never all-clear', () => {
  mockDesk = { data: { ...FULL, audit: { available: false, note: 'not available yet' } }, isLoading: false };
  render(<DeskTab />);
  const t = screen.getByTestId('desk-audit').textContent;
  expect(t).toContain('not available yet');
  expect(t).not.toContain('No open');
});
