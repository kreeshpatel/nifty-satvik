import { recoveryNeededPct, recoveryLabel, RECOVERY_TABLE } from './recovery';

test('recovery needed is 1/(1 - d) - 1', () => {
  expect(recoveryNeededPct(-10)).toBeCloseTo(11.111, 3);
  expect(recoveryNeededPct(20)).toBeCloseTo(25, 6);
  expect(recoveryNeededPct(-50)).toBeCloseTo(100, 6);
  expect(recoveryNeededPct(0)).toBe(0);
  expect(recoveryNeededPct(null)).toBeNull();
  expect(recoveryNeededPct(-100)).toBe(Infinity);
});

test('labels and the explainer table', () => {
  expect(recoveryLabel(-42.4)).toBe('Recovery needed: +73.6%');
  expect(recoveryLabel(undefined)).toBeNull();
  expect(RECOVERY_TABLE.map((r) => r.need.toFixed(1))).toEqual(['11.1', '25.0', '50.0', '100.0']);
});
