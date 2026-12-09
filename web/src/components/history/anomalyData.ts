'use client';

import { useMemo } from 'react';
import { loadJson, useLoaded } from '@/lib/data';
import { allows, isSet, valuesOf, type FilterState } from '@/lib/filters';
import { TYPE_ORDER, TYPE_PALETTE } from './consts';
import { familyCodesFor } from './seriesData';
import type { Anomaly, AnomalyFile, FiltersFile } from './types';

export function decodeAnomalies(file: AnomalyFile, family: string | null): Anomaly[] {
  const d = file.dict;
  const out: Anomaly[] = [];
  for (let i = 0; i < file.n; i++) {
    const classification = d.classification[file.classification[i]];
    out.push({
      id: file.id[i],
      date: file.date[i],
      family,
      sku: file.sku[i],
      region: file.region[i],
      type: d.type[file.type[i]],
      classification,
      scope: d.scope[file.scope[i]],
      effect: d.effect_on[file.effect_on[i]],
      reason: file.reason[i],
      action: d.action[file.action[i]],
      detector: d.detector[file.detector[i]],
      confidence: file.confidence[i],
      magnitude: file.magnitude[i],
      magnitudeUnit: file.magnitude_unit[i] == null ? null : d.magnitude_unit[file.magnitude_unit[i] as number],
      kind: classification === 'real event' ? 'event' : 'error',
    });
  }
  return out;
}

/** Colour for a type: fixed by its place in TYPE_ORDER; unlisted types (calendar events) share the tail. */
export function typeColor(type: string): string {
  const at = (TYPE_ORDER as readonly string[]).indexOf(type);
  if (at >= 0) return TYPE_PALETTE[at % TYPE_PALETTE.length];
  let h = 0;
  for (const ch of type) h = (h + ch.charCodeAt(0)) % TYPE_PALETTE.length;
  return TYPE_PALETTE[h];
}

export interface AnomalyData {
  all: Anomaly[];
  /** Every loaded row before the SKU, region and family filters (for looking up an event by id). */
  raw: Anomaly[];
  loading: boolean;
  error: Error | null;
}

/** Register rows for the selected families plus the calendar and customer events (not tied to a SKU). */
export function useAnomalyRows(filters: FilterState): AnomalyData {
  const lists = useLoaded<FiltersFile>('filters', () => loadJson<FiltersFile>('filters'));
  const codes = useMemo(() => {
    if (!lists.data) return null;
    return familyCodesFor(lists.data, filters);
  }, [lists.data, filters]);
  const key = codes ? codes.join(',') : 'pending';
  const state = useLoaded<Anomaly[]>(`anomalies:${key}`, async () => {
    if (!codes) return [];
    const [events, ...files] = await Promise.all([
      loadJson<AnomalyFile>('anomalies/_events'),
      ...codes.map((c) => loadJson<AnomalyFile>(`anomalies/${c}`)),
    ]);
    return [...decodeAnomalies(events, null), ...files.flatMap((f, i) => decodeAnomalies(f, codes[i]))];
  });
  const familyName = useMemo(() => {
    const map = new Map<string, string>();
    lists.data?.families.rows.forEach((r) => map.set(r[0], r[1]));
    return map;
  }, [lists.data]);
  const rows = useMemo(() => {
    if (!state.data) return [];
    return state.data.filter((a) => matches(a, filters, familyName));
  }, [state.data, filters, familyName]);
  return { all: rows, raw: state.data ?? [], loading: state.loading || !codes || lists.loading, error: state.error ?? lists.error };
}

/** Does an anomaly belong to the selection? Events carry a scope text instead of a SKU and region. */
function matches(a: Anomaly, f: FilterState, familyName: Map<string, string>): boolean {
  if (a.sku || a.family) {
    if (a.family && !allows(f, 'family', a.family)) return false;
    if (!allows(f, 'sku', a.sku)) return false;
    if (a.region && !allows(f, 'region', a.region)) return false;
    return true;
  }
  // calendar and customer events, or rows that lost their SKU
  if (isSet(f, 'sku')) return false;
  const scope = a.scope;
  const anyIn = (key: 'family' | 'region' | 'customer', text: (v: string) => string) =>
    valuesOf(f, key).some((v) => scope.includes(text(v)));
  if (scope.startsWith('Product_Family:')) {
    return !isSet(f, 'family') || anyIn('family', (v) => familyName.get(v) ?? '\u0000');
  }
  if (scope.startsWith('Region:')) return !isSet(f, 'region') || anyIn('region', (v) => v);
  if (scope.startsWith('Customer:')) {
    if (isSet(f, 'customer') && !anyIn('customer', (v) => v)) return false;
    return !isSet(f, 'region') || anyIn('region', (v) => v);
  }
  if (isSet(f, 'customer') || isSet(f, 'region')) return scope.startsWith('Global');
  return true;
}
