/**
 * Research charts.
 *   RDistribution  histogram of R across filled calls in 0.5R bins: closed calls solid, open calls (marked at the
 *                  latest close) outlined, so the two are distinguishable without colour alone.
 *   RecordCurve    the call record's step equity curve at engine sizing, the Nifty Midcap 150 TRI and the 60/40
 *                  forward record on one axis, indexed to 100 at the first call's entry (60/40 from its own start).
 */
import { useMemo } from 'react';
import LwChart from '@/components/charts/LwChart';

const BIN = 0.5;

export function rBins(rows) {
  const vals = (rows || []).filter((r) => (r.state === 'EXITED' || r.state === 'FILLED') && !r.corporate_action_pending && r.r_now != null);
  if (!vals.length) return [];
  const lo = Math.floor(Math.min(...vals.map((r) => r.r_now)) / BIN) * BIN;
  const hi = Math.floor(Math.max(...vals.map((r) => r.r_now)) / BIN) * BIN;
  const bins = [];
  for (let x = lo; x <= hi + 1e-9; x += BIN) bins.push({ from: +x.toFixed(2), closed: 0, open: 0 });
  vals.forEach((r) => {
    const i = Math.min(bins.length - 1, Math.floor((r.r_now - lo) / BIN + 1e-9));
    bins[i][r.state === 'EXITED' ? 'closed' : 'open'] += 1;
  });
  return bins;
}

