/**
 * Research — product definition §13 (docs/DESIGN_BRIEF_V5.md): ONLY the calls we have issued and how each has
 * done since issue.
 *
 * Source: GET /api/signals/issued-calls (useIssuedCalls) → results/issued_calls.json, built by
 * scripts/issued_calls.py (+ scripts/call_metrics.py) from the write-once weekly card archives joined to the
 * signal ledger. One row per PUBLISHED buy card, including the ones whose window closed without a fill.
 *
 * Layout (research design, owner 2026-11-29):
 *   counts strip · This week's calls · Call record | ₹10L book (risk-aware headline, owner-only book) ·
 *   R distribution + equity curve · issued-calls table · expectancy by group · definitions.
 * The headline is risk-aware (expectancy in R with a 90% bootstrap interval, win rate, profit factor, rupee P&L
 * at engine sizing, excess vs the Midcap 150 TRI) and is read from the record as written; the page never
 * recomputes it. The plain average price return is no longer a headline (price return stays per row).
 * Members never receive the ₹10L fields, so that column and panel are absent for them (book_10l_visible).
 */
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import useIssuedCalls from '@/hooks/queries/useIssuedCalls';
import useBook10l from '@/hooks/queries/useBook10l';
import { ThisWeekCalls, CallRecordPanel, Book10lPanel, StatusChips, Definitions, HybridReconciliation } from '@/components/research/ResearchBlocks';
import { RDistribution, RCurve, BenchmarksPanel, Breakdowns } from '@/components/research/ResearchCharts';
import { DISCLAIMER } from '@/lib/signalCopy';
import { STATE, FILTERS, outcome, returnCell, summarize, sortRows, matchesFilter, bookLabel, unrecordedExits, statusChips, thisWeek } from '@/lib/issuedCalls';
import '@/styles/dashboard-v5.css';

const MINUS = '−';
const n = (v) => (v == null || v === '' || Number.isNaN(Number(v)) ? null : Number(v));
// |v| below the display precision reads as flat, never as "−0.0%".
const pct = (v, dp = 1) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.5 * 10 ** -dp) return `${(0).toFixed(dp)}%`; return `${x > 0 ? '+' : MINUS}${Math.abs(x).toFixed(dp)}%`; };
const rr = (v) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.005) return '0.00R'; return `${x > 0 ? '+' : MINUS}${Math.abs(x).toFixed(2)}R`; };
const tone = (v) => (n(v) == null || Math.abs(n(v)) < 0.05 ? '' : n(v) > 0 ? 'up' : 'down');
const dmy = (d) => (d ? new Date(d).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: '2-digit' }) : '—');
// hybrid R first (owner 2026-12-03), then designed net R, then the plain mark
const rPrimary = (r) => r.r_hybrid ?? r.r_net ?? r.r_now;
const lakh = (v) => (n(v) == null ? '—' : `₹${(n(v) / 100000).toFixed(2)} L`);

