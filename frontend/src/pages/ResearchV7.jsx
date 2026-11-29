/**
 * Research — product definition §13 (docs/DESIGN_BRIEF_V5.md): ONLY the calls we have issued and
 * how each has done since issue.
 * Source: GET /api/signals/issued-calls (useIssuedCalls) → results/issued_calls.json, built by
 * scripts/issued_calls.py from the write-once weekly card archives joined to the signal ledger.
 * One row per PUBLISHED buy card — including the ones whose buy window closed without a fill, which
 * the old source (/signals/history, fills only) could not show. Row fields: ticker, issued_date (the
 * Friday the card was published), buy_window_start/end, band_low/high, stop, target, state
 * (WINDOW_OPEN | FILLED | NOT_FILLED | EXITED), not_filled_reason, entry_date, fill_price, exit_date,
 * exit_price, exit_reason, last_price, price_return_pct, total_return_pct (incl. dividends),
 * r_multiple, sessions, corporate_action_pending, book_10l_held. "Entered" is the call record (the uncapped
 * signal ledger: every card acted on inside the band); "In ₹10L book" says whether the capital book held it.
 * Display rules live in lib/issuedCalls.js (unit-tested): not-filled and window-open rows carry no
 * return; corporate-action-pending rows show that instead of a return; averages are over filled
 * calls only and leave both out.
 */
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import useIssuedCalls from '@/hooks/queries/useIssuedCalls';
import Spark from '@/components/charts/Spark';
import { DISCLAIMER } from '@/lib/signalCopy';
import { STATE, FILTERS, outcome, returnCell, summarize, sortRows, matchesFilter, hasReturn, bookLabel, unrecordedExits } from '@/lib/issuedCalls';
import '@/styles/dashboard-v5.css';

const MINUS = '−';
const n = (v) => (v == null || v === '' || Number.isNaN(Number(v)) ? null : Number(v));
const fmt = (v, dp = 2) => { const x = n(v); if (x == null) return '—'; const s = Math.abs(x).toLocaleString('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp }); return `${x < 0 ? MINUS : ''}${s}`; };
// |v| below the display precision reads as flat, never as "−0.0%".
const pct = (v, dp = 1) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.5 * 10 ** -dp) return `${(0).toFixed(dp)}%`; return `${x > 0 ? '▲ +' : `▼ ${MINUS}`}${Math.abs(x).toFixed(dp)}%`; };
const rr = (v) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.005) return '0.00R'; return `${x > 0 ? '+' : MINUS}${Math.abs(x).toFixed(2)}R`; };
const tone = (v) => (n(v) == null || Math.abs(n(v)) < 0.05 ? '' : n(v) > 0 ? 'up' : 'down');
const dmy = (d) => (d ? new Date(d).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: '2-digit' }) : '—');

function Rail({ entry, stop, target, price }) {
  const e = n(entry), st = n(stop), t = n(target), p = n(price);
  if (e == null || st == null || t == null || t <= st) return <span className="d7-muted">—</span>;
  const span = t - st; const ePos = ((e - st) / span) * 100;
  const pPos = p == null ? null : Math.max(0, Math.min(100, ((p - st) / span) * 100));
  return (
    <span className="d7-rail" role="img" aria-label={`Stop ${fmt(st)}, entry ${fmt(e)}, target ${fmt(t)}${p != null ? `, last ${fmt(p)}` : ''}`}>
      <span className="d7-rail-risk" style={{ width: `${ePos}%` }} /><span className="d7-rail-rew" />
      <span className="d7-rail-entry" style={{ left: `${ePos}%` }} />
      {pPos != null && <span className={`d7-rail-now ${p >= e ? 'up' : 'down'}`} style={{ left: `${pPos}%` }} />}
    </span>
  );
}

function Row({ r, latestWeek }) {
  const [label, t] = outcome(r);
  const cell = returnCell(r);
  const filled = r.state === STATE.FILLED || r.state === STATE.EXITED;
  const isOpen = r.state === STATE.FILLED;
  const last = isOpen ? r.last_price : r.exit_price;
  const showR = r.state === STATE.EXITED && hasReturn(r);
  return (
    <tr className="d7-static">
      <th scope="row"><Link to={`/stock/${encodeURIComponent(r.ticker)}`}>{r.ticker}</Link>{r.issued_date === latestWeek && <span className="d7-flag">New</span>}</th>
      <td className="d7-muted" data-num>{dmy(r.issued_date)}</td>
      <td className="d7-muted" data-num>{filled ? dmy(r.entry_date) : r.state === STATE.WINDOW_OPEN ? <span className="d7-qty">until {dmy(r.buy_window_end)}</span> : '—'}</td>
      <td className="d7-muted">{filled || r.book_10l_held ? bookLabel(r.book_10l_held) : '—'}
        {unrecordedExits(r).map((t) => (
          <span key={t.trade_id} className="d7-qty" title={t.mismatch || undefined}>Exit not recorded{(r.book_10l || []).length > 1 ? ` (${dmy(t.entry_date)} fill)` : ''}</span>
        ))}
      </td>
      <td className="r" data-num>{filled ? fmt(r.fill_price) : <span className="d7-qty">{fmt(r.band_low)}–{fmt(r.band_high)}</span>}</td>
      <td className="r" data-num>{filled ? <>{fmt(last)}<span className="d7-qty">{isOpen ? 'latest close' : dmy(r.exit_date)}</span></> : '—'}</td>
      <td className="r d7-muted" data-num>{filled ? (r.sessions ?? '—') : '—'}</td>
      {cell.kind === 'value' ? (
        <>
          <td className={`r ${tone(cell.price)}`} data-num>{pct(cell.price)}</td>
          <td className={`r ${tone(cell.total)}`} data-num>{pct(cell.total)}</td>
        </>
      ) : (
        <td className="r d7-muted" colSpan={2} title={r.not_filled_detail || undefined}>{cell.text}</td>
      )}
      <td className={`r ${showR ? tone(r.r_multiple) : ''}`} data-num>{showR ? rr(r.r_multiple) : <span className="d7-muted">{isOpen ? 'open' : '—'}</span>}</td>
      <td><span className={`d7-tag ${t}`}>{label}</span></td>
      <td className="d7-col-rail">{isOpen ? <Rail entry={r.fill_price} stop={r.stop} target={r.target} price={r.last_price} /> : <span className="d7-muted" data-num>{fmt(r.stop)} → {fmt(r.target)}</span>}</td>
    </tr>
  );
}

