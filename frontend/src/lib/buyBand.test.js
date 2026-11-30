import { buyBandOf, buyBand } from './buyBand';

const JKBANK = { ticker: 'J&KBANK', entry_low: 145.25, entry_high: 168.0, buy_zone_low: 166.39, buy_zone_high: 168.0,
  no_chase_above: 171.38, entry: 166.39, stop: 149.75 };

test('the J&KBANK card prints its buy zone 166.39-168, never the signal-week candle 145.25-168', () => {
  expect(buyBandOf(JKBANK)).toEqual({ lo: 166.39, hi: 168.0, kind: 'buy_zone' });
  expect(buyBand(JKBANK, (v) => v.toFixed(2))).toBe('166.39–168.00');
  // the issued-calls record shape (band_low/high = entry_low/high)
  expect(buyBand({ band_low: 145.25, band_high: 168, buy_zone_low: 166.39, buy_zone_high: 168 }, (v) => v.toFixed(2))).toBe('166.39–168.00');
});

test('older cards without a buy zone fall back to the fill range, not the candle low', () => {
  expect(buyBandOf({ entry_low: 90, entry_high: 110, entry: 100 })).toEqual({ lo: 100, hi: 110, kind: 'fill_range' });
  expect(buyBandOf({ band_low: 90, band_high: 110, card_entry: 100 })).toEqual({ lo: 100, hi: 110, kind: 'fill_range' });
});
