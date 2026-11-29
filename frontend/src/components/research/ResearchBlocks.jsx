/**
 * Research page blocks (docs/DESIGN_BRIEF_V5.md §10 register: d7 panels, ruled tables, mono right-aligned figures).
 *
 *   ThisWeekCalls   WINDOW_OPEN rows: buy band, stop, no-chase level, NSE sessions left, link to the card
 *   CallRecordPanel the call record (every card acted on inside the band) — shared, from issued_calls rows
 *   Book10lPanel    the ₹10L paper book + the 60/40 forward benchmark — owner-only payload (/api/research/book-10l)
 *   StatusChips     per-row status chips with a one-line tooltip (hover and keyboard focus)
 *   Definitions     the footer definitions list
 *
 * Every number is read from the payload as given; the only arithmetic here is the index → "return since start".
 */
import { Link } from 'react-router-dom';
import { callRecordStats, sessionsLeft } from '@/lib/issuedCalls';

const MINUS = '−';
const n = (v) => (v == null || v === '' || Number.isNaN(Number(v)) ? null : Number(v));
const fmt = (v, dp = 2) => { const x = n(v); if (x == null) return '—'; const s = Math.abs(x).toLocaleString('en-IN', { minimumFractionDigits: dp, maximumFractionDigits: dp }); return `${x < 0 ? MINUS : ''}${s}`; };
const inr = (v) => (n(v) == null ? '—' : `₹${fmt(v, 0)}`);
const pct = (v, dp = 1) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.5 * 10 ** -dp) return `${(0).toFixed(dp)}%`; return `${x > 0 ? '+' : MINUS}${Math.abs(x).toFixed(dp)}%`; };
const tone = (v) => (n(v) == null || Math.abs(n(v)) < 0.05 ? '' : n(v) > 0 ? 'up' : 'down');
const dmy = (d) => (d ? new Date(d).toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: '2-digit' }) : '—');
const sinceStart = (index) => (n(index) == null ? null : n(index) - 100);

export function StatusChips({ chips }) {
  if (!chips || !chips.length) return null;
  return chips.map((c) => (
    <span key={c.key} className={`d7-chip ${c.tone || ''}`} tabIndex={0} data-tip={c.tip} aria-label={`${c.label}. ${c.tip}`}>
      {c.label}
    </span>
  ));
}

export function ThisWeekCalls({ rows, loading, asOf, today }) {
  return (
    <section className="d7-panel" aria-labelledby="week-h">
      <header className="d7-panel-head">
        <h2 id="week-h">This week’s calls</h2><span className="d7-count" data-num>{rows.length}</span>
        <span className="d7-panel-meta">buy window open{asOf ? ` · record as of ${dmy(asOf)}` : ''}</span>
      </header>
      {loading ? <div className="d7-skel" /> : rows.length === 0 ? (
        <p className="d7-empty">No calls this week. New calls are published on Friday after the close.</p>
      ) : (
        <div className="d7-tw"><table className="d7-t">
          <thead><tr>
            <th scope="col">Symbol</th><th scope="col" className="r">Buy band</th><th scope="col" className="r">Stop</th>
            <th scope="col" className="r" title="The highest opening price the no-chase rule accepts: 20% above the 44-week average">No-chase above</th>
            <th scope="col" className="r" title="NSE sessions left in the buy window, today included">Sessions left</th>
            <th scope="col"><span className="sr-only">Card</span></th>
          </tr></thead>
          <tbody>{rows.map((r) => {
            const left = sessionsLeft(r, today);
            return (
              <tr key={r.id} className="d7-static">
                <th scope="row"><Link to={`/stock/${encodeURIComponent(r.ticker)}`}>{r.ticker}</Link></th>
                <td className="r" data-num>{fmt(r.band_low)}–{fmt(r.band_high)}</td>
                <td className="r down" data-num>{fmt(r.stop)}</td>
                <td className="r" data-num>{fmt(r.no_chase_price)}</td>
                <td className="r" data-num>{left == null ? '—' : left}<span className="d7-qty">until {dmy(r.buy_window_end)}</span></td>
                <td><Link className="d7-link" to="/this-week" aria-label={`Open the ${r.ticker} card`}>Card →</Link></td>
              </tr>
            );
          })}</tbody>
        </table></div>
      )}
    </section>
  );
}

function StatList({ label, items }) {
  return (
    <dl className="d7-kv d7-kv-4" aria-label={label}>
      {items.map(([k, v, cls, sub]) => (
        <div key={k}><dt>{k}</dt><dd data-num className={cls || ''}>{v}</dd>{sub && <span className="d7-sub2">{sub}</span>}</div>
      ))}
    </dl>
  );
}

