/**
 * Recovery line and explainer next to drawdown figures (owner 2026-11-29). X = 1/(1 − d) − 1 (lib/recovery.js).
 */
import { recoveryLabel, RECOVERY_TABLE } from '@/lib/recovery';

export function RecoveryNote({ drawdownPct, className = 'd7-qty' }) {
  const t = recoveryLabel(drawdownPct);
  if (!t || Number(drawdownPct) === 0) return null;
  return <span className={`${className} rec-note`} data-testid="recovery-note">{t}</span>;
}

export function RecoveryExplainer() {
  return (
    <table className="d7-t d7-t-compact rec-table" aria-label="Gain needed to recover from a drawdown">
      <caption className="d7-sub2">A fall needs a larger gain to recover: gain = 1 ÷ (1 − fall) − 1.</caption>
      <thead><tr><th scope="col">Drawdown</th><th scope="col" className="r">Gain needed</th></tr></thead>
      <tbody>{RECOVERY_TABLE.map((r) => (
        <tr key={r.d} className="d7-static"><th scope="row" data-num>−{Math.round(r.d)}%</th><td className="r" data-num>+{r.need.toFixed(1)}%</td></tr>
      ))}</tbody>
    </table>
  );
}
