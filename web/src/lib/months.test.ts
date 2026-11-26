import { describe, expect, it } from 'vitest';
import { addMonths, monthRange, monthsBetween } from './months';

describe('months', () => {
  it('adds and differences across year ends', () => {
    expect(addMonths('2026-11', 2)).toBe('2027-01');
    expect(addMonths('2027-01', -1)).toBe('2026-12');
    expect(monthsBetween('2026-11', '2027-07')).toBe(8);
  });
  it('builds an inclusive range', () => {
    expect(monthRange('2026-11', '2027-02')).toEqual(['2026-11', '2026-12', '2027-01', '2027-02']);
    expect(monthRange('2027-02', '2026-11')).toEqual([]);
  });
});
