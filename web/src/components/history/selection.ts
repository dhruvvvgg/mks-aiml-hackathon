'use client';

import { useCallback } from 'react';
import { usePathname, useRouter } from 'next/navigation';
import { FILTER_KEYS, isSet, serializeFilters, useFilters, withQuery, type FilterKey, type FilterState } from '@/lib/filters';

/** The drill-down order. Channel is a filter but not a drill level. */
export const LEVELS = ['family', 'sku', 'region', 'customer'] as const;
export type Level = (typeof LEVELS)[number];

export const LEVEL_LABEL: Record<Level, string> = {
  family: 'Family',
  sku: 'SKU',
  region: 'Region',
  customer: 'Customer',
};

export const LEVEL_PLURAL: Record<Level, string> = {
  family: 'families',
  sku: 'SKUs',
  region: 'regions',
  customer: 'customers',
};

/** URL filters plus a setter that can change several filters at once (the breadcrumbs need it). */
export function useHistFilters() {
  const base = useFilters();
  const router = useRouter();
  const pathname = usePathname();
  const setMany = useCallback(
    (patch: Partial<Record<FilterKey, string | string[] | null>>) => {
      const next: FilterState = { ...base.filters };
      for (const key of FILTER_KEYS) {
        if (key in patch) {
          const v = patch[key];
          const values = v == null ? [] : Array.isArray(v) ? v : [v];
          if (values.length) next[key] = values;
          else delete next[key];
        }
      }
      router.replace(withQuery(pathname, serializeFilters(next, base.query).toString()), { scroll: false });
    },
    [base.filters, base.query, router, pathname],
  );
  return { ...base, setMany };
}

/** First drill level that has no filter yet (one or more values counts as set); null when every level is fixed. */
export function nextLevel(filters: FilterState): Level | null {
  for (const level of LEVELS) if (!isSet(filters, level)) return level;
  return null;
}

/** Filters that clear everything below a level (used by breadcrumbs). */
export function clearBelow(level: Level | null): Partial<Record<FilterKey, null>> {
  const patch: Partial<Record<FilterKey, null>> = {};
  const start = level === null ? 0 : LEVELS.indexOf(level) + 1;
  for (const l of LEVELS.slice(start)) patch[l] = null;
  return patch;
}

export function anyFilter(filters: FilterState): boolean {
  return FILTER_KEYS.some((k) => isSet(filters, k));
}
