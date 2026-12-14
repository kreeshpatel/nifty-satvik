/**
 * ThisWeek — the single "do this" surface (/this-week).
 *
 * WHY: the week's actions were spread across three places — the Research table (what to buy), the
 * Portfolio outstanding strip (what to sell), and the daily monitor flags (what just triggered). The
 * user had to synthesise their own to-do list from all three. This page answers one question:
 * "what do I actually do this week?" — and every line carries the action that records it.
 *
 * It ADDS no new judgement: buys come from the model's actionable Grade-A book (sized with the
 * user's own saved capital + risk tier), exits come from the server-derived reconciliation items
 * (model plan − your ledger), and holds are positions with nothing outstanding. Recording a fill
 * clears the line, because reconciliation is derived rather than stored.
 *
 * MISSED EXITS (the "I didn't get out at my stop" case). The book's stop is a weekly-close stop
 * executed at the next open, so a sell the model booked LEAVES the weekly envelope on the following
 * Saturday — and the position the user still holds went dark on the one page meant to instruct it.
 * The daily monitor now re-prices every booked exit (`missed_exits`), reconciliation raises one only
 * for a user whose ledger still shows the shares, and this section states the cost of waiting in the
 * numbers that make it act-on-able: what the record sold at, when, and where the price is now. It is
 * NOT new advice — the exit is the model's own, already taken; only the drift is computed here.
 *
 * CADENCE (the honest version): the book is decided at the Saturday close, but this is NOT a
 * "do nothing until Saturday" product — the +2R tranche is a resting intraweek limit and a stop can
 * breach midweek. So the header states the next scan AND that a midweek trigger is acted on at the
 * next open, matching the engine (weekly-close decision, next-open execution).
 */
import { ListChecks } from 'lucide-react';
import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { toast } from 'sonner';
import { useSignals } from '@/hooks/queries/useSignals';
import { useReconciliation, useExecutionPositions, useRecordBuy } from '@/hooks/queries/useExecution';
import { useSizerConfig, useSizingPrefs, useUpdateSizingPrefs } from '@/hooks/queries/useSizingPrefs';
import { useQuoteBatch } from '@/hooks/queries/useQuoteBatch';
import ExecutionCaptureModal from '@/components/shared/ExecutionCaptureModal';
import { ColdStartDialog, useLessons } from '@/components/shared/Onboarding';
import { EmptyState } from '@/components/shared/EmptyState';
import { DISCLAIMER } from '@/lib/signalCopy';
import { sizePortfolio, SIZER_STATUS } from '@/lib/sizing';
import { cardStatus } from '@/lib/cards';
import '@/styles/this-week.css';
import '@/styles/dashboard-v5.css';

const IST_OFFSET_MIN = 330;
const fmtNum = (n) => (n == null ? '—' : Number(n).toLocaleString('en-IN', { maximumFractionDigits: 2 }));
const money0 = (n) => (n == null ? '—' : `₹${Math.round(Number(n)).toLocaleString('en-IN')}`);

/** Next Saturday 18:00 IST (the weekly scan), as {when, inWords}. */
function nextScan(now = new Date()) {
  const istNow = new Date(now.getTime() + (IST_OFFSET_MIN + now.getTimezoneOffset()) * 60000);
  const d = new Date(istNow);
  d.setHours(18, 0, 0, 0);
  const daysToSat = (6 - d.getDay() + 7) % 7;
  d.setDate(d.getDate() + daysToSat);
  if (d <= istNow) d.setDate(d.getDate() + 7);       // today's 18:00 already passed
  const hrs = Math.round((d - istNow) / 3600000);
  const inWords = hrs < 24 ? `in ${hrs} hour${hrs === 1 ? '' : 's'}`
    : `in ${Math.round(hrs / 24)} day${Math.round(hrs / 24) === 1 ? '' : 's'}`;
  return { when: d.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'long' }), inWords };
}

