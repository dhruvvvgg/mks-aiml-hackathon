'use client';

import { useMemo } from 'react';
import { loadJson, loadSeries, useJson, useLoaded } from '@/lib/data';
import type { FilterState } from '@/lib/filters';
import type { Level } from './selection';
import type { FiltersFile, SeriesFile } from './types';

/** Which family files a selection needs. A SKU or family filter narrows it to one file. */
export function useFamilyCodes(filters: FilterState) {
  const lists = useJson<FiltersFile>('filters');
  const codes = useMemo(() => {
    if (!lists.data) return null;
    const all = lists.data.families.rows.map((r) => r[0]);
    if (filters.family) return all.includes(filters.family) ? [filters.family] : [];
    if (filters.sku) {
      const hit = lists.data.skus.rows.find((r) => r[0] === filters.sku);
      return hit ? [hit[1]] : [];
    }
    return all;
  }, [lists.data, filters.family, filters.sku]);
  return { codes, lists: lists.data, error: lists.error };
}

/** Series files for the selected families, loaded on demand and cached. */
export function useSeriesFiles(filters: FilterState) {
  const { codes, lists, error } = useFamilyCodes(filters);
  const key = codes ? codes.join(',') : 'pending';
  const state = useLoaded<SeriesFile[]>(`series:${key}`, async () => {
    if (!codes) return [];
    return Promise.all(codes.map((c) => loadSeries<SeriesFile>(c)));
  });
  return {
    files: codes && !state.loading ? (state.data ?? []) : null,
    loading: state.loading || !codes,
    error: state.error ?? error,
    lists,
  };
}

export interface Ref {
  file: SeriesFile;
  i: number;
}

/** Series that match every filter. A customer filter also matches a past customer of a switched series. */
export function selectSeries(files: SeriesFile[], f: FilterState): Ref[] {
  const out: Ref[] = [];
  for (const file of files) {
    if (f.family && file.family !== f.family) continue;
    const k = file.keys;
    for (let i = 0; i < k.sku.length; i++) {
      if (f.sku && k.sku[i] !== f.sku) continue;
      if (f.region && k.region[i] !== f.region) continue;
      if (f.channel && k.channel[i] !== f.channel) continue;
      if (f.customer && k.customer[i] !== f.customer && !(k.customers_in_history[String(i)] ?? []).includes(f.customer)) continue;
      out.push({ file, i });
    }
  }
  return out;
}

export function valueAt(ref: Ref, level: Level): string {
  const k = ref.file.keys;
  if (level === 'family') return ref.file.family;
  if (level === 'sku') return k.sku[ref.i];
  if (level === 'region') return k.region[ref.i];
  return k.customer[ref.i];
}

export function groupBy(refs: Ref[], level: Level): Map<string, Ref[]> {
  const map = new Map<string, Ref[]>();
  for (const r of refs) {
    const key = valueAt(r, level);
    const list = map.get(key);
    if (list) list.push(r);
    else map.set(key, [r]);
  }
  return map;
}

export interface Aggregate {
  months: string[];
  histCount: number;
  shipped: (number | null)[];
  demand: (number | null)[];
  p10: (number | null)[];
  p50: (number | null)[];
  p90: (number | null)[];
  /** P10 and P90 only add up honestly for one series; for several they are left empty. */
  bandValid: boolean;
  nSeries: number;
  rows: number;
}

function addInto(target: (number | null)[], offset: number, source: (number | null)[]) {
  for (let j = 0; j < source.length; j++) {
    const v = source[j];
    if (v == null) continue;
    target[offset + j] = (target[offset + j] ?? 0) + v;
  }
}

/** Sum the matched series month by month: recorded shipments, reconstructed demand and the forecast. */
export function aggregate(refs: Ref[], months: { hist: string[]; fc: string[] }): Aggregate {
  const histCount = months.hist.length;
  const all = [...months.hist, ...months.fc];
  const blank = () => new Array<number | null>(all.length).fill(null);
  const shipped = blank();
  const demand = blank();
  const p10 = blank();
  const p50 = blank();
  const p90 = blank();
  let rows = 0;
  for (const { file, i } of refs) {
    addInto(shipped, 0, file.hist.units_sold[i]);
    addInto(demand, 0, file.hist.demand[i]);
    addInto(p50, histCount, file.fc.p50[i]);
    if (refs.length === 1) {
      addInto(p10, histCount, file.fc.p10[i]);
      addInto(p90, histCount, file.fc.p90[i]);
    }
    for (const v of file.hist.demand[i]) if (v != null) rows += 1;
  }
  return { months: all, histCount, shipped, demand, p10, p50, p90, bandValid: refs.length === 1, nSeries: refs.length, rows };
}

export function sum(values: (number | null | undefined)[]): number {
  let t = 0;
  for (const v of values) if (v != null) t += v;
  return t;
}

export function median(values: number[]): number | null {
  if (!values.length) return null;
  const s = [...values].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

/** Calendar month number from "YYYY-MM". */
export function monthNumber(month: string): number {
  return Number(month.split('-')[1]);
}

export function yearOf(month: string): string {
  return month.split('-')[0];
}

/**
 * Seasonality: for every series, each calendar month's mean demand divided by the series' own mean;
 * the profile is the average of those indexes across the selection (1 = an average month).
 */
export function seasonalIndex(refs: Ref[], histMonths: string[]): { month: number; index: number }[] {
  const monthIds = [...new Set(histMonths.map(monthNumber))].sort((a, b) => a - b);
  const sums = new Map<number, number>();
  const counts = new Map<number, number>();
  for (const { file, i } of refs) {
    const row = file.hist.demand[i];
    const perMonth = new Map<number, { s: number; n: number }>();
    let total = 0;
    let n = 0;
    row.forEach((v, j) => {
      if (v == null) return;
      const m = monthNumber(histMonths[j]);
      const cell = perMonth.get(m) ?? { s: 0, n: 0 };
      cell.s += v;
      cell.n += 1;
      perMonth.set(m, cell);
      total += v;
      n += 1;
    });
    if (!n || total <= 0) continue;
    const mean = total / n;
    for (const m of monthIds) {
      const cell = perMonth.get(m);
      if (!cell) continue;
      sums.set(m, (sums.get(m) ?? 0) + cell.s / cell.n / mean);
      counts.set(m, (counts.get(m) ?? 0) + 1);
    }
  }
  return monthIds
    .filter((m) => counts.get(m))
    .map((m) => ({ month: m, index: (sums.get(m) ?? 0) / (counts.get(m) ?? 1) }));
}

/** Shared loader for any extra JSON a view needs. */
export const loadFile = loadJson;
