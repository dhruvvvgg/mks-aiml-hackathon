'use client';

import { useEffect, useState } from 'react';
import { config } from '@/config';
import type { FiltersFile, LandingFile, ManifestFile } from '@/lib/dataTypes';
import { tableObjects } from '@/lib/dataTypes';
import { monthRange, monthsBetween } from '@/lib/months';

/**
 * Static-JSON loader. Every file lives under /public/data (written by the export step) and is
 * fetched once per page load: the cache holds the promise, so concurrent callers share one request.
 *
 * Public API (stable):
 *   loadJson(file), loadSeries(family), useJson(file)         generic loaders
 *   useForecastStart()  -> AsyncState<string>                 manifest.json forecast_start
 *   useMonths()         -> AsyncState<MonthAxis>              history/forecast months + thresholds, manifest.json
 *   useManifest()       -> AsyncState<Manifest>
 *   useFilterOptions()  -> AsyncState<FilterOptions>          built from filters.json
 */

export class DataError extends Error {
  constructor(
    message: string,
    readonly file: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = 'DataError';
  }
}

const cache = new Map<string, Promise<unknown>>();

function normalise(file: string): string {
  const name = file.replace(/^\/+/, '').replace(/\.json$/, '');
  if (!/^[A-Za-z0-9_\-/]+$/.test(name) || name.includes('..')) {
    throw new DataError(`Invalid data file name: ${file}`, file);
  }
  return name;
}

export function dataUrl(file: string): string {
  return `${config.dataBase}/${normalise(file)}.json`;
}

/** Fetch /data/<file>.json with an in-memory cache. Failed requests are not cached. */
export function loadJson<T>(file: string): Promise<T> {
  const key = normalise(file);
  const hit = cache.get(key);
  if (hit) return hit as Promise<T>;
  const request = fetch(dataUrl(key)).then(async (res) => {
    if (!res.ok) throw new DataError(`Could not load ${key}.json (${res.status})`, key, res.status);
    return (await res.json()) as T;
  });
  cache.set(key, request);
  request.catch(() => cache.delete(key));
  return request as Promise<T>;
}

/** Series-level history and forecast for one product family, loaded on demand. */
export function loadSeries<T = unknown>(familyCode: string): Promise<T> {
  if (!/^[A-Za-z0-9_]+$/.test(familyCode)) {
    return Promise.reject(new DataError(`Invalid family code: ${familyCode}`, familyCode));
  }
  return loadJson<T>(`series/${familyCode}`);
}

export function clearDataCache(): void {
  cache.clear();
}

/* Shapes the shell needs from the export. Everything else is typed in lib/dataTypes.ts. */

export type Manifest = ManifestFile;

/** landing.json: the Today page's headline numbers (never the source of the forecast start). */
export type Landing = LandingFile;

export interface FilterOption {
  value: string;
  label?: string;
}
export type FilterOptions = Partial<Record<'family' | 'sku' | 'region' | 'channel' | 'customer', FilterOption[]>>;

export const loadManifest = () => loadJson<Manifest>('manifest');
export const loadLanding = () => loadJson<Landing>('landing');

/**
 * Option lists for the five filter comboboxes, built from filters.json
 * (families and skus are TABLEs; regions, channels and customers are plain lists).
 * Empty when the file is missing.
 */
export async function loadFilterOptions(): Promise<FilterOptions> {
  try {
    const f = await loadJson<FiltersFile>('filters');
    return {
      family: tableObjects<{ Family_Code: string; Product_Family: string }>(f.families).map((r) => ({
        value: r.Family_Code,
        label: `${r.Family_Code} ${r.Product_Family}`,
      })),
      sku: tableObjects<{ SKU_ID: string; SKU_Description: string }>(f.skus).map((r) => ({
        value: r.SKU_ID,
        label: `${r.SKU_ID} ${r.SKU_Description}`,
      })),
      region: f.regions.map((value) => ({ value })),
      channel: f.channels.map((value) => ({ value })),
      customer: f.customers.map((value) => ({ value })),
    };
  } catch {
    return {};
  }
}

/** Forecast start month ("YYYY-MM") from manifest.json. Never typed in, never read from landing.json. */
export async function loadForecastStart(): Promise<string> {
  try {
    const doc = await loadManifest();
    if (typeof doc.forecast_start === 'string' && doc.forecast_start) return doc.forecast_start;
  } catch {
    /* fall through to the error below */
  }
  throw new DataError('Forecast start month not found in manifest.json', 'manifest');
}

export interface MonthAxis {
  historyStart: string;
  historyEnd: string;
  forecastStart: string;
  forecastEnd: string;
  historyMonths: string[];
  forecastMonths: string[];
  /** History then forecast, the axis every monthly file uses. */
  months: string[];
  thresholds: ManifestFile['thresholds'];
}

/** Month axis and thresholds from manifest.json. */
export async function loadMonths(): Promise<MonthAxis> {
  const m = await loadManifest();
  const historyMonths = monthRange(m.history_start, m.history_end);
  const forecastMonths = monthRange(m.forecast_start, m.forecast_end);
  if (historyMonths.length === 0 || forecastMonths.length === 0 || monthsBetween(m.history_end, m.forecast_start) !== 1) {
    throw new DataError('manifest.json: history and forecast months do not join', 'manifest');
  }
  return {
    historyStart: m.history_start,
    historyEnd: m.history_end,
    forecastStart: m.forecast_start,
    forecastEnd: m.forecast_end,
    historyMonths,
    forecastMonths,
    months: [...historyMonths, ...forecastMonths],
    thresholds: m.thresholds,
  };
}

export interface AsyncState<T> {
  data: T | null;
  error: Error | null;
  loading: boolean;
}

/** Hook around any loader; re-runs when `key` changes. */
export function useLoaded<T>(key: string, load: () => Promise<T>): AsyncState<T> {
  const [state, setState] = useState<AsyncState<T>>({ data: null, error: null, loading: true });
  useEffect(() => {
    let live = true;
    setState({ data: null, error: null, loading: true });
    load().then(
      (data) => live && setState({ data, error: null, loading: false }),
      (error: Error) => live && setState({ data: null, error, loading: false }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
  return state;
}

export const useJson = <T,>(file: string) => useLoaded<T>(file, () => loadJson<T>(file));
/** Forecast start month from manifest.json. */
export const useForecastStart = () => useLoaded<string>('forecast_start', loadForecastStart);
/** History and forecast month axes plus thresholds, all from manifest.json. */
export const useMonths = () => useLoaded<MonthAxis>('months', loadMonths);
export const useManifest = () => useLoaded<Manifest>('manifest', loadManifest);
export const useFilterOptions = () => useLoaded<FilterOptions>('filters', loadFilterOptions);