// The band the record actually buys inside.
//
// `entry_low/high` is the whole SIGNAL WEEK's candle, and its low IS the stop -- so quoting it as
// the buy band told the reader to "buy between 1,250.40 and 1,310.60" on a card whose real zone
// starts at 1,293.70, i.e. to buy AT the stop. Research was fixed on 2026-08-27 and this page was
// not, which left the two surfaces printing different bands for the same name on the same day.
// One reading, one helper, both pages.
const buyLowOf = (s) => s?.buy_zone_low ?? s?.entry_low ?? s?.entry ?? null;
const buyHighOf = (s) => s?.buy_zone_high ?? s?.entry_high ?? s?.entry ?? null;

const signalIdOf = (s) => {
  const t = String(s?.ticker || s?.sym || '').toUpperCase();
  return s?.signal_id || (t && s?.signal_date ? `${t}__${s.signal_date}` : null);
};

const SEV_TONE = { high: 'bear', action: 'bull', warn: 'warn', info: 'info' };
// Summary chip tone -> the same ladder the sections use, so the header and the body can
// never imply different priorities.
const SUM_TONE = { missed: 'ns-chip--alarm', due: 'ns-chip--warn',
                   buy: 'ns-chip--brand', hold: 'ns-chip--quiet' };

/**
 * The sizing control — capital + risk tier, edited where the sizing is USED.
 *
 * It used to live only in the Research rail, which meant this page's own quantities depended on a
 * setting you could not reach from here: the empty state literally read "Set your capital on
 * Research → Position sizer". Research is where you read the case for a name; this is where the
 * book gets sized and taken, so the control belongs here and Research keeps one job.
 *
 * Both fields persist per-user through the same PUT /api/me/sizing-prefs the old card used, so
 * nothing about the stored value or the allocator changes — only where it is reachable.
 */
function SizingControl({ capital, tier, tiers, capPct, open, onToggle }) {
  const update = useUpdateSizingPrefs();
  const [draft, setDraft] = useState(capital == null ? '' : String(capital));
  useEffect(() => { setDraft(capital == null ? '' : String(capital)); }, [capital]);

  const commit = () => {
    const n = Number(draft);
    if (n > 0 && n !== capital) update.mutate({ default_capital: n });
  };

  return (
    <>
      <button type="button" className="tw-sizing-btn" onClick={onToggle} aria-expanded={open}>
        {capital
          ? `Sized to ${money0(capital)} · ${tier} · ${Math.round((tiers[tier] ?? 0.02) * 100)}% risk per trade`
          : 'Set your capital to see quantities'}
        <span aria-hidden="true"> {open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="tw-sizing">
          <label className="tw-sizing-l" htmlFor="tw-capital">
            Capital available <span>(free, for new buys)</span>
          </label>
          <input
            id="tw-capital" className="tw-sizing-in" type="number" inputMode="decimal"
            placeholder="e.g. 500000" value={draft}
            onChange={(e) => setDraft(e.target.value)} onBlur={commit}
            onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
          />
          <div className="tw-sizing-tiers" role="group" aria-label="Risk tier">
            {['medium', 'high'].map((t) => (
              <button key={t} type="button" className={`ns-btn${t === tier ? ' ns-btn--primary' : ''}`}
                      onClick={() => update.mutate({ risk_tier: t })}>
                {t === 'medium' ? 'Medium' : 'High'} · {Math.round((tiers[t] ?? 0) * 100)}%
              </button>
            ))}
          </div>
          <div className="tw-sizing-note">
            {Math.round((tiers[tier] ?? 0.02) * 100)}% risk per trade · at most {Math.round(capPct * 100)}% of
            capital in one name.
            {tier === 'high' && <> <span className="num-bear">High is aggressive — above the validated 2%.</span></>}
          </div>
        </div>
      )}
    </>
  );
}

