'use client';

import { useMemo } from 'react';
import { hasMulti, isSet, useFilters, valueLabel, valuesOf, type FilterKey, type FilterState } from '@/lib/filters';
import { isReliable, resolveThresholds } from '@/lib/reliability';
import { formatMonthRange } from '@/lib/format';
import { useJson, type AsyncState } from '@/lib/data';
import { records, sumOrNull, type Manifest } from './data';
import { familiesFor, useMatchedSeries, useSeriesFiles, type SeriesRef } from './series';

interface MonthlyFile {
  months: string[];
  n_history: number;
  groups: Record<string, Record<'demand' | 'shipped_units' | 'p10' | 'p50' | 'p90' | 'p50_ev_switch_on', Array<number | null>>>;
}

interface FilterContext {
  table: { columns: string[]; rows: unknown[][] };
  thresholds: { thin_series_below: number };
}

type Nums = Array<number | null>;

export interface Timeline {
  months: string[];
  /** Number of history months; the rest are forecast months. */
  nHistory: number;
  demand: Nums;
  shipped: Nums;
  p10: Nums;
  p50: Nums;
  p90: Nums;
  /** What the P10 to P90 band is: the file's own interval for a group, a single series' row interval, or none. */
  band: 'group' | 'series' | 'none';
  label: string;
}

export interface Selection {
  filters: FilterState;
  query: string;
  loading: boolean;
  error: Error | null;
  timeline: Timeline | null;
  seriesCount: number | null;
  rows: number | null;
  monthsCovered: string | null;
  reliable: boolean | null;
  empty: boolean;
  /** Matched series (series path only). */
  matched: SeriesRef[];
  manifest: Manifest | null;
  /** The monthly file and group key the selection maps to, when it maps to one (also the hierarchy level and key). */
  groupLevel: { file: string; key: string } | null;
}

const DIMENSION: Record<string, string> = {
  family: 'Family_Code',
  region: 'Region',
  channel: 'Sales_Channel',
  customer: 'Customer_Name',
};

/** Which monthly file and group the filters point at, or null when the selection needs series files. */
function groupFor(filters: FilterState): { file: string; key: string; label: string } | null {
  // a stored group answers only one value per filter; several values are a summed-series selection
  if (hasMulti(filters)) return null;
  const set = (['family', 'sku', 'region', 'channel', 'customer'] as const).filter((k) => isSet(filters, k));
  if (set.length === 0) return { file: 'total', key: 'Total', label: 'All series' };
  if (set.length === 1 && set[0] !== 'sku') return { file: set[0], key: valuesOf(filters, set[0])[0], label: valueLabel(filters, set[0]) };
  if (set.length === 2 && isSet(filters, 'family') && isSet(filters, 'region')) {
    const family = valuesOf(filters, 'family')[0];
    const region = valuesOf(filters, 'region')[0];
    return { file: 'family_region', key: `${family}|${region}`, label: `${family}, ${region}` };
  }
  return null;
}

function labelOf(filters: FilterState): string {
  const parts = (['family', 'sku', 'region', 'channel', 'customer'] as const).filter((k) => isSet(filters, k)).map((k) => valueLabel(filters, k));
  return parts.length ? parts.join(', ') : 'All series';
}

/**
 * The shared selection for the forecast and act pages: the URL filters turned into one timeline
 * (history, P50 and, where the data has one, a P10 to P90 band) plus the counts behind it.
 * Groups use the monthly files (the file's own interval); anything finer is summed from the series files.
 */
