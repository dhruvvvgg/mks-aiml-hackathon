'use client';

import { useCallback, useMemo } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';

/** The five shared filters, in display order. State lives in the URL query string. */
export const FILTER_KEYS = ['family', 'sku', 'region', 'channel', 'customer'] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
export type FilterState = Partial<Record<FilterKey, string>>;

export const FILTER_LABELS: Record<FilterKey, string> = {
  family: 'Family',
  sku: 'SKU',
  region: 'Region',
  channel: 'Channel',
  customer: 'Customer',
};

export const FILTER_ALL_LABELS: Record<FilterKey, string> = {
  family: 'All families',
  sku: 'All SKUs',
  region: 'All regions',
  channel: 'All channels',
  customer: 'All customers',
};

type ParamsLike = string | URLSearchParams | { toString(): string };

function toParams(input: ParamsLike | null | undefined): URLSearchParams {
  if (!input) return new URLSearchParams();
  return new URLSearchParams(input.toString());
}

const isFilterKey = (key: string): key is FilterKey => (FILTER_KEYS as readonly string[]).includes(key);

/** Read the five filters from a query string. Empty values are dropped. */
export function parseFilters(input: ParamsLike | null | undefined): FilterState {
  const params = toParams(input);
  const state: FilterState = {};
  for (const key of FILTER_KEYS) {
    const value = params.get(key);
    if (value) state[key] = value;
  }
  return state;
}

/**
 * Write filters into a query string. Other params in `base` are kept after the filters;
 * filter keys are written in FILTER_KEYS order so the same state always gives the same string.
 */
export function serializeFilters(state: FilterState, base?: ParamsLike | null): URLSearchParams {
  const out = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const value = state[key];
    if (value) out.set(key, value);
  }
  toParams(base).forEach((value, key) => {
    if (!isFilterKey(key)) out.append(key, value);
  });
  return out;
}

/** Set or clear one filter and return the new query string (no leading "?"). */
export function setFilterQuery(current: ParamsLike | null | undefined, key: FilterKey, value: string | null): string {
  const state = parseFilters(current);
  if (value) state[key] = value;
  else delete state[key];
  return serializeFilters(state, current).toString();
}

/** Clear all five filters, keep every other param. */
export function resetFilterQuery(current: ParamsLike | null | undefined): string {
  return serializeFilters({}, current).toString();
}

export function activeFilterCount(state: FilterState): number {
  return FILTER_KEYS.filter((k) => Boolean(state[k])).length;
}

/** Append the query string to a path ("" gives the bare path). */
export function withQuery(path: string, query: string): string {
  return query ? `${path}?${query}` : path;
}

/** Hook: current filters from the URL plus setters that write back to it. Needs a Suspense boundary. */
export function useFilters() {
  const searchParams = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();

  const query = searchParams.toString();
  const filters = useMemo(() => parseFilters(query), [query]);

  const push = useCallback(
    (next: string) => router.replace(withQuery(pathname, next) + (typeof window === 'undefined' ? '' : window.location.hash), { scroll: false }),
    [router, pathname],
  );

  const setFilter = useCallback(
    (key: FilterKey, value: string | null) => push(setFilterQuery(query, key, value)),
    [push, query],
  );
  const reset = useCallback(() => push(resetFilterQuery(query)), [push, query]);
  const hrefFor = useCallback((path: string) => withQuery(path, query), [query]);

  return { filters, query, setFilter, reset, hrefFor };
}