export default function ThisWeek() {
  const onRecorded = useLessons();   // one-time tips after first buy / first +2R partial (Stage 6c)
  const signalsQuery = useSignals({ model: 'bhanushali' });
  const reconQuery = useReconciliation();
  const execQuery = useExecutionPositions();
  const cfgQuery = useSizerConfig();
  const prefsQuery = useSizingPrefs();
  const recordBuy = useRecordBuy();

  const [capture, setCapture] = useState(null);
  const [bulkOpen, setBulkOpen] = useState(false);
  const [sizingOpen, setSizingOpen] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);

  const rawSignals = useMemo(() => signalsQuery.data?.signals ?? [], [signalsQuery.data]);
  // The model's own book, held trades first, then this week's buy cards. Shown whether or not you
  // recorded the fill, because the stop, the +2R limit and the next exit are the model's plan
  // (restored 2026-11-13: the v7 redesign had removed the only page that showed them).
  const modelCards = useMemo(() => rawSignals
    .map((s) => ({ s, st: cardStatus(s) }))
    .sort((a, b) => (a.st.kind === b.st.kind ? 0 : a.st.kind === 'hold' ? -1 : 1)), [rawSignals]);
  const items = reconQuery.data?.items ?? [];
  const positions = useMemo(() => execQuery.data ?? [], [execQuery.data]);
  const openPositions = useMemo(
    () => positions.filter((p) => (Number(p.remaining_qty) || 0) > 0), [positions]);
  const heldIds = useMemo(() => new Set(openPositions.map((p) => p.signal_id)), [openPositions]);

  // ── BUY: the model's actionable book, minus what you already hold ──
  const buyCandidates = useMemo(() => rawSignals.filter((s) => {
    const a = (s.actionability || '').toUpperCase();
    const isBuy = a === 'BUY_OPEN' || a === 'ACTIONABLE_BUY';
    return isBuy && !s.bought_date && !heldIds.has(signalIdOf(s));
  }), [rawSignals, heldIds]);

  const quoteSyms = useMemo(
    () => [...new Set(buyCandidates.map((s) => (s.ticker || '').toUpperCase()).filter(Boolean))],
    [buyCandidates]);
  const quotes = useQuoteBatch(quoteSyms, { enabled: quoteSyms.length > 0 }).data ?? null;

  const capital = prefsQuery.data?.default_capital ?? null;
  const tier = prefsQuery.data?.risk_tier ?? 'medium';
  const tierPct = cfgQuery.data?.tiers?.[tier] ?? 0.02;
  const capPct = cfgQuery.data?.position_cap_pct ?? 0.20;

  // Sized with the user's OWN saved capital + tier — the same pure allocator the Research sizer uses,
  // so "take the book" here and "Calculate" there can never disagree.
  const sized = useMemo(() => {
    if (!capital || buyCandidates.length === 0) return null;
    return sizePortfolio({
      signals: buyCandidates.map((s) => ({
        signalId: signalIdOf(s), sym: (s.ticker || '').toUpperCase(), entry: s.entry, stop: s.stop,
        buyHigh: buyHighOf(s) ?? s.entry, ltp: quotes?.[(s.ticker || '').toUpperCase()]?.last_price ?? s.current_price,
      })),
      heldSignalIds: [...heldIds], capital, tierPct, capPct,
    });
  }, [buyCandidates, capital, tierPct, capPct, heldIds, quotes]);

  const fundedRows = useMemo(
    () => (sized?.rows ?? []).filter((r) => r.status === SIZER_STATUS.FUNDED), [sized]);

  const exits = items.filter((i) => i.type === 'SELL_DUE' || i.type === 'STALE_HOLD');
  // Rendered in their OWN section rather than folded into "Exits due": an exit that is still due is
  // on-plan, and one you have already missed is not. Collapsing the two would let the urgent case
  // inherit the calm copy of the ordinary one.
  const missedExits = items.filter((i) => i.type === 'MISSED_EXIT');
  const actionable = [...exits, ...missedExits];
  const quietHolds = openPositions.filter((p) => !actionable.some((e) => e.signal_id === p.signal_id));

  // The page's own shape, stated before it is scrolled. Ordered the way the sections are — sells
  // before buys — so the summary and the body can never imply different priorities. Holds are
  // counted but toned down: they are the absence of work, not a fifth item on the list.
  const summary = [
    missedExits.length && { k: 'missed', n: missedExits.length, label: missedExits.length === 1 ? 'missed exit' : 'missed exits' },
    exits.length && { k: 'due', n: exits.length, label: exits.length === 1 ? 'exit due' : 'exits due' },
    buyCandidates.length && { k: 'buy', n: buyCandidates.length, label: buyCandidates.length === 1 ? 'buy open' : 'buys open' },
    quietHolds.length && { k: 'hold', n: quietHolds.length, label: 'holding' },
  ].filter(Boolean);

  const loading = signalsQuery.isLoading || reconQuery.isLoading || execQuery.isLoading;
  const nothingToDo = !loading && buyCandidates.length === 0 && actionable.length === 0;
  const scan = nextScan();

  const sigFor = (signalId) => {
    const s = rawSignals.find((x) => signalIdOf(x) === signalId);
    if (!s) return null;
    return {
      sym: (s.ticker || '').toUpperCase(), signalId, entry: s.entry, stop: s.stop, target: s.target,
      exitLevel: s.exit_plan?.tranches?.find((t) => t.type === 'runner')?.level ?? null,
      current_price: s.current_price,
    };
  };

  /** #3 — record the whole sized book in one action (edit exceptions afterwards). */
  const takeTheBook = async () => {
    setBulkBusy(true);
    let ok = 0;
    for (const r of fundedRows) {
      try {
        await recordBuy.mutateAsync({
          signal_id: r.signalId, ticker: r.sym, qty: r.qty, price: r.entry,
          risk_tier_at_buy: tier,
        });
        ok += 1;
      } catch { /* the hook toasts; keep going so one failure doesn't strand the rest */ }
    }
    setBulkBusy(false);
    setBulkOpen(false);
    toast.success(`Recorded ${ok} of ${fundedRows.length} buys`, {
      description: 'Edit any that filled at a different price from Portfolio → the position’s trail.',
    });
  };

  if (signalsQuery.error) {
    return <div className="ns-page"><EmptyState title="Couldn’t load this week" body="Try again shortly." /></div>;
  }

  return (
    <div className="ns-page">
      <header className="d7-head">
        <div>
          <h1>This week</h1>
          <p className="d7-sub">Everything the model expects of you, in one place. Recording a fill clears its line.</p>
        </div>
        <p className="d7-fresh"><span className="d7-dot" aria-hidden />Next scan {scan.when}, 18:00 IST · {scan.inWords}</p>
      </header>

      <dl className="d7-stats tw-stats" aria-label="This week at a glance">
        {[['missed', 'Missed exits'], ['due', 'Exits due'], ['buy', 'Buys open'], ['hold', 'Holding']].map(([k, label]) => {
          const it = summary.find((s2) => s2.k === k);
          const v = it ? it.n : 0;
          return <div key={k}><dt>{label}</dt><dd data-num className={v && k === 'missed' ? 'down' : v && k !== 'hold' ? 'acc' : ''}>{loading ? '—' : v}</dd></div>;
        })}
        <div className="tw-stats-note"><dt>Cadence</dt><dd className="tw-cad">Decided at the Saturday close. If a stop or your +2R limit triggers midweek, act at the next market open.</dd></div>
      </dl>

      {loading && <div className="ns-card ns-prose">Loading this week’s actions…</div>}

      {nothingToDo && (
        <div className="ns-card tw-nothing">
          <div className="tw-nothing-title">Nothing to do this week.</div>
          <div className="ns-prose">
            No new buys cleared the gate and nothing you hold needs action. Sitting on your hands is
            what the backtest assumes you do between scans — idle is the strategy working.
          </div>
        </div>
      )}

      {/* ── MISSED EXITS FIRST: the model is already flat and you are not, so this is the
           only section where every day of delay has a running cost. Sells before buys
           throughout — acting late on an exit costs more than acting late on an entry. ── */}
      {missedExits.length > 0 && (
        <section className="ns-section">
          <div className="ns-section-h">
            <h2>Missed exits <span className="ns-count ns-count--alarm">{missedExits.length}</span></h2>
            <span className="ns-section-sub">
              The model has already sold these. Re-checked every day until you record the sell.
            </span>
          </div>
          {missedExits.map((it) => {
            const drift = Number(it.drift_pct);
            const hasDrift = Number.isFinite(drift);
            return (
              <div className="ns-row ns-row--alarm" key={`${it.signal_id}-missed`}>
                <div className="ns-row-l">
                  <span className="ns-dot num-bear" />
                  <div>
                    <div className="ns-sym">
                      {it.ticker}
                      <span className="ns-tag">sold {it.due_date}</span>
                    </div>
                    <div className="ns-meta">
                      The record sold at <b className="tnum">{fmtNum(it.due_price)}</b>
                      {it.cause ? <> — {it.cause}</> : null}.{' '}
                      Now <b className="tnum">{fmtNum(it.last_close)}</b>
                      {hasDrift && (
                        <>
                          {' '}(<span className={`tnum ${drift < 0 ? 'num-bear' : 'num-bull'}`}>
                            {drift > 0 ? '+' : ''}{drift.toFixed(1)}%
                          </span>{' '}vs the model's exit)
                        </>
                      )}
                      {it.r_at_exit != null && (
                        <> · booked <b className="tnum">{Number(it.r_at_exit).toFixed(2)}R</b></>
                      )}
                    </div>
                    <div className="ns-meta ns-meta--do">Sell the remainder at market at the next open.</div>
                  </div>
                </div>
                <div className="ns-row-r">
                  <span className="ns-num">{it.remaining_qty} held</span>
                  <button
                    type="button" className="ns-btn ns-btn--primary"
                    onClick={() => {
                      const sig = sigFor(it.signal_id) || {
                        // The card is GONE from the envelope once the model books the exit — which is
                        // exactly when this item exists — so fall back to the item's own numbers
                        // rather than sending the user off to another page to do the same thing.
                        sym: it.ticker, signalId: it.signal_id, current_price: it.last_close,
                        entry: it.entry, stop: it.stop,
                      };
                      setCapture({ mode: 'sell', sig, tranche: 'manual' });
                    }}
                  >
                    Record sell
                  </button>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* ── EXITS DUE: on-plan sells, after the off-plan ones above ── */}
      {exits.length > 0 && (
        <section className="ns-section">
          <div className="ns-section-h">
            <h2>Exits due <span className="ns-count">{exits.length}</span></h2>
            <span className="ns-section-sub">From the model’s plan vs your recorded ledger</span>
          </div>
          {exits.map((it) => (
            <div className="ns-row" key={`${it.signal_id}-${it.type}`}>
              <div className="ns-row-l">
                <span className={`ns-dot num-${SEV_TONE[it.severity] || 'info'}`} />
                <div>
                  <div className="ns-sym">{it.ticker}</div>
                  <div className="ns-meta">{it.message}</div>
                </div>
              </div>
              <div className="ns-row-r">
                <span className="ns-num">{it.remaining_qty} held</span>
                <button
                  type="button" className="ns-btn ns-btn--primary"
                  onClick={() => {
                    const sig = sigFor(it.signal_id);
                    if (sig) setCapture({ mode: 'sell', sig, tranche: 'manual' });
                    else toast.error('That signal is no longer in the current book', {
                      description: 'Record the sell from Portfolio instead.' });
                  }}
                >
                  Record sell
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* ── BUYS ── */}
      {buyCandidates.length > 0 && (
        <section className="ns-section">
          <div className="ns-section-h">
            <h2>Buys open <span className="ns-count">{buyCandidates.length}</span></h2>
            <SizingControl
              capital={capital} tier={tier} tiers={cfgQuery.data?.tiers ?? { medium: 0.02, high: 0.03 }}
              capPct={capPct} open={sizingOpen} onToggle={() => setSizingOpen((v) => !v)}
            />
          </div>

          {fundedRows.length > 1 && (
            <div className="tw-bulk">
              <button type="button" className="ns-btn ns-btn--primary ns-btn--lg"
                      onClick={() => setBulkOpen(true)}>
                Take this week’s book ({fundedRows.length})
              </button>
              <span className="tw-bulk-note">Taking the whole ranked book is what the record is built on.</span>
            </div>
          )}

          {buyCandidates.map((s) => {
            const id = signalIdOf(s);
            const sym = (s.ticker || '').toUpperCase();
            const row = (sized?.rows ?? []).find((r) => r.signalId === id);
            return (
              <div className="ns-row" key={id}>
                <div className="ns-row-l">
                  <span className="ns-dot num-info" />
                  <div>
                    <div className="ns-sym">{sym}</div>
                    <div className="ns-meta">
                      {s.buy_only_if_dips && s.buy_note ? <b>{s.buy_note}</b> : (<>
                        Buy {buyLowOf(s) != null && buyHighOf(s) != null
                          ? <>between <b className="tnum">{fmtNum(buyLowOf(s))}</b>–<b className="tnum">{fmtNum(buyHighOf(s))}</b></>
                          : <>near <b className="tnum">{fmtNum(s.entry)}</b></>}
                        {' '}· stop <b className="tnum">{fmtNum(s.stop)}</b>
                      </>)}
                    </div>
                    {(() => { const w = cardStatus(s).window; return w && (w.text || w.until || w.state) ? (
                      <div className="ns-meta">
                        {w.state && <span className={`ns-tag num-${w.state.tone}`}>{w.state.label}</span>}{' '}
                        {w.text}{w.until ? <> · window closes <b className="tnum">{w.until}</b></> : null}
                        {w.noChaseAbove != null && <> · do not chase above <b className="tnum">{fmtNum(w.noChaseAbove)}</b></>}
                      </div>) : null; })()}
                  </div>
                </div>
                <div className="ns-row-r">
                  <span className={`ns-num${!row?.status && !capital ? ' ns-num--hint' : ''}`}>
                    {row?.status === SIZER_STATUS.FUNDED ? `${row.qty} sh · ${money0(row.cost)}`
                      : row?.status === SIZER_STATUS.OUT_OF_RANGE ? 'above buy range'
                      : row?.status === SIZER_STATUS.NOT_FUNDED ? 'no cash left'
                      : capital ? '—' : 'set capital'}
                  </span>
                  <button
                    type="button" className="ns-btn"
                    onClick={() => setCapture({
                      mode: 'buy', sizerQty: row?.qty ?? null,
                      sig: { sym, signalId: id, entry: s.entry, stop: s.stop, target: s.target },
                    })}
                  >
                    Record buy
                  </button>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* ── MODEL BOOK STATUS: every card the model holds or is buying, with the daily monitor's
           flags. This is the model's plan, independent of what you have recorded. ── */}
      {modelCards.length > 0 && (
        <section className="ns-section" aria-labelledby="tw-model-h">
          <div className="ns-section-h">
            <h2 id="tw-model-h">Model book status <span className="ns-count">{modelCards.length}</span></h2>
            <span className="ns-section-sub">
              Stops, targets and the next exit for every model trade{signalsQuery.data?.monitor_as_of ? `, as of ${signalsQuery.data.monitor_as_of}` : ''}
            </span>
          </div>
          {modelCards.map(({ s, st }) => {
            const sym = (s.ticker || '').toUpperCase();
            const alarm = st.chips.some((c) => c.tone === 'bear');
            return (
              <div className={`ns-row${alarm ? ' ns-row--alarm' : ''}`} key={`model-${signalIdOf(s)}`}>
                <div className="ns-row-l">
                  <span className={`ns-dot num-${alarm ? 'bear' : st.kind === 'hold' ? 'muted' : 'info'}`} />
                  <div>
                    <div className="ns-sym">
                      {sym}
                      <span className="ns-tag">{st.kind === 'hold' ? 'open' : 'buy this week'}</span>
                      {st.chips.map((c) => <span key={c.label} className={`ns-tag num-${c.tone}`}>{c.label}</span>)}
                    </div>
                    <div className="ns-meta">
                      stop <b className="tnum">{fmtNum(st.stop)}</b>
                      {st.fill != null && <> · fill <b className="tnum">{fmtNum(st.fill)}</b></>}
                      {st.distToStopPct != null && <> · <span className="tnum">{st.distToStopPct.toFixed(1)}%</span> to stop</>}
                      {st.distToTargetPct != null && st.kind === 'hold' && <> · <span className="tnum">{st.distToTargetPct.toFixed(1)}%</span> to +2R</>}
                      {st.pnlPct != null && <> · <span className={`tnum ${st.pnlPct < 0 ? 'num-bear' : 'num-bull'}`}>{st.pnlPct > 0 ? '+' : ''}{st.pnlPct.toFixed(1)}%</span></>}
                      {st.rNow != null && <> (<span className="tnum">{st.rNow.toFixed(2)}R</span>)</>}
                      {st.fractionLeft != null && st.fractionLeft < 1 && <> · <span className="tnum">{Math.round(st.fractionLeft * 100)}%</span> still held</>}
                    </div>
                    {st.kind === 'hold' && st.nextStep && <div className="ns-meta ns-meta--do">{st.nextStep}</div>}
                    {st.kind === 'buy' && st.window && (st.window.text || st.window.until) && (
                      <div className="ns-meta">{st.window.text}{st.window.until ? <> · window closes <b className="tnum">{st.window.until}</b></> : null}{st.window.noChaseAbove != null && <> · do not chase above <b className="tnum">{fmtNum(st.window.noChaseAbove)}</b></>}</div>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </section>
      )}

      {/* ── HOLDING: explicit "no action" so silence is never ambiguous ── */}
      {quietHolds.length > 0 && (
        <section className="ns-section">
          <div className="ns-section-h">
            <h2>Holding <span className="ns-count">{quietHolds.length}</span></h2>
            <span className="ns-section-sub">Nothing due — the plan is to let these run</span>
          </div>
          {quietHolds.map((p) => (
            <div className="ns-row ns-row--quiet" key={p.signal_id}>
              <div className="ns-row-l">
                <span className="ns-dot num-muted" />
                <div>
                  <div className="ns-sym">{p.ticker}</div>
                  <div className="ns-meta">
                    {p.remaining_qty} sh · avg <span className="tnum">{fmtNum(p.avg_buy_price)}</span>
                  </div>
                </div>
              </div>
              <div className="ns-row-r"><span className="ns-num">no action</span></div>
            </div>
          ))}
        </section>
      )}

      <footer className="ns-foot">
        <Link to="/premove" className="ns-link">Full research book →</Link>
        <Link to="/portfolio" className="ns-link">Your portfolio →</Link>
        <div className="ns-disclaimer">{DISCLAIMER}</div>
      </footer>

      {/* Bulk confirm — shows exactly what will be recorded before it writes. */}
      {bulkOpen && (
        <div className="ns-modal-wrap" role="dialog" aria-modal="true" aria-label="Take this week's book">
          <div className="ns-modal">
            <div className="ns-modal-h">Take this week’s book</div>
            <div className="ns-modal-sub">
              Records a buy for each funded name at its entry price. Edit any that filled differently
              from Portfolio afterwards — corrections are kept as new events, never overwrites.
            </div>
            <div className="tw-modal-list">
              {fundedRows.map((r) => (
                <div className="tw-modal-row" key={r.signalId}>
                  <span className="ns-sym">{r.sym}</span>
                  <span className="tnum">{r.qty} sh @ {fmtNum(r.entry)}</span>
                  <span className="ns-num">{money0(r.cost)}</span>
                </div>
              ))}
            </div>
            <div className="tw-modal-actions">
              <button type="button" className="ns-btn" onClick={() => setBulkOpen(false)} disabled={bulkBusy}>
                Cancel
              </button>
              <button type="button" className="ns-btn ns-btn--primary" onClick={takeTheBook} disabled={bulkBusy}>
                {bulkBusy ? 'Recording…' : `Record ${fundedRows.length} buys`}
              </button>
            </div>
          </div>
        </div>
      )}

      <ExecutionCaptureModal
        open={!!capture} mode={capture?.mode} sig={capture?.sig}
        sizerQty={capture?.sizerQty} tranche={capture?.tranche}
        onClose={() => setCapture(null)}
        onRecorded={(res, ctx) => onRecorded(res, ctx, capture?.tranche)}
      />
      <ColdStartDialog />
    </div>
  );
}