export function useSelection(): Selection {
  const { filters, query } = useFilters();
  const manifest = useJson<Manifest>('manifest');
  const group = groupFor(filters);
  const monthly: AsyncState<MonthlyFile> = useJson<MonthlyFile>(`monthly/${group?.file ?? 'total'}`);
  const context = useJson<FilterContext>('filter_context');
  const needSeries = group === null || group.file === 'family_region';
  const series = useSeriesFiles(needSeries ? familiesFor(filters) : null);
  const matched = useMatchedSeries(needSeries ? series.data : null, filters);

  return useMemo<Selection>(() => {
    const loading = manifest.loading || monthly.loading || context.loading || (needSeries && series.loading);
    const error = manifest.error ?? monthly.error ?? context.error ?? (needSeries ? series.error : null);
    const base: Selection = {
      filters,
      query,
      loading,
      error,
      timeline: null,
      seriesCount: null,
      rows: null,
      monthsCovered: null,
      reliable: null,
      empty: false,
      matched,
      manifest: manifest.data,
      groupLevel: group ? { file: group.file, key: group.key } : null,
    };
    if (loading || error || !manifest.data) return base;
    const m = manifest.data;
    let timeline: Timeline | null = null;

    if (group && monthly.data) {
      const g = monthly.data.groups[group.key];
      if (g) {
        timeline = {
          months: monthly.data.months,
          nHistory: monthly.data.n_history,
          demand: g.demand,
          shipped: g.shipped_units,
          p10: g.p10,
          p50: g.p50,
          p90: g.p90,
          band: 'group',
          label: group.label,
        };
      }
    } else if (series.data) {
      const first = series.data[0];
      if (first && matched.length > 0) {
        const hist = first.hist_months;
        const fc = first.fc_months;
        const months = [...hist, ...fc];
        const col = (pick: (r: SeriesRef) => Nums | undefined, len: number): Nums =>
          Array.from({ length: len }, (_, k) => sumOrNull(matched.map((r) => pick(r)?.[k])));
        const hLen = hist.length;
        const fLen = fc.length;
        const histOf = (key: 'demand' | 'units_sold') => col((r) => r.file.hist[key][r.i], hLen);
        const fcOf = (key: 'p10' | 'p50' | 'p90') => col((r) => r.file.fc[key][r.i], fLen);
        const padHist: Nums = Array.from({ length: hLen }, () => null);
        const padFc: Nums = Array.from({ length: fLen }, () => null);
        const single = matched.length === 1;
        timeline = {
          months,
          nHistory: hLen,
          demand: [...histOf('demand'), ...padFc],
          shipped: [...histOf('units_sold'), ...padFc],
          p10: [...padHist, ...(single ? fcOf('p10') : padFc)],
          p50: [...padHist, ...fcOf('p50')],
          p90: [...padHist, ...(single ? fcOf('p90') : padFc)],
          band: single ? 'series' : 'none',
          label: labelOf(filters),
        };
      }
    }

    // Counts behind the view.
    let seriesCount: number | null = null;
    let rows: number | null = null;
    if (needSeries) {
      if (series.data) {
        seriesCount = matched.length;
        rows = matched.reduce((acc, r) => {
          const h = r.file.hist.demand[r.i].filter((v) => v !== null).length;
          const f = (r.file.fc.series_status[r.i] ?? '').split('').filter((c) => c !== '-').length;
          return acc + h + f;
        }, 0);
      }
    } else {
      const dims = records<{ dimension: string; key: string; series: number; forecast_rows: number; history_rows: number }>(
        context.data?.table,
      );
      // stored groups only answer single-value selections, so this holds one value; if it ever held several, any of them matches
      const active = (Object.keys(filters) as FilterKey[]).find((k) => isSet(filters, k));
      const wanted = active ? DIMENSION[active] : DIMENSION.family;
      const mine = dims.filter((d) => d.dimension === wanted && (!active || valuesOf(filters, active).includes(d.key)));
      seriesCount = mine.reduce((a, d) => a + d.series, 0);
      rows = mine.reduce((a, d) => a + d.forecast_rows + d.history_rows, 0);
    }

    const monthsWithData = timeline ? timeline.demand.filter((v) => v !== null).length : null;
    const reliable = isReliable(
      { series: seriesCount, rows, months: monthsWithData },
      resolveThresholds(),
    );
    const first = timeline ? timeline.months[timeline.demand.findIndex((v) => v !== null)] : null;
    return {
      ...base,
      timeline,
      seriesCount,
      rows,
      reliable: timeline ? reliable : seriesCount === 0 ? false : reliable,
      empty: !timeline,
      monthsCovered: first ? formatMonthRange(first, m.forecast_end) : formatMonthRange(m.history_start, m.forecast_end),
    };
  }, [filters, query, manifest, monthly, context, series, matched, group, needSeries]);
}