export function RDistribution({ rows }) {
  const bins = useMemo(() => rBins(rows), [rows]);
  if (!bins.length) return <p className="d7-empty">No filled calls yet.</p>;
  const max = Math.max(...bins.map((b) => b.closed + b.open));
  const W = 560, H = 160, pad = 24, bw = (W - pad) / bins.length;
  const y = (v) => (v / max) * (H - 36);
  const zero = bins.findIndex((b) => b.from === 0);
  return (
    <figure className="d7-fig">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Distribution of R across ${bins.reduce((s, b) => s + b.closed + b.open, 0)} filled calls, in half-R bins`} className="d7-hist">
        {zero >= 0 && <line x1={pad + zero * bw} x2={pad + zero * bw} y1={4} y2={H - 20} className="d7-hist-zero" />}
        {bins.map((b, i) => {
          const x = pad + i * bw + 1;
          const hc = y(b.closed), ho = y(b.open);
          return (
            <g key={b.from}>
              <title>{`${b.from}R to ${b.from + BIN}R: ${b.closed} closed, ${b.open} open`}</title>
              {b.closed > 0 && <rect x={x} width={bw - 2} y={H - 20 - hc} height={hc} className={b.from < 0 ? 'd7-hist-c down' : 'd7-hist-c up'} />}
              {b.open > 0 && <rect x={x + 0.5} width={bw - 3} y={H - 20 - hc - ho} height={ho} className="d7-hist-o" />}
              {(i % 2 === 0) && <text x={x + bw / 2} y={H - 6} textAnchor="middle" className="d7-hist-t">{b.from}</text>}
            </g>
          );
        })}
      </svg>
      <figcaption className="d7-sub2"><span className="d7-key c" /> closed (final R) <span className="d7-key o" /> open (marked at the latest close) · bins of {BIN}R</figcaption>
    </figure>
  );
}

const css = (v, f) => (typeof window === 'undefined' ? f : getComputedStyle(document.documentElement).getPropertyValue(v).trim() || f);
// lightweight-charts needs strictly increasing times: keep the last value per date
const uniq = (pts) => Object.values(Object.fromEntries((pts || []).map((p) => [p.date, { time: p.date, value: p.value }])))
  .sort((a, b) => (a.time < b.time ? -1 : 1));

/** Max and current drawdown of an indexed curve, in percent (negative or 0). Used for capital books only. */
export function drawdowns(points) {
  let peak = -Infinity, max = 0, now = 0;
  (points || []).forEach((p) => { peak = Math.max(peak, p.value); now = (p.value / peak - 1) * 100; max = Math.min(max, now); });
  return { max, now };
}

const rTxt = (v) => (v == null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}R`);

/**
 * The call record in R (owner 2026-11-30): cumulative net R, equal risk per call. Not a rupee NAV: the call record
 * holds every card at ₹2L, often 15+ at once, so a ₹10L base overstated its swings.
 */
export function RCurve({ curve }) {
  const series = useMemo(() => (curve?.points?.length
    ? [{ type: 'line', title: 'Call record, cumulative net R', color: css('--acc', '#F0B429'),
        data: Object.values(Object.fromEntries(curve.points.map((p) => [p.date, { time: p.date, value: p.r }]))).sort((x, y) => (x.time < y.time ? -1 : 1)) }]
    : []), [curve]);
  if (!series.length) return <p className="d7-empty">No filled calls yet.</p>;
  return (
    <figure className="d7-fig">
      <p className="d7-sub2" data-testid="curve-dd">Cumulative <b data-num>{rTxt(curve.final_r)}</b> · max drawdown (closed calls only) <b data-num>{rTxt(curve.max_dd_closed_r ?? curve.max_dd_r)}</b> · from peak now <b data-num>{rTxt(curve.current_dd_r)}</b> · {curve.n_closed} closed, {curve.n_open} open (marked)</p>
      <p className="d7-sub2" data-testid="curve-dd-note">Full drawdown with open calls marked daily from the 5 Dec 2026 scan.</p>
      <LwChart series={series} height={220} monthTicks label="Call record: cumulative net R, equal risk per call" priceFormat={{ type: 'price', precision: 1, minMove: 0.1 }} />
      <figcaption className="d7-sub2">
        In R, not rupees: the call record holds every card at ₹2L, often 15 or more at once, so a ₹10L base overstated its swings.
        Closed calls at their final net R on the exit date; open calls marked at the latest close.
      </figcaption>
    </figure>
  );
}

/** Benchmarks on their own axis, indexed to 100 — they are capital returns and cannot be compared with R. */
export function BenchmarksPanel({ curve }) {
  const series = useMemo(() => {
    if (!curve) return [];
    const re = (pts) => { const b = pts?.[0]?.value; return b ? pts.map((p) => ({ date: p.date, value: (p.value / b) * 100 })) : []; };
    return [
      ...(curve.tri?.length ? [{ type: 'line', title: 'Midcap 150 TRI', data: uniq(re(curve.tri)), color: css('--ink-3', '#7A8494'), width: 1 }] : []),
      ...(curve.bench_6040?.length ? [{ type: 'line', title: '60/40 forward', data: uniq(re(curve.bench_6040)), color: css('--up', '#20C4A0'), width: 1, dashed: true }] : []),
    ];
  }, [curve]);
  if (!series.length) return <p className="d7-empty">No benchmark data yet.</p>;
  return (
    <figure className="d7-fig">
      <LwChart series={series} height={140} label="Benchmarks indexed to 100: Nifty Midcap 150 TRI and the 60/40 forward record" priceFormat={{ type: 'price', precision: 1, minMove: 0.1 }} />
      <figcaption className="d7-sub2">Benchmarks, not comparable in R. Each line = 100 at its own first point: the TRI from the first call’s entry (through {curve.tri_through || '—'}), the 60/40 from its own start{curve.bench_6040_start ? ` (${curve.bench_6040_start})` : ''}.</figcaption>
    </figure>
  );
}

export function Breakdowns({ data }) {
  if (!data) return null;
  const table = (title, rows, note) => (
    <div className="d7-bd">
      <h3 className="d7-h3">{title}{note && <span className="d7-qty">{note}</span>}</h3>
      {!rows?.length ? <p className="d7-empty">No filled calls yet.</p> : (
        <table className="d7-t d7-t-compact"><thead><tr><th scope="col">{title.replace('By ', '')}</th><th scope="col" className="r">n</th><th scope="col" className="r">closed</th><th scope="col" className="r">Expectancy</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.key} className="d7-static"><th scope="row">{r.key}</th><td className="r" data-num>{r.n}</td><td className="r d7-muted" data-num>{r.n_closed}</td>
              <td className={`r ${r.expectancy_r > 0 ? 'up' : r.expectancy_r < 0 ? 'down' : ''}`} data-num>{r.expectancy_r == null ? '—' : `${r.expectancy_r > 0 ? '+' : r.expectancy_r < 0 ? '−' : ''}${Math.abs(r.expectancy_r).toFixed(2)}R`}</td></tr>
          ))}</tbody></table>
      )}
    </div>
  );
  return (
    <section className="d7-panel" aria-labelledby="bd-h">
      <header className="d7-panel-head"><h2 id="bd-h">Expectancy by group</h2><span className="d7-panel-meta">filled calls, open marked at the close</span></header>
      <div className="d7-bds">
        {table('By month issued', data.month)}
        {table('By grade', data.grade, data.grade?.length === 1 ? 'every call so far is one grade' : null)}
        {table('By sector', data.sector, 'static label, not point-in-time')}
      </div>
    </section>
  );
}
