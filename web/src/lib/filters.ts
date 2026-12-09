'use client';

import { useCallback, useMemo } from 'react';
import { usePathname, useRouter, useSearchParams } from 'next/navigation';

/**
 * The five shared filters, in display order. State lives in the URL query string. Each filter holds one or more values:
 * a repeated key (`?family=PTC&family=PMP`) selects several, so a single-value link from before still reads the same.
 * An absent key, or an empty list, means "all".
 */
export const FILTER_KEYS = ['family', 'sku', 'region', 'channel', 'customer'] as const;
export type FilterKey = (typeof FILTER_KEYS)[number];
export type FilterState = Partial<Record<FilterKey, string[]>>;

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

/** Read the five filters from a query string. Empty and repeated values are dropped; the first-seen order is kept. */
export function parseFilters(input: ParamsLike | null | undefined): FilterState {
  const params = toParams(input);
  const state: FilterState = {};
  for (const key of FILTER_KEYS) {
    const values = [...new Set(params.getAll(key).filter(Boolean))];
    if (values.length) state[key] = values;
  }
  return state;
}

/* ---- reading a filter: every page goes through these, never through the raw arrays ---- */

/** The selected values of one filter ([] = all). */
export const valuesOf = (f: FilterState, key: FilterKey): string[] => f[key] ?? [];

/** True when the filter has at least one value. */
export const isSet = (f: FilterState, key: FilterKey): boolean => valuesOf(f, key).length > 0;

/** The one value when exactly one is selected, else undefined. Use it only where a stored, single-key grain is read. */
export const single = (f: FilterState, key: FilterKey): string | undefined => {
  const v = valuesOf(f, key);
  return v.length === 1 ? v[0] : undefined;
};

/** True when the filter allows `value`: nothing selected, or `value` is one of the selected values. */
export const allows = (f: FilterState, key: FilterKey, value: string | null | undefined): boolean => {
  const v = valuesOf(f, key);
  return v.length === 0 || (value != null && v.includes(value));
};

/** True when any active filter holds more than one value: no stored grain answers such a selection. */
export const hasMulti = (f: FilterState): boolean => FILTER_KEYS.some((k) => valuesOf(f, k).length > 1);

/** "PTC" or "PTC, PMP" for display. */
export const valueLabel = (f: FilterState, key: FilterKey): string => valuesOf(f, key).join(', ');

/**
 * Write filters into a query string. Other params in `base` are kept after the filters;
 * filter keys are written in FILTER_KEYS order so the same state always gives the same string.
 */
export function serializeFilters(state: FilterState, base?: ParamsLike | null): URLSearchParams {
  const out = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    for (const value of state[key] ?? []) if (value) out.append(key, value);
  }
  toParams(base).forEach((value, key) => {
    if (!isFilterKey(key)) out.append(key, value);
  });
  return out;
}

/**
 * Set or clear one filter and return the new query string (no leading "?"). A string replaces the selection with that one
 * value, an array replaces it with those values, and null or an empty array clears the filter.
 */
export function setFilterQuery(current: ParamsLike | null | undefined, key: FilterKey, value: string | string[] | null): string {
  const state = parseFilters(current);
  const values = value == null ? [] : Array.isArray(value) ? [...new Set(value.filter(Boolean))] : [value];
  if (values.length) state[key] = values;
  else delete state[key];
  return serializeFilters(state, current).toString();
}

/** Clear all five filters, keep every other param. */
export function resetFilterQuery(current: ParamsLike | null | undefined): string {
  return serializeFilters({}, current).toString();
}

export function activeFilterCount(state: FilterState): number {
  return FILTER_KEYS.filter((k) => isSet(state, k)).length;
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

  // Build each change from the live URL, not the query captured at render: two quick picks in an open multi-select menu
  // can land before the router has applied the first, and a stale base would drop it.
  const latest = useCallback(() => (typeof window === 'undefined' ? query : window.location.search.replace(/^\?/, '')), [query]);
  const setFilter = useCallback(
    (key: FilterKey, value: string | string[] | null) => push(setFilterQuery(latest(), key, value)),
    [push, latest],
  );
  const reset = useCallback(() => push(resetFilterQuery(latest())), [push, latest]);
  const hrefFor = useCallback((path: string) => withQuery(path, query), [query]);

  return { filters, query, setFilter, reset, hrefFor };
}