export function CallRecordPanel({ rows, loading }) {
  const s = callRecordStats(rows);
  return (
    <section className="d7-panel" aria-labelledby="rec-h">
      <header className="d7-panel-head"><h2 id="rec-h">Call record</h2><span className="d7-panel-meta">every card acted on inside the band</span></header>
      {loading ? <div className="d7-skel" /> : (
        <StatList label="Call record" items={[
          ['Calls', s.calls, '', 'filled inside the band'],
          ['Avg return', pct(s.avgReturn), tone(s.avgReturn), `over ${s.nAveraged} calls`],
          ['Win rate', s.winRate == null ? '—' : `${s.winRate.toFixed(0)}%`, '', s.nClosedScored ? `${s.wins} of ${s.nClosedScored} closed` : 'no closed calls yet'],
          ['Open · closed', `${s.open} · ${s.closed}`, '', 'positions'],
        ]} />
      )}
    </section>
  );
}

export function Book10lPanel({ data }) {
  const s = data?.summary || {};
  const bench = data?.benchmark || {};
  const rows = bench.rows || [];
  return (
    <section className="d7-panel" aria-labelledby="book-h">
      <header className="d7-panel-head">
        <h2 id="book-h">₹10L paper book</h2><span className="d7-panel-meta">what the portfolio held{data?.public ? '' : ' · owner only'}</span>
      </header>
      <StatList label="₹10L paper book" items={[
        ['Calls', s.closed ?? '—', '', 'closed trades'],
        ['Avg return', pct(s.avg_return_pct), tone(s.avg_return_pct), `over ${s.closed_exit_known ?? 0} with a known exit`],
        ['Win rate', s.win_rate_pct == null ? '—' : `${n(s.win_rate_pct).toFixed(0)}%`, '', s.closed_exit_known ? `${s.wins} of ${s.closed_exit_known}` : 'no closed trades yet'],
        ['Open · closed', `${s.open ?? 0} · ${s.closed ?? 0}`, '', 'positions'],
      ]} />
      <p className="d7-note" data-testid="book-capacity">{s.open ?? 0} positions (each capped at {s.position_cap_pct ?? 20}% of the book){n(s.book_value) != null ? ` · book value ${inr(s.book_value)}` : ''}</p>
      {(s.inferred > 0 || s.closed_exit_unknown > 0) && (
        <p className="d7-note">{s.inferred} of {s.closed} closed trades were inferred from the weekly archives, not recorded by the scan{s.closed_exit_unknown ? `; ${s.closed_exit_unknown} have no recorded exit and are left out of the return and win rate` : ''}.</p>
      )}
      <BenchmarkTable start={bench.start_date} rows={rows} />
    </section>
  );
}

export function BenchmarkTable({ start, rows }) {
  return (
    <div className="d7-bench">
      <h3 className="d7-h3">Beside the 60/40 benchmark<span className="d7-qty">both from {start ? dmy(start) : '—'} = 100</span></h3>
      {!rows.length ? <p className="d7-empty">The 60/40 forward benchmark has no weeks recorded yet.</p> : (
        <div className="d7-tw"><table className="d7-t d7-t-compact">
          <thead><tr>
            <th scope="col">Week</th><th scope="col" className="r">60/40 pre-tax NAV</th><th scope="col" className="r">60/40 after-tax NAV</th>
            <th scope="col" className="r">60/40 since start</th><th scope="col" className="r">₹10L book since start</th>
          </tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.friday} className="d7-static">
              <th scope="row" data-num>{r.week}<span className="d7-qty">{dmy(r.friday)}</span></th>
              <td className="r" data-num>{inr(r.pre_tax_nav)}</td>
              <td className="r" data-num>{inr(r.after_tax_nav)}</td>
              <td className={`r ${tone(sinceStart(r.pre_tax_index))}`} data-num>{pct(sinceStart(r.pre_tax_index), 2)}<span className="d7-qty">after tax {pct(sinceStart(r.after_tax_index), 2)}</span></td>
              <td className={`r ${tone(sinceStart(r.book_index))}`} data-num>{pct(sinceStart(r.book_index), 2)}<span className="d7-qty">{inr(r.book_nav)}</span></td>
            </tr>
          ))}</tbody>
        </table></div>
      )}
    </div>
  );
}

export function Definitions({ showBook = true }) {
  return (
    <dl className="d7-defs" aria-label="Definitions">
      <div><dt>Issued</dt><dd>the Friday the call was published.</dd></div>
      <div><dt>Entered</dt><dd>the call-record fill: every card acted on inside its band, whatever capital was free.</dd></div>
      {showBook && <div><dt>In ₹10L book</dt><dd>held by the ₹10L paper portfolio, which funds only the calls that fit its cash (each position capped at 20% of the book). It differs from the call record for that reason.</dd></div>}
      <div><dt>Price return</dt><dd>exit or latest daily close versus the fill; total return adds cash dividends that went ex while held.</dd></div>
      <div><dt>Plan result</dt><dd>the call’s own R-multiple, including partial exits. Returns are before costs and taxes.</dd></div>
    </dl>
  );
}
