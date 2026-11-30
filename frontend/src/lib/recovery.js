/**
 * Recovery maths for drawdown figures (owner 2026-11-29): a fall of d needs a gain of 1/(1 − d) − 1 to recover.
 * Accepts the drawdown in percent, either sign (−20 or 20 → 20%). Returns the gain needed in percent, or null.
 */
export function recoveryNeededPct(drawdownPct) {
  const x = Number(drawdownPct);
  if (drawdownPct == null || drawdownPct === '' || !Number.isFinite(x)) return null;
  const d = Math.abs(x) / 100;
  if (d >= 1) return Infinity;
  return (1 / (1 - d) - 1) * 100;
}

export const recoveryLabel = (drawdownPct) => {
  const r = recoveryNeededPct(drawdownPct);
  if (r == null) return null;
  if (!Number.isFinite(r)) return 'Recovery needed: not possible (−100%)';
  return `Recovery needed: +${r.toFixed(1)}%`;
};

/** The static explainer rows: drawdown → gain needed. */
export const RECOVERY_TABLE = [10, 20, 33.33, 50].map((d) => ({ d, need: recoveryNeededPct(d) }));
