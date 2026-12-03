/**
 * The card's BUY band = the ENGINE's fill band (owner 2026-12-03): the signal-week low..high that the record and every
 * backtest fill on (strictly inside). The issued-calls record carries it as band_low..band_high; live cards print it as
 * buy_zone_low..buy_zone_high (equal to entry_low..entry_high from 2026-12-03). Cards printed between 2026-08-12 and
 * 2026-12-02 carried a narrower zone; the record's fill band is shown for them, because that is what was filled on.
 */
export function buyBandOf(r = {}) {
  if (r.band_low != null && r.band_high != null) return { lo: r.band_low, hi: r.band_high, kind: 'fill_band' };
  if (r.buy_zone_low != null && r.buy_zone_high != null) return { lo: r.buy_zone_low, hi: r.buy_zone_high, kind: 'fill_band' };
  if (r.entry_low != null && r.entry_high != null) return { lo: r.entry_low, hi: r.entry_high, kind: 'fill_band' };
  const lo = r.card_entry ?? r.entry;
  return lo != null ? { lo, hi: lo, kind: 'single' } : null;
}

export function buyBand(r, fmt) {
  const b = buyBandOf(r);
  if (!b) return '—';
  return b.lo === b.hi ? fmt(b.lo) : `${fmt(b.lo)}–${fmt(b.hi)}`;
}