function Row({ r, latestWeek, showBook }) {
  const [label, t] = outcome(r);
  const cell = returnCell(r);
  const filled = r.state === STATE.FILLED || r.state === STATE.EXITED;
  const chips = statusChips(r);
  // the not-filled and CA chips replace the plain Outcome tag; other chips sit beside it
  const tagShown = !chips.some((c) => c.key === 'nf' || c.key === 'ca');
  const scored = filled && !r.corporate_action_pending;
  return (
    <tr className="d7-static">
      <th scope="row"><Link to={`/stock/${encodeURIComponent(r.ticker)}`}>{r.ticker}</Link>{r.issued_date === latestWeek && <span className="d7-flag">New</span>}</th>
      <td className="d7-muted m-hide" data-num>{dmy(r.issued_date)}</td>
      <td className="d7-muted m-hide" data-num>{filled ? dmy(r.entry_date) : r.state === STATE.WINDOW_OPEN ? <span className="d7-qty">until {dmy(r.buy_window_end)}</span> : '—'}</td>
      {showBook && <td className="d7-muted m-hide">{filled || r.book_10l_held ? bookLabel(r.book_10l_held) : '—'}
        {unrecordedExits(r).length > 1 && unrecordedExits(r).map((x) => <span key={x.trade_id} className="d7-qty">{dmy(x.entry_date)} fill</span>)}
      </td>}
      <td className="r m-hide" data-num>{filled ? pct(r.risk_at_entry_pct, 2).replace('+', '') : '—'}</td>
      <td className="r m-hide" data-num>{filled ? <>{lakh(r.size_inr)}<span className="d7-qty">{pct(r.size_pct_book, 0).replace('+', '')} of book</span></> : '—'}</td>
      {cell.kind === 'value' ? (
        <>
          <td className={`r ${tone(cell.price)}`} data-num>{pct(cell.price)}</td>
          <td className={`r m-hide ${tone(r.excess_return_pct)}`} data-num title={r.bench_return_pct == null ? `Benchmark data runs to ${r.bench_through || '—'}` : `Midcap 150 TRI ${pct(r.bench_return_pct)} over the same window`}>
            {r.bench_return_pct == null ? <span className="d7-qty">n/a, benchmark data ends {dmy(r.bench_through)}</span> : pct(r.excess_return_pct)}
          </td>
          <td className={`r ${scored ? tone(rPrimary(r)) : ''}`} data-num>{scored ? rr(rPrimary(r)) : '—'}<span className="d7-qty">{r.r_hybrid != null ? 'hybrid' : 'net'}, {r.state === STATE.EXITED ? 'final' : 'now'}{r.r_hybrid != null && r.r_net != null ? ` · designed ${rr(r.r_net)}` : ''}{r.r_gross != null ? ` · gross ${rr(r.r_gross)}` : ''}{r.designed_r_flag === 'stop distance < 1 ATR' ? ' · stop < 1 ATR' : ''}</span></td>
        </>
      ) : (
        <td className="r d7-muted" colSpan={3}>{cell.text}</td>
      )}
      <td className="d7-chips">{tagShown && <span className={`d7-tag ${t}`}>{label}</span>}<StatusChips chips={chips} /></td>
    </tr>
  );
}

