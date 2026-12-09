'use client';

import { useMemo } from 'react';
import { loadSeries, useLoaded, type AsyncState } from '@/lib/data';
import { familyColors } from '@/lib/chartTheme';
import { allows, isSet, valuesOf, type FilterState } from '@/lib/filters';

/** One series/<family>.json file: arrays are parallel, one entry per series. */
export interface SeriesFile {
  family: string;
  n_series: number;
  hist_months: string[];
  fc_months: string[];
  hist: { demand: Array<Array<number | null>>; units_sold: Array<Array<number | null>>; demand_flag: string[] };
  fc: {
    p10: Array<Array<number | null>>;
    p50: Array<Array<number | null>>;
    p90: Array<Array<number | null>>;
    revenue_p50_usd: Array<Array<number | null>>;
    series_status: string[];
    lifecycle_flag: string[];
    expected_order: string[];
  };
  keys: {
    sku: string[];
    region: string[];
    channel: string[];
    customer: string[];
    powertrain: string[];
    customers_in_history: Record<string, string[]>;
  };
  legend: { demand_flag: string[]; series_status: string[]; lifecycle_flag: string[] };
}

export interface SeriesRef {
  file: SeriesFile;
  i: number;
  family: string;
  sku: string;
  region: string;
  channel: string;
  customer: string;
  powertrain: string;
}

export const ALL_FAMILIES = Object.keys(familyColors);

/** The family code in a SKU id, e.g. "BSS-010" gives "BSS". */
export function familyOfSku(sku: string): string {
  return sku.split('-')[0] ?? '';
}

/** Families whose series files a selection needs. */
export function familiesFor(filters: FilterState): string[] {
  const fromFamily = isSet(filters, 'family') ? ALL_FAMILIES.filter((f) => allows(filters, 'family', f)) : null;
  if (!isSet(filters, 'sku')) return fromFamily ?? ALL_FAMILIES;
  const owners = [...new Set(valuesOf(filters, 'sku').map(familyOfSku))];
  // both set: the families that satisfy both (a SKU outside the chosen families has no series)
  return fromFamily ? owners.filter((f) => fromFamily.includes(f)) : owners;
}

export function useSeriesFiles(families: string[] | null): AsyncState<SeriesFile[]> {
  const key = families ? families.join(',') : 'none';
  return useLoaded<SeriesFile[]>(`series:${key}`, async () => {
    if (!families) return [];
    const files = await Promise.all(
      families.map((f) =>
        loadSeries<SeriesFile>(f).catch(() => null),
      ),
    );
    return files.filter((f): f is SeriesFile => f !== null);
  });
}

export function refsOf(file: SeriesFile): SeriesRef[] {
  return file.keys.sku.map((sku, i) => ({
    file,
    i,
    family: file.family,
    sku,
    region: file.keys.region[i],
    channel: file.keys.channel[i],
    customer: file.keys.customer[i],
    powertrain: file.keys.powertrain[i],
  }));
}

export function matches(ref: SeriesRef, filters: FilterState): boolean {
  if (!allows(filters, 'family', ref.family)) return false;
  if (!allows(filters, 'sku', ref.sku)) return false;
  if (!allows(filters, 'region', ref.region)) return false;
  if (!allows(filters, 'channel', ref.channel)) return false;
  if (isSet(filters, 'customer')) {
    const past = ref.file.keys.customers_in_history[String(ref.i)] ?? [];
    // any selected customer is the current one or one of its past customers
    if (!valuesOf(filters, 'customer').some((c) => ref.customer === c || past.includes(c))) return false;
  }
  return true;
}

/** All series in the loaded files that match the filters. */
export function useMatchedSeries(files: SeriesFile[] | null, filters: FilterState): SeriesRef[] {
  const key = JSON.stringify(filters);
  return useMemo(
    () => (files ?? []).flatMap(refsOf).filter((r) => matches(r, filters)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [files, key],
  );
}

/** Status of one forecast month: one character indexes legend.series_status; "-" means no forecast row. */
export function statusAt(ref: SeriesRef, month: number): string | null {
  const ch = ref.file.fc.series_status[ref.i]?.[month];
  if (!ch || ch === '-') return null;
  return ref.file.legend.series_status[Number(ch)] ?? null;
}

/** The status a series ends the window in (its last forecast month). */
export function lastStatus(ref: SeriesRef): string | null {
  const s = ref.file.fc.series_status[ref.i] ?? '';
  for (let m = s.length - 1; m >= 0; m--) {
    const st = statusAt(ref, m);
    if (st) return st;
  }
  return null;
}
