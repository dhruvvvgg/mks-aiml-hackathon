/** Small typed helpers over the exported JSON tables. No figures live here. */

export interface Table {
  columns: string[];
  rows: unknown[][];
}

/** TABLE ({columns, rows}) to an array of records keyed by column name. */
export function records<T = Record<string, unknown>>(table: Table | null | undefined): T[] {
  if (!table) return [];
  return table.rows.map((row) => {
    const out: Record<string, unknown> = {};
    table.columns.forEach((c, i) => {
      out[c] = row[i];
    });
    return out as T;
  });
}

export const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);

/** Sum of the finite numbers; null when there are none. */
export function sumOrNull(values: Array<number | null | undefined>): number | null {
  let total = 0;
  let any = false;
  for (const v of values) {
    if (typeof v === 'number' && Number.isFinite(v)) {
      total += v;
      any = true;
    }
  }
  return any ? total : null;
}

export function sumAll(values: Array<number | null | undefined>): number {
  return sumOrNull(values) ?? 0;
}

export interface InsightItem {
  id: string;
  view: string;
  text: string;
  source: string;
}

export interface Manifest {
  forecast_start: string;
  forecast_end: string;
  history_start: string;
  history_end: string;
  files: Array<{ path: string; rows: number; bytes: number }>;
}
