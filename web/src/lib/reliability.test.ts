import { describe, expect, it } from 'vitest';
import { isReliable, resolveThresholds } from './reliability';

describe('reliability', () => {
  const t = { minSeries: 3, minRows: 10, minMonths: 12 };
  it('is unknown without sizes', () => expect(isReliable({}, t)).toBeNull());
  it('flags thin selections', () => {
    expect(isReliable({ series: 2, rows: 100, months: 20 }, t)).toBe(false);
    expect(isReliable({ series: 0 }, t)).toBe(false);
  });
  it('passes large selections', () => expect(isReliable({ series: 3, rows: 10, months: 12 }, t)).toBe(true));
  it('lets the export override defaults', () => expect(resolveThresholds({ minRows: 5 }).minRows).toBe(5));
});
