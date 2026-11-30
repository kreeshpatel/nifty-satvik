/**
 * The card's BUY band. Cards since 2026-08-12 carry buy_zone_low..buy_zone_high, which is what the card prints.
 * entry_low/entry_high (band_low/band_high in the issued-calls record) is the whole signal-week candle, whose low is
 * the stop, so it is never shown as the buy band. Older cards without a buy zone fall back to entry..entry_high,
 * the engine's fill range, labelled as such.
 */
export function buyBandOf(r = {}) {
  if (r.buy_zone_low != null && r.buy_zone_high != null) return { lo: r.buy_zone_low, hi: r.buy_zone_high, kind: 'buy_zone' };
  const lo = r.card_entry ?? r.entry;
  const hi = r.entry_high ?? r.band_high ?? r.max_entry;
  if (lo != null && hi != null) return { lo, hi, kind: 'fill_range' };
  return lo != null ? { lo, hi: lo, kind: 'single' } : null;
}

export function buyBand(r, fmt) {
  const b = buyBandOf(r);
  if (!b) return '—';
  return b.lo === b.hi ? fmt(b.lo) : `${fmt(b.lo)}–${fmt(b.hi)}`;
}
