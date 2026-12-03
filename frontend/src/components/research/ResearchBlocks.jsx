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
import { sessionsLeft } from '@/lib/issuedCalls';
import { buyBand } from '@/lib/buyBand';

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
            const left = sessionsLeft(r, today) ?? r.sessions_left ?? null;
            return (
              <tr key={r.id} className="d7-static">
                <th scope="row"><Link to={`/stock/${encodeURIComponent(r.ticker)}`}>{r.ticker}</Link></th>
                <td className="r" data-num data-testid="buy-band">{buyBand(r, fmt)}</td>
                <td className="r down" data-num>{fmt(r.stop)}</td>
                <td className="r" data-num data-testid="no-chase">{fmt(r.no_chase_above ?? r.no_chase_price)}</td>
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

const rfmt = (v, dp = 2) => { const x = n(v); if (x == null) return '—'; if (Math.abs(x) < 0.5 * 10 ** -dp) return `${(0).toFixed(dp)}R`; return `${x > 0 ? '+' : MINUS}${Math.abs(x).toFixed(dp)}R`; };
const ci = (c) => (Array.isArray(c) ? `90% CI ${rfmt(c[0])} to ${rfmt(c[1])}` : 'interval needs 2+ calls');
const sinr = (v) => (n(v) == null ? '—' : `${n(v) < 0 ? MINUS : n(v) > 0 ? '+' : ''}₹${fmt(Math.abs(n(v)), 0)}`);

/**
 * The risk-aware headline. Reads the numbers exactly as the payload gives them (issued_calls.json risk_summary,
 * or the ₹10L book's summary.risk); nothing is recomputed here.
 */
export function RiskStats({ label, closed, all, pnl, rod, excessClosed, excessAll, nExcessClosed, nExcessAll, nClosed, ready = 40, tooEarly }) {
  const c = closed || {}; const a = all || {};
  return (
    <>
      {tooEarly && (
        <p className="d7-banner" role="note" data-testid="too-early"><b>Too early to judge: {nClosed} of {ready} closed calls.</b> Closed calls skew to losers early: stops exit fast, winners run.</p>
      )}
      <dl className="d7-kv d7-kv-4" aria-label={label}>
        <div><dt>Expectancy, closed</dt><dd data-num className={tone(c.expectancy_r)} data-testid="exp-closed">{rfmt(c.expectancy_r)}</dd><span className="d7-sub2">{ci(c.expectancy_ci90)} · n {c.n ?? 0}</span></div>
        <div><dt>Expectancy, all</dt><dd data-num className={tone(a.expectancy_r)} data-testid="exp-all">{rfmt(a.expectancy_r)}</dd><span className="d7-sub2">{a.n == null ? 'open marked at the close' : `${ci(a.expectancy_ci90)} · n ${a.n}`}</span></div>
        <div><dt>Win rate · profit factor</dt><dd data-num data-testid="win-pf">{a.win_rate_pct == null ? '—' : `${n(a.win_rate_pct).toFixed(0)}%`} · {a.profit_factor == null ? '—' : n(a.profit_factor).toFixed(2)}</dd><span className="d7-sub2">avg win {rfmt(a.avg_win_r)} · avg loss {rfmt(a.avg_loss_r)}</span></div>
        <div><dt>P&amp;L at engine sizing</dt><dd data-num className={tone(pnl)} data-testid="pnl">{sinr(pnl)}</dd><span className="d7-sub2">{rod == null ? '—' : pct(rod, 2)} on deployed capital</span></div>
      </dl>
      {(excessClosed !== undefined) && (
        <p className="d7-note" data-testid="excess">Average excess return vs the Nifty Midcap 150 TRI: closed <b className={tone(excessClosed)}>{pct(excessClosed, 2)}</b> (n {nExcessClosed ?? 0}) · all <b className={tone(excessAll)}>{pct(excessAll, 2)}</b> (n {nExcessAll ?? 0}).</p>
      )}
    </>
  );
}

/** "average loss −1.45R vs designed −1R …" — every number from the record's loss_overshoot block. */
export function LossOvershoot({ o }) {
  if (!o || o.avg_loss_r == null) return null;
  const gap = o.stop_gap_cost_r;
  return (
    <p className="d7-note" data-testid="loss-overshoot">
      Average loss <b className="down">{rfmt(o.avg_loss_r)}</b> vs designed {rfmt(o.designed_r)} (n {o.n_losses}): the weekly-close stop fills at
      Monday’s open (gap cost about {n(o.overshoot_r).toFixed(2)}R per loss{gap != null && o.n_stop_exits ? `; ${n(gap).toFixed(2)}R on the ${o.n_stop_exits} pure stop exits` : ''}). Intraday stops were tested and cut the edge (finding 0105).
    </p>
  );
}

/**
 * One expectancy cell. Hybrid R is the headline (owner 2026-12-03; IDEA-26 / #244): net R x stop distance /
 * max(stop distance, 1 weekly ATR13 at the signal week). Designed R (net R on the stop distance alone) and excess
 * hybrid R (vs the Midcap 150 TRI over the same days) sit beside it, labelled. Older records without hybrid fields
 * fall back to designed R.
 */
function ExpCell({ label, b, testid, extra }) {
  const hyb = b.expectancy_r_hybrid != null;
  const head = hyb ? b.expectancy_r_hybrid : b.expectancy_r_net;
  return (
    <div>
      <dt>{`Expectancy, ${label} (${hyb ? 'hybrid R, net' : 'net'})`}</dt>
      <dd data-num className={tone(head)} data-testid={testid}>{rfmt(head)}</dd>
      <span className="d7-sub2">{ci(hyb ? b.expectancy_hybrid_ci90 : b.expectancy_ci90)} · {extra}</span>
      {hyb && <span className="d7-sub2" data-testid={`${testid}-designed`}>designed R {rfmt(b.expectancy_r_net)} · excess hybrid R {rfmt(b.expectancy_r_excess_hybrid)}</span>}
    </div>
  );
}

/**
 * The trade-accounting standard's headline (owner 2026-11-29): NET of every charge incl. dividends is the
 * headline; engine-cost net and the statutory adjustment beside it; equal- and capital-weighted returns.
 */
export function AccountingStats({ acct, basis, tranchesAsOf }) {
  if (!acct || !acct.closed) return null;
  const c = acct.closed; const a = acct.all || {};
  const inrS = (v) => sinr(v);
  return (
    <>
      {acct.too_early && (
        <p className="d7-banner" role="note" data-testid="too-early"><b>Too early to judge: {acct.n_closed} of {acct.ready_closed} closed calls.</b> Closed calls skew to losers early: stops exit fast, winners run.</p>
      )}
      <dl className="d7-kv d7-kv-4" aria-label="Call record, net of all charges">
        <ExpCell label="closed" b={c} testid="exp-closed" extra={`n ${c.n} · gross ${rfmt(c.expectancy_r_gross)}`} />
        <ExpCell label="all" b={a} testid="exp-all" extra={`n ${a.n ?? 0}, open marked`} />
        <div><dt>Win rate · profit factor</dt><dd data-num data-testid="win-pf">{a.win_rate_pct == null ? '—' : `${n(a.win_rate_pct).toFixed(0)}%`} · {a.profit_factor == null ? '—' : n(a.profit_factor).toFixed(2)}</dd><span className="d7-sub2">by whole-trade net P&amp;L · avg win {rfmt(a.avg_win_r)} · loss {rfmt(a.avg_loss_r)}</span></div>
        <div><dt>Net P&amp;L, all</dt><dd data-num className={tone(a.net_inr)} data-testid="pnl">{inrS(a.net_inr)}</dd><span className="d7-sub2">capital-weighted {pct(a.capital_weighted_return_pct, 2)} · equal-weighted {pct(a.equal_weighted_return_pct, 2)}</span></div>
      </dl>
      <p className="d7-note" data-testid="cost-split">
        Costs, all filled calls: gross {inrS(a.gross_inr)} → engine-cost net {inrS(a.engine_net_inr)} → statutory charges {inrS(-(a.statutory_inr || 0))} →
        plus dividends {inrS(a.dividends_inr)} = <b>net {inrS(a.net_inr)}</b>. Closed only: net {inrS(c.net_inr)} ({pct(c.capital_weighted_return_pct, 2)} of capital).
      </p>
      <p className="d7-note" data-testid="excess">Average excess vs the Midcap 150 TRI over each trade’s own days: closed <b className={tone(c.avg_excess_pct)}>{pct(c.avg_excess_pct, 2)}</b> (n {c.n_excess}) · all <b className={tone(a.avg_excess_pct)}>{pct(a.avg_excess_pct, 2)}</b> (n {a.n_excess}); the rest read “n/a, benchmark data ends”.</p>
      {acct.excluded?.n > 0 && <p className="d7-note" data-testid="excluded">{acct.excluded.n} filled calls are left out of the averages until recorded: {acct.excluded.reasons.join('; ')}.</p>}
      <p className="d7-note" data-testid="basis">{basis === 'tranches'
        ? `Exact: every tranche from the engine (as of ${tranchesAsOf}).`
        : 'Provisional until the 5 Dec 2026 scan writes every tranche: closed trades use the ledger’s net P&L and the card stop; open trades with unrecorded partial exits are left out.'}</p>
    </>
  );
}

export function CallRecordPanel({ risk, loading, acct, basis, tranchesAsOf }) {
  const r = risk || {};
  return (
    <section className="d7-panel" aria-labelledby="rec-h">
      <header className="d7-panel-head"><h2 id="rec-h">Call record</h2><span className="d7-panel-meta">every card acted on inside the band</span></header>
      {loading ? <div className="d7-skel" /> : acct?.closed ? (
        <AccountingStats acct={acct} basis={basis} tranchesAsOf={tranchesAsOf} />
      ) : (
        <RiskStats label="Call record" closed={r.closed} all={r.all} pnl={r.pnl_inr} rod={r.return_on_deployed_pct}
          excessClosed={r.avg_excess_closed_pct} excessAll={r.avg_excess_all_pct} nExcessClosed={r.n_excess_closed} nExcessAll={r.n_excess_all}
          nClosed={r.n_closed} ready={r.ready_closed} tooEarly={r.too_early} />
      )}
      {!loading && <LossOvershoot o={r.loss_overshoot} />}
      {!loading && r.open_partials_unrecorded > 0 && <p className="d7-note">{r.open_partials_unrecorded} open calls are marked without partial exits (the ledger does not record them for open trades).</p>}
    </section>
  );
}

export function Book10lPanel({ data }) {
  const s = data?.summary || {};
  const k = s.risk || {};
  const bench = data?.benchmark || {};
  const rows = bench.rows || [];
  return (
    <section className="d7-panel" aria-labelledby="book-h">
      <header className="d7-panel-head">
        <h2 id="book-h">₹10L paper book</h2><span className="d7-panel-meta">what the portfolio held{data?.public ? '' : ' · owner only'}</span>
      </header>
      <RiskStats label="₹10L paper book" closed={k} all={k} pnl={k.pnl_inr}
        rod={k.deployed_inr ? (n(k.pnl_inr) / n(k.deployed_inr)) * 100 : null}
        nClosed={k.n_closed ?? 0} ready={k.ready_closed} tooEarly={k.too_early} />
      {data?.excluding_annotated && (
        <p className="d7-note" data-testid="book-ex-annotated">
          Record: book return <b className={tone(data.excluding_annotated.record_return_pct)}>{pct(data.excluding_annotated.record_return_pct, 2)}</b> since ₹10L.
          Separately, excluding {data.excluding_annotated.tickers.join(', ')} (entered only because of a vendor price error):
          <b className={tone(data.excluding_annotated.return_pct)}> {pct(data.excluding_annotated.return_pct, 2)}</b>. The record itself is unchanged.
        </p>
      )}
      <p className="d7-note">Open · closed: {s.open ?? 0} · {s.closed ?? 0}. The ₹10L book has no open-trade marks here, so its closed and all figures are the same.</p>
      <p className="d7-note" data-testid="book-capacity">{s.open ?? 0} positions (each capped at {s.position_cap_pct ?? 20}% of the book){n(s.book_value) != null ? ` · book value ${inr(s.book_value)}` : ''}</p>
      {(s.inferred > 0 || s.closed_exit_unknown > 0) && (
        <p className="d7-note">{s.inferred} of {s.closed} closed trades were inferred from the weekly archives, not recorded by the scan{s.closed_exit_unknown ? `; ${s.closed_exit_unknown} have no recorded exit and are left out of the return and win rate` : ''}.</p>
      )}
      <BenchmarkTable start={bench.start_date} rows={rows} />
      {(data?.lifecycle_notes || []).length > 0 && <LifecycleNotes notes={data.lifecycle_notes} />}
      {data?.tax_fy && <TaxValue t={data.tax_fy} />}
      {(data?.stop_causes?.rows || []).length > 0 && <StopCauses c={data.stop_causes} />}
    </section>
  );
}

/** Owner-only: the tax value of the ₹10L book's realised losses this financial year (CONFIRM WITH CA). */
/** Owner-only: lifecycle notes for the ₹10L book, with any corrected-NAV line labelled apart from the official record. */
export function LifecycleNotes({ notes }) {
  const corr = [...notes].reverse().find((n) => n.corrected);
  const c = corr?.corrected;
  return (
    <div className="d7-bench" data-testid="lifecycle-notes">
      <h3 className="d7-h3">Lifecycle notes<span className="d7-qty">results/lifecycle_notes.jsonl · they do not change the official status</span></h3>
      {c && (
        <p className="d7-note" data-testid="corrected-nav">
          <b>Corrected NAV (not the official record):</b> TECHM at exchange prices {pct(c.techm_corrected?.cum_return_pct, 2)} (max drawdown {pct(c.techm_corrected?.max_dd_weekly_pct, 2)}),
          also without GRAPHITE {pct(c.ex_graphite?.cum_return_pct, 2)}; recorded {pct(c.recorded?.cum_return_pct, 2)}. Official status stays {c.recorded?.status} until the TECHM restatement route corrects the record.
        </p>
      )}
      <ul className="d7-notes">{notes.map((n, i) => <li key={`${n.date}-${i}`} className="d7-sub2">{n.date} · {n.kind}: {n.text}</li>)}</ul>
    </div>
  );
}

/** Owner-only, display only: why each live stop happened (diagnostics/research/2026-12_stop_forensics.md). */
export function StopCauses({ c }) {
  const tally = Object.entries(c.tally || {}).map(([k, v]) => `${k} ${v}`).join(' · ');
  return (
    <div className="d7-bench" data-testid="stop-causes">
      <h3 className="d7-h3">{c.title || 'Why each stop happened'}<span className="d7-qty">{c.rows.length} live stops · {tally}</span></h3>
      <p className="d7-note">Dominant cause by a rule fixed before looking: {c.rule}. {c.caveat}</p>
      <div className="d7-tw"><table className="d7-t d7-t-compact">
        <thead><tr>
          <th scope="col">Symbol</th><th scope="col">Cause</th><th scope="col" className="r">R</th>
          <th scope="col" className="r" title="Share of the loss that beta x Midcap150 plus the peer cluster explain">Market + cluster</th>
          <th scope="col" className="r" title="Stop distance in daily ATR(63)">Stop / ATR</th>
          <th scope="col" className="r" title="R lost beyond the stop level">Gap-through</th>
          <th scope="col" className="r">Sessions</th><th scope="col">Notes</th>
        </tr></thead>
        <tbody>{c.rows.map((r) => (
          <tr key={`${r.ticker}-${r.entry_date}`} className="d7-static">
            <th scope="row">{r.ticker}{r.funded_10l ? <span className="d7-qty">₹10L</span> : null}<span className="d7-qty">{dmy(r.entry_date)} → {dmy(r.exit_date)}</span></th>
            <td>{r.cause}{r.flags?.length > 1 ? <span className="d7-qty">{r.flags.join(', ')}</span> : null}</td>
            <td className={`r ${tone(r.r)}`} data-num>{rfmt(r.r)}</td>
            <td className="r" data-num>{r.share_market_cluster == null ? '—' : `${Math.round(r.share_market_cluster * 100)}%`}</td>
            <td className="r" data-num>{fmt(r.stop_atr)}</td>
            <td className="r" data-num>{rfmt(r.gap_r)}</td>
            <td className="r" data-num>{r.sessions ?? '—'}</td>
            <td className="d7-sub2">{(r.notes || []).join(', ') || '—'}</td>
          </tr>
        ))}</tbody>
      </table></div>
    </div>
  );
}

export function TaxValue({ t }) {
  return (
    <div className="d7-bench" data-testid="tax-fy">
      <h3 className="d7-h3">Realised losses, {t.fy}<span className="d7-qty">CONFIRM WITH CA</span></h3>
      <dl className="d7-kv d7-kv-4" aria-label={`Realised gains and losses, ${t.fy}`}>
        <div><dt>STCL · STCG</dt><dd data-num>{inr(t.stcl)} · {inr(t.stcg)}</dd><span className="d7-sub2">held ≤ 12 months</span></div>
        <div><dt>LTCL · LTCG</dt><dd data-num>{inr(t.ltcl)} · {inr(t.ltcg)}</dd><span className="d7-sub2">held &gt; 12 months</span></div>
        <div><dt>Available to offset</dt><dd data-num>{inr(t.stcl_available)} ST · {inr(t.ltcl_available)} LT</dd><span className="d7-sub2">after set-off this year</span></div>
        <div><dt>Tax value</dt><dd data-num className="up">{inr(t.tax_value_if_offset)}</dd><span className="d7-sub2">if offset at {Math.round((t.rates?.stcg || 0) * 100)}% / {((t.rates?.ltcg || 0) * 100).toFixed(1)}% + cess · saved so far {inr(t.tax_saved_this_fy)}</span></div>
      </dl>
      <p className="d7-note" data-testid="tax-caveat"><b>Paper book, illustrative: your actual tax position depends on your real trades and gains. CONFIRM WITH CA.</b></p>
      <p className="d7-note">{t.caveat}{t.exit_unknown?.length ? ` ${t.exit_unknown.length} trades with no recorded exit are not counted.` : ''} Source: {t.source}.</p>
    </div>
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

/**
 * Hybrid R reconciliation (owner 2026-12-03): designed R and hybrid R, each gross and net, for closed / open / all
 * filled calls and for the headline's own population. Every number from the record's hybrid_reconciliation block.
 */
export function HybridReconciliation({ t }) {
  if (!t || !t.all) return null;
  const cols = [['designed_gross', 'Designed, gross'], ['designed_net', 'Designed, net'], ['hybrid_gross', 'Hybrid, gross'], ['hybrid_net', 'Hybrid, net']];
  const groups = [['closed', 'Closed'], ['open', 'Open (marked)'], ['all', 'All filled'], ['headline_population', 'Headline population']];
  return (
    <div data-testid="hybrid-recon">
      <div className="d7-tw"><table className="d7-t d7-t-compact" aria-label="Designed and hybrid R, gross and net">
        <thead><tr><th scope="col">Mean R per call</th>{cols.map(([k, l]) => <th key={k} scope="col" className="r">{l}</th>)}<th scope="col" className="r">n</th></tr></thead>
        <tbody>
          {groups.filter(([g]) => t[g]).map(([g, l]) => (
            <tr key={g} className="d7-static"><th scope="row">{l}</th>
              {cols.map(([k]) => <td key={k} className="r" data-num>{rfmt(t[g][k]?.mean)}</td>)}
              <td className="r d7-muted" data-num>{t[g].hybrid_net?.n ?? t[g].designed_net?.n}</td></tr>
          ))}
        </tbody>
      </table></div>
      {t.note && <p className="d7-note">{t.note}</p>}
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