export default function ResearchV7() {
  const q = useIssuedCalls();
  const book = useBook10l();
  const [view, setView] = useState('all');
  const [find, setFind] = useState('');
  const rows = useMemo(() => sortRows(q.data?.rows), [q.data]);
  const s = useMemo(() => summarize(rows), [rows]);
  const latestWeek = rows[0]?.issued_date;
  const week = useMemo(() => thisWeek(rows), [rows]);
  const caNames = useMemo(() => [...new Set(rows.filter((r) => r.corporate_action_pending && (r.state === STATE.FILLED || r.state === STATE.EXITED)).map((r) => r.ticker))].sort(), [rows]);
  const showBook = q.data?.book_10l_visible !== false;
  const failed = q.data?.source === 'fallback';
  const shown = rows.filter((r) => matchesFilter(r, view))
    .filter((r) => !find || String(r.ticker).toUpperCase().includes(find.trim().toUpperCase()));

  return (
    <div className="d7">
      <header className="d7-head">
        <div>
          <h1>Research</h1>
          <p className="d7-sub">Every call we have published, filled or not, and how each filled call has done since, in R: risk-aware, at the engine’s own position size.</p>
        </div>
        <p className="d7-fresh"><span className="d7-dot" aria-hidden />{rows.length ? `${rows.length} calls since ${dmy(rows[rows.length - 1]?.issued_date)} · record as of ${dmy(q.data?.as_of)}` : q.isLoading ? 'Loading…' : 'No calls yet'}</p>
      </header>

      {(q.error || failed) && <div className="d7-panel"><p className="d7-empty">Couldn’t load the call record. Use Refresh in the strip above to retry.</p></div>}

      <dl className="d7-stats d7-stats-4" aria-label="Calls issued">
        <div><dt>Calls issued</dt><dd data-num>{q.isLoading ? '—' : s.issued}</dd><span className="d7-sub2">{s.windowOpen} with the window still open</span></div>
        <div><dt>Filled</dt><dd data-num>{s.filled}</dd><span className="d7-sub2">{s.open} open · {s.exited} exited</span></div>
        <div><dt>Not filled</dt><dd data-num>{s.notFilled}</dd><span className="d7-sub2">window closed, no fill</span></div>
        <div><dt>Fill rate</dt><dd data-num>{s.fillRate == null ? '—' : `${s.fillRate.toFixed(0)}%`}</dd><span className="d7-sub2">filled ÷ windows closed</span></div>
      </dl>

      <ThisWeekCalls rows={week} loading={q.isLoading} asOf={q.data?.as_of} />

      <div className="d7-books">
        <CallRecordPanel risk={q.data?.risk_summary} loading={q.isLoading} acct={q.data?.accounting_summary}
          basis={q.data?.accounting?.basis} tranchesAsOf={q.data?.accounting?.tranches_as_of} />
        {book.data?.visible && <Book10lPanel data={book.data} />}
      </div>
      {book.data?.visible && <p className="d7-note">The two records differ on purpose. The call record counts every card acted on inside its band, as if capital were unlimited. The ₹10L book could fund only the calls that fit its cash, each capped at 20% of the book, so it held fewer of them and its results are its own.</p>}

      <div className="d7-books">
        <section className="d7-panel" aria-labelledby="dist-h">
          <header className="d7-panel-head"><h2 id="dist-h">R across filled calls</h2><span className="d7-panel-meta">corporate-action-pending calls left out</span></header>
          <RDistribution rows={rows} />
        </section>
        <section className="d7-panel" aria-labelledby="curve-h">
          <header className="d7-panel-head"><h2 id="curve-h">Call record in R</h2><span className="d7-panel-meta">{q.data?.r_curve?.unit === 'hybrid R' ? 'cumulative hybrid R (net)' : 'cumulative net R'}, equal risk per call{caNames.length ? ` · corporate-action-pending calls (${caNames.join(', ')}) left out` : ''}</span></header>
          <RCurve curve={q.data?.r_curve} />
        </section>
      </div>
      <section className="d7-panel d7-bench-panel" aria-labelledby="bm-h">
        <header className="d7-panel-head"><h2 id="bm-h">Benchmarks</h2><span className="d7-panel-meta">indexed to 100 · not comparable in R</span></header>
        <BenchmarksPanel curve={q.data?.equity_curve} />
      </section>

      <section className="d7-panel" aria-labelledby="calls-h">
        <header className="d7-panel-head">
          <h2 id="calls-h">Issued calls</h2><span className="d7-count" data-num>{shown.length}</span>
          <span className="d7-panel-act d7-tools">
            <span className="seg" role="tablist" aria-label="Filter calls">
              {FILTERS.map(([k, l]) => (
                <button key={k} type="button" role="tab" aria-selected={view === k} className={view === k ? 'on' : ''} onClick={() => setView(k)}>{l}</button>
              ))}
            </span>
            <input className="d7-find" type="search" placeholder="Find a symbol" aria-label="Find a symbol" value={find} onChange={(e) => setFind(e.target.value)} />
          </span>
        </header>
        {q.isLoading ? <div><div className="d7-skel" /><div className="d7-skel" /><div className="d7-skel" /></div> : shown.length === 0 ? <p className="d7-empty">No calls match.</p> : (
          <div className="d7-tw"><table className="d7-t">
            <thead><tr>
              <th scope="col">Symbol</th><th scope="col" className="m-hide">Issued</th><th scope="col" className="m-hide" title="Call record: every card acted on inside the band">Entered</th>
              {showBook && <th scope="col" className="m-hide" title="Whether the ₹10L paper book also held this call">In ₹10L book</th>}
              <th scope="col" className="r m-hide" title="(fill − initial stop) ÷ fill">Risk at entry</th>
              <th scope="col" className="r m-hide" title="At the call record's sizing: min(2% risk, 20% notional) of a ₹10L base">Size</th>
              <th scope="col" className="r">Price return</th>
              <th scope="col" className="r m-hide" title="Price return minus the Nifty Midcap 150 TRI over the call's own holding window">Excess vs index</th>
              <th scope="col" className="r">R</th>
              <th scope="col">Outcome · status</th>
            </tr></thead>
            <tbody>{shown.map((r) => <Row key={r.id} r={r} latestWeek={latestWeek} showBook={showBook} />)}</tbody>
          </table></div>
        )}
      </section>

      <Breakdowns data={q.data?.breakdowns} />

      <Definitions showBook={showBook} />
      <HybridReconciliation t={q.data?.hybrid_reconciliation} />
      <footer className="d7-disc">{DISCLAIMER} Not SEBI-registered. Returns and P&amp;L are before taxes; closed-call P&amp;L is after the engine’s cost model, open-call P&amp;L before costs. This is a forward paper record, not certified.</footer>
    </div>
  );
}
