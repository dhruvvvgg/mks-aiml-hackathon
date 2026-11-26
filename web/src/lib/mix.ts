import type { MonthlyFile } from '@/lib/dataTypes';

/**
 * Mix of one grain: units in the last `window` history months against the forecast P50 of the first
 * `window` forecast months. Sums of monthly P50 add up (only P10 and P90 do not).
 *   mixFromMonthly(file, window) -> rows sorted by forecast units, largest first
 */

export interface MixRow {
  key: string;
  last: number;
  next: number;
  /** next / last - 1, null when there was no demand in the last window. */
  change: number | null;
  /** Shares of the grain's total, 0 to 1. */
  shareLast: number;
  shareNext: number;
}

const sum = (values: (number | null)[]) => values.reduce<number>((a, v) => a + (v ?? 0), 0);

export function mixFromMonthly(file: MonthlyFile, window: number): MixRow[] {
  const n = file.n_history;
  const raw = Object.entries(file.groups).map(([key, g]) => ({
    key,
    last: sum(g.demand.slice(n - window, n)),
    next: sum(g.p50.slice(n, n + window)),
  }));
  const totalLast = raw.reduce((a, r) => a + r.last, 0);
  const totalNext = raw.reduce((a, r) => a + r.next, 0);
  return raw
    .map((r) => ({
      ...r,
      change: r.last > 0 ? r.next / r.last - 1 : null,
      shareLast: totalLast > 0 ? r.last / totalLast : 0,
      shareNext: totalNext > 0 ? r.next / totalNext : 0,
    }))
    .sort((a, b) => b.next - a.next);
}
