'use client';

import { useEffect, useState } from 'react';
import { config } from '@/config';

/**
 * Static-JSON loader. Every file lives under /public/data (written by the export step) and is
 * fetched once per page load: the cache holds the promise, so concurrent callers share one request.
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

/* Shapes the shell needs from the export. Everything else is typed by the view that reads it. */

export interface Manifest {
  /** First forecast month, "YYYY-MM". */
  forecast_start?: string;
  /** Last history month, "YYYY-MM". */
  history_end?: string;
  files?: Record<string, unknown> | unknown[];
  [key: string]: unknown;
}

export interface Landing {
  forecast_start?: string;
  history_end?: string;
  /** Overrides config.reliability when the export finds thresholds in plan_filter_context. */
  reliability?: { minSeries?: number; minRows?: number; minMonths?: number };
  [key: string]: unknown;
}

export interface FilterOption {
  value: string;
  label?: string;
}
export type FilterOptions = Partial<Record<'family' | 'sku' | 'region' | 'channel' | 'customer', FilterOption[]>>;

export const loadManifest = () => loadJson<Manifest>('manifest');
export const loadLanding = () => loadJson<Landing>('landing');

/** Option lists for the five filter comboboxes. Empty until the export provides filters.json. */
export async function loadFilterOptions(): Promise<FilterOptions> {
  try {
    return await loadJson<FilterOptions>('filters');
  } catch {
    return {};
  }
}

/** Forecast start month ("YYYY-MM") from the manifest, else the landing JSON. Never typed in. */
export async function loadForecastStart(): Promise<string> {
  for (const load of [loadManifest, loadLanding]) {
    try {
      const doc = await load();
      if (typeof doc.forecast_start === 'string' && doc.forecast_start) return doc.forecast_start;
    } catch {
      /* try the next source */
    }
  }
  throw new DataError('Forecast start month not found in manifest.json or landing.json', 'manifest');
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
export const useForecastStart = () => useLoaded<string>('forecast_start', loadForecastStart);
export const useFilterOptions = () => useLoaded<FilterOptions>('filters', loadFilterOptions);
