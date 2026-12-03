import RECORD from '../../../results/issued_calls.json';
import { buyBandOf, buyBand } from './buyBand';

// Owner 2026-12-03 (fix/card-fill-band) SUPERSEDES the 2026-11-30 rule ("print the tight zone 166.39-168, never the
// signal-week candle"): the card now prints the ENGINE's fill band, signal-week low..high, because the record and every
// backtest fill on it. RP-06 (#249) found the tight zone disagreeing with the record on 10 of 22 closed calls.
const JKBANK = { ticker: 'J&KBANK', entry_low: 145.25, entry_high: 168.0, buy_zone_low: 145.25, buy_zone_high: 168.0,
  entry: 166.39, stop: 149.75 };

test('the J&KBANK card prints the engine fill band 145.25-168', () => {
  expect(buyBandOf(JKBANK)).toEqual({ lo: 145.25, hi: 168.0, kind: 'fill_band' });
  expect(buyBand(JKBANK, (v) => v.toFixed(2))).toBe('145.25–168.00');
  // the issued-calls record shape: band_low/high (the record's fill band) wins over an older printed tight zone
  expect(buyBand({ band_low: 145.25, band_high: 168, buy_zone_low: 166.39, buy_zone_high: 168 }, (v) => v.toFixed(2))).toBe('145.25–168.00');
});

test('cards without a printed zone fall back to the engine band entry_low..entry_high', () => {
  expect(buyBandOf({ entry_low: 90, entry_high: 110, entry: 100 })).toEqual({ lo: 90, hi: 110, kind: 'fill_band' });
  expect(buyBandOf({ band_low: 90, band_high: 110, card_entry: 100 })).toEqual({ lo: 90, hi: 110, kind: 'fill_band' });
});

const rows = RECORD.rows.filter((r) => r.state === 'EXITED' || r.state === 'FILLED');

test('the record carries at least the 22 closed calls this fix was measured on', () => {
  expect(rows.filter((r) => r.state === 'EXITED').length).toBeGreaterThanOrEqual(22);
});

test.each(rows.map((r) => [r.id, r]))('%s: printed band == the band the record filled on, and the fill is inside it', (_id, r) => {
  const b = buyBandOf(r);
  expect([b.lo, b.hi]).toEqual([r.band_low, r.band_high]);
  expect(r.fill_price).toBeGreaterThanOrEqual(r.band_low);
  expect(r.fill_price).toBeLessThanOrEqual(r.band_high);
});
