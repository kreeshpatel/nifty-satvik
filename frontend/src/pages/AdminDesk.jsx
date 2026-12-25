/**
 * Owner desk (swing desk step 4, design module 10): one report-only screen. It shows what the result files already
 * say (positions with exit stage and flags, filings news lines, the week's decisions with sizes, the latest closed
 * calls) and computes nothing. Every part fails open to "not available yet".
 */
import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { KPICard } from '@/components/shared/KPICard';
import { DataTable } from '@/components/shared/DataTable';
import { StatusChip } from '@/components/shared/StatusChip';
import { EmptyState } from '@/components/shared/EmptyState';
import { useAdminDesk } from '@/hooks/queries/useAdmin';

const TONE = { RED: 'bear', AMBER: 'warn', GREEN: 'bull', OTHER: 'muted' };
const num = (v, d = 2, suffix = '') => (v == null ? '—' : `${Number(v).toFixed(d)}${suffix}`);

function Part({ title, part, testid, children }) {
  return (
    <section data-testid={testid} className="flex flex-col" style={{ gap: 8 }}>
      <div className="t-title-3" style={{ color: 'var(--text-1)' }}>{title}</div>
      {part?.available ? children : (
        <div className="t-ui-footnote" style={{ color: 'var(--text-3)' }}>{part?.note || 'not available yet'}</div>
      )}
    </section>
  );
}

export function DeskTab() {
  const q = useAdminDesk();
  const d = q.data;
  if (q.isLoading) return <div className="t-ui-footnote">Loading the desk…</div>;
  if (!d) {
    return <EmptyState icon={<AlertTriangle />} title="Desk unavailable" body="The desk could not be loaded." />;
  }
  const pos = d.positions || {};
  const rows = (pos.rows || []).map((r) => ({ ...r, id: `${r.book}:${r.id}` }));
  return (
    <div className="flex flex-col" style={{ gap: 20 }}>
      <Part title="Positions" part={pos} testid="desk-positions">
        <section className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 16 }}>
          <KPICard label={`Scan ${pos.date || '—'}`} value={pos.level || '—'} tone={TONE[pos.level] || 'neutral'}
            context={`${pos.counts?.RED ?? 0} red · ${pos.counts?.AMBER ?? 0} amber · ${pos.counts?.GREEN ?? 0} green`} />
          <KPICard label="Book heat" value={num(pos.book?.heat_pct, 2, '%')} context={`₹10L book as of ${pos.book?.as_of || '—'}`} />
        </section>
        <DataTable rows={rows} initialSort={{ key: 'level', dir: 'asc' }} columns={[
          { key: 'level', header: 'Level', width: '90px', render: (v) => <StatusChip tone={TONE[v] || 'muted'}>{v}</StatusChip> },
          { key: 'ticker', header: 'Name', width: '120px' },
          { key: 'shares', header: 'Size', render: (v) => <span className="t-num-body">{v == null ? '—' : `${Math.round(v)} sh`}</span> },
          { key: 'open_r', header: 'Open R', render: (v) => <span className="t-num-body">{num(v)}</span> },
          { key: 'stop_dist_pct', header: 'To stop', render: (v) => <span className="t-num-body">{num(v, 1, '%')}</span> },
          { key: 'exit_stage', header: 'Exit stage', render: (x) => (x ? (
            <span data-testid="desk-exit-stage" className="t-ui-footnote">
              {x.stage}{x.next_level != null ? ` · next ${num(x.next_level)}` : ''}
              {x.r_to_level != null ? ` (${num(x.r_to_level)}R away)` : ''}{x.next ? ` · ${x.next}` : ''}
              {(x.checks || []).length ? ` · check: ${x.checks.join('; ')}` : ''}
            </span>) : '—') },
          { key: 'flags', header: 'Flags', render: (f) => (
            <span className="t-ui-footnote" style={{ color: 'var(--text-2)' }}>
              {[...(f?.red || []), ...(f?.amber || [])].join(' · ') || '—'}
            </span>) },
        ]} />
      </Part>
      <Part title="News lines (filings, last 7 days)" part={d.filings} testid="desk-filings">
        <ul className="t-ui-body" style={{ margin: 0, paddingLeft: 18 }}>
          {(d.filings?.data_missing_days || []).length > 0 && (
            <li data-testid="desk-filings-missing" style={{ color: 'var(--warn)' }}>
              Announcements feed missing on {d.filings.data_missing_days.join(', ')}: those days were not read.
            </li>)}
          {(d.filings?.rows || []).length === 0 && (d.filings?.data_missing_days || []).length === 0 && (
            <li>No RED or AMBER filing on a held or called name.</li>)}
          {d.filings?.not_classified > 0 && (
            <li data-testid="desk-filings-open">{d.filings.not_classified} filing(s) not classified (model off, capped or failed).</li>)}
          {(d.filings?.rows || []).map((x, i) => (
            <li key={i}><StatusChip tone={TONE[x.label]}>{x.label}</StatusChip> {x.symbol} {x.file_date}: {x.kind?.replace(/_/g, ' ')} — {x.category}</li>
          ))}
        </ul>
      </Part>
      <Part title={`This week's decisions${d.week?.as_of ? ` (brief ${d.week.as_of})` : ''}`} part={d.week} testid="desk-week">
        {(d.week?.sections || []).map((s) => (
          <div key={s.key}>
            <div className="t-ui-body" style={{ fontWeight: 600 }}>{s.title}</div>
            <ul className="t-ui-body" style={{ margin: '4px 0', paddingLeft: 18 }}>
              {(s.lines || []).map((line, i) => <li key={i}>{line}</li>)}
            </ul>
          </div>
        ))}
      </Part>
      <Part title="Record audit (live-record checks)" part={d.audit} testid="desk-audit">
        <ul className="t-ui-body" style={{ margin: 0, paddingLeft: 18 }}>
          {(d.audit?.open || []).length === 0 && <li>No open record-audit failure issue (whether the audit is running is in the brief&apos;s ops-health line).</li>}
          {(d.audit?.open || []).map((i) => (
            <li key={i.number} data-testid="desk-audit-open">
              <StatusChip tone={TONE.AMBER}>AMBER</StatusChip>{' '}
              <a href={i.url} target="_blank" rel="noreferrer">#{i.number} {i.title}</a>: {i.n_failed} failing check(s).
              Closes itself when an audit passes.
            </li>
          ))}
        </ul>
      </Part>
      <Part title="Latest closed calls (journal)" part={d.journal} testid="desk-journal">
        <ul className="t-ui-body" style={{ margin: 0, paddingLeft: 18 }}>
          {(d.journal?.rows || []).map((g) => (
            <li key={g.id}>{g.ticker} closed {g.exit_date} ({g.exit_reason || '—'}): process {g.process_score ?? '—'}/5, {num(g.R)}R (graded R)</li>
          ))}
        </ul>
      </Part>
      <p className="t-ui-footnote" style={{ color: 'var(--text-3)', margin: 0 }}>
        Report-only. Every value is copied from the committed result files; nothing here places, changes or sizes a trade.
        Open R is the hybrid measure. Exit stage is read from the Saturday card, and its distance is in designed R
        (card entry minus card stop), not Open R. The journal&apos;s R is the post-trade grader&apos;s R.
      </p>
    </div>
  );
}

export default DeskTab;
