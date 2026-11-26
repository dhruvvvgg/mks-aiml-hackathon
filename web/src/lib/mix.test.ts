import { describe, expect, it } from 'vitest';
import { mixFromMonthly } from './mix';
import type { MonthlyFile } from './dataTypes';

const group = (demand: (number | null)[], p50: (number | null)[]) =>
  ({ demand, p50, p10: [], p90: [], shipped_units: [], p50_ev_switch_off: [], p50_ev_switch_on: [] }) as unknown as MonthlyFile['groups'][string];

describe('mixFromMonthly', () => {
  it('sums the last history window and the first forecast window and sorts by forecast', () => {
    const file = {
      grain: 'x',
      key_column: null,
      months: [],
      note: '',
      n_history: 3,
      groups: {
        A: group([9, 1, 2, null, null], [null, null, null, 3, 3]),
        B: group([9, 4, 4, null, null], [null, null, null, 9, 9]),
      },
    } as MonthlyFile;
    const rows = mixFromMonthly(file, 2);
    expect(rows.map((r) => r.key)).toEqual(['B', 'A']);
    expect(rows[1]).toMatchObject({ key: 'A', last: 3, next: 6 });
    expect(rows[0].change).toBeCloseTo(18 / 8 - 1);
    expect(rows[0].shareNext + rows[1].shareNext).toBeCloseTo(1);
  });
});