export default function ResearchV7() {
  const q = useIssuedCalls();
  const [view, setView] = useState('all');
  const [find, setFind] = useState('');
  const rows = useMemo(() => sortRows(q.data?.rows), [q.data]);
  const s = useMemo(() => summarize(rows), [rows]);
  const latestWeek = rows[0]?.issued_date;
  const shown = rows.filter((r) => matchesFilter(r, view))
    .filter((r) => !find || String(r.ticker).toUpperCase().includes(find.trim().toUpperCase()));
  // chronological price-return series of the calls in the averages (oldest → newest)
  const series = useMemo(() => [...rows].reverse().filter(hasReturn).map((r) => n(r.price_return_pct) ?? 0), [rows]);

  return (
    <div className="d7">
      <header className="d7-head">
        <div>
          <h1>Research</h1>
          <p className="d7-sub">Every call we have published, filled or not, and how each filled call has done since — open calls at the latest daily close, closed calls at their exit.</p>
        </div>
        <p className="d7-fresh"><span className="d7-dot" aria-hidden />{rows.length ? `${rows.length} calls since ${dmy(rows[rows.length - 1]?.issued_date)}` : q.isLoading ? 'Loading…' : 'No calls yet'}</p>
      </header>

      {q.error && <div className="d7-panel"><p className="d7-empty">Couldn’t load the call record. Use Refresh in the strip above to retry.</p></div>}

      <dl className="d7-stats d7-stats-6" aria-label="Record of issued calls">
        <div><dt>Calls issued</dt><dd data-num>{q.isLoading ? '—' : s.issued}</dd><span className="d7-sub2">{s.windowOpen} with the window still open</span></div>
        <div><dt>Filled</dt><dd data-num>{s.filled}</dd><span className="d7-sub2">{s.open} open · {s.exited} exited</span></div>
        <div><dt>Not filled</dt><dd data-num>{s.notFilled}</dd><span className="d7-sub2">window closed, no fill</span></div>
        <div><dt>Fill rate</dt><dd data-num>{s.fillRate == null ? '—' : `${s.fillRate.toFixed(0)}%`}</dd><span className="d7-sub2">filled ÷ windows closed</span></div>
        <div><dt>Filled calls, avg return</dt><dd data-num className={tone(s.avgPrice)}>{pct(s.avgPrice)}</dd><Spark data={series} width={88} height={20} bars label="Price return of each filled call, oldest to newest" /></div>
        <div><dt>Incl. dividends</dt><dd data-num className={tone(s.avgTotal)}>{pct(s.avgTotal)}</dd><span className="d7-sub2">over {s.nAveraged} calls{s.caPending ? ` · ${s.caPending} CA pending left out` : ''}</span></div>
      </dl>

      <p className="d7-note d7-note-band">Averages are over filled calls only. Calls that were never filled carry no return, and a call frozen for a corporate-action review is left out until it is resolved. Losing calls exit quickly at their stop while winners stay open for weeks, so read open and exited calls together. This is a forward paper record, not certified.</p>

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
              <th scope="col">Symbol</th><th scope="col">Issued</th><th scope="col" title="Call record: every card acted on inside the band">Entered</th><th scope="col" title="Whether the ₹10L paper book also held this call">In ₹10L book</th>
              <th scope="col" className="r">Entry</th><th scope="col" className="r">Exit / last</th>
              <th scope="col" className="r">Sessions</th><th scope="col" className="r">Price return</th>
              <th scope="col" className="r">Total return</th><th scope="col" className="r">Plan result</th>
              <th scope="col">Outcome</th><th scope="col" className="d7-col-rail">Stop → target</th>
            </tr></thead>
            <tbody>{shown.map((r) => <Row key={r.id} r={r} latestWeek={latestWeek} />)}</tbody>
          </table></div>
        )}
      </section>

      <footer className="d7-disc">Issued = the Friday the call was published; Entered = the call record (every card acted on inside the band); In ₹10L book = whether the ₹10L paper book, which can fund only some calls, also held it. {DISCLAIMER} Not SEBI-registered. Price return = exit or latest daily close versus the fill. Total return adds cash dividends that went ex while the call was held. Plan result = the call’s own R-multiple, including partial exits. Returns are before costs and taxes.</footer>
    </div>
  );
}
