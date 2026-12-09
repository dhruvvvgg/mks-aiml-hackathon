import { allows, hasMulti, isSet, single, valuesOf, type FilterState } from '@/lib/filters';
import type {
  FilterContextRow,
  HierarchyFile,
  MonthlyFile,
  Nums,
  SeriesFile,
  UpcomingPriceRise,
} from '@/lib/dataTypes';
import { formatMonthLabel, formatPct } from '@/lib/format';
import { isReliable, resolveThresholds, type Thresholds } from '@/lib/reliability';

/**
 * Pure selection logic behind useSelection (lib/useSelection.ts). No fetching here.
 *
 *   planSelection(filters, skuFamily, families) -> which stored file and key answers the filters,
 *     or "series" when the combination is not a stored grain (an SKU, filters that combine
 *     beyond family x region, or any filter holding more than one value).
 *   dataFromMonthly(monthly, hierarchy, plan, axis)  -> SelectionData from a stored grain
 *   dataFromSeries(files, filters, axis)             -> SelectionData summed from series/<FAM>.json
 *   describeSize / buildWarnings                     -> counts, reliability and non-comparable warnings
 *
 * Quantiles do not add up: a summed-series selection has p50 (rows do add) but no P10 to P90.
 */

export type Grain = 'total' | 'family' | 'region' | 'channel' | 'customer' | 'family_region' | 'series';

export interface SelectionPlan {
  grain: Grain;
  /** Key inside the stored file ("Total", "BSS", "BSS|Europe"); empty for a series selection. */
  key: string;
  /** Families whose series files a series selection reads. Empty when the filters contradict. */
  families: string[];
  /** true when filters name an SKU that is not in the chosen family. */
  contradictory: boolean;
}

export interface SelectionData {
  months: string[];
  nHistory: number;
  /** Reconstructed demand, history months only. */
  demand: Nums;
  /** Recorded shipments, history months only. */
  shipped: Nums;
  p10: Nums;
  p50: Nums;
  p90: Nums;
  /** Revenue over the whole axis: history months hold recorded revenue (only when historyRevenue), forecast months P50 x assumed price. */
  revenue: Nums;
  /** false for summed series: the export has no history revenue at that level, so revenue is forecast-only. */
  historyRevenue: boolean;
  /** P10 to P90 from the hierarchy for this key; false for summed series. */
  bandAvailable: boolean;
  /** Series-level counts when known from the data itself (summed series), else undefined. */
  counted?: { series: number; historyRows: number; forecastRows: number; firstHistoryMonth: string | null };
}

const pad = (n: number, fill: number | null = null): Nums => Array.from({ length: n }, () => fill);

export function planSelection(
  filters: FilterState,
  skuFamily: Record<string, string>,
  allFamilies: string[],
): SelectionPlan {
  const setKeys = (['family', 'sku', 'region', 'channel', 'customer'] as const).filter((k) => isSet(filters, k));
  if (setKeys.length === 0) return { grain: 'total', key: 'Total', families: allFamilies, contradictory: false };
  // a stored grain answers only one value per filter
  if (!hasMulti(filters)) {
    const family = single(filters, 'family');
    const region = single(filters, 'region');
    const channel = single(filters, 'channel');
    const customer = single(filters, 'customer');
    if (setKeys.length === 1 && setKeys[0] !== 'sku') {
      if (family) return { grain: 'family', key: family, families: [family], contradictory: false };
      if (region) return { grain: 'region', key: region, families: allFamilies, contradictory: false };
      if (channel) return { grain: 'channel', key: channel, families: allFamilies, contradictory: false };
      if (customer) return { grain: 'customer', key: customer, families: allFamilies, contradictory: false };
    }
    if (setKeys.length === 2 && family && region) {
      return { grain: 'family_region', key: `${family}|${region}`, families: [family], contradictory: false };
    }
  }
  // summed series: read the families the family and SKU filters allow
  let families = isSet(filters, 'family') ? allFamilies.filter((f) => allows(filters, 'family', f)) : allFamilies;
  let contradictory = false;
  const skus = valuesOf(filters, 'sku');
  if (skus.length) {
    const owners = [...new Set(skus.map((k) => skuFamily[k]).filter(Boolean))].filter((f) => allows(filters, 'family', f));
    families = families.filter((f) => owners.includes(f));
    if (families.length === 0) contradictory = true;
  }
  return { grain: 'series', key: '', families, contradictory };
}

const LEVEL_BY_GRAIN: Record<Exclude<Grain, 'series'>, string> = {
  total: 'total',
  family: 'family',
  region: 'region',
  channel: 'channel',
  customer: 'customer',
  family_region: 'family_region',
};

export const monthlyFileFor = (grain: Exclude<Grain, 'series'>) => `monthly/${grain}`;

export function dataFromMonthly(
  monthly: MonthlyFile,
  hierarchy: HierarchyFile | null,
  plan: SelectionPlan,
  months: string[],
  nHistory: number,
): SelectionData | null {
  const group = monthly.groups[plan.key];
  if (!group || plan.grain === 'series') return null;
  const nForecast = months.length - nHistory;
  const level = hierarchy?.levels[LEVEL_BY_GRAIN[plan.grain]]?.[plan.key];
  const revenue: Nums = group.revenue_usd ?? [...pad(nHistory), ...(level ? level.revenue_p50_usd : pad(nForecast))];
  return {
    months,
    nHistory,
    demand: group.demand,
    shipped: group.shipped_units,
    p10: group.p10,
    p50: group.p50,
    p90: group.p90,
    revenue,
    historyRevenue: Boolean(group.revenue_usd),
    bandAvailable: group.p10.some((v) => v != null),
  };
}

const add = (acc: number[], values: Nums, offset = 0) => {
  values.forEach((v, i) => {
    if (v != null) acc[offset + i] += v;
  });
};

export function dataFromSeries(
  files: SeriesFile[],
  filters: FilterState,
  months: string[],
  nHistory: number,
): SelectionData {
  const nForecast = months.length - nHistory;
  const demand = new Array<number>(nHistory).fill(0);
  const shipped = new Array<number>(nHistory).fill(0);
  const p50 = new Array<number>(nForecast).fill(0);
  const revenue = new Array<number>(nForecast).fill(0);
  const histRowsByMonth = new Array<number>(nHistory).fill(0);
  let series = 0;
  let forecastRows = 0;
  for (const file of files) {
    const n = file.keys.sku.length;
    for (let i = 0; i < n; i++) {
      if (!allows(filters, 'sku', file.keys.sku[i])) continue;
      if (!allows(filters, 'region', file.keys.region[i])) continue;
      if (!allows(filters, 'channel', file.keys.channel[i])) continue;
      if (!allows(filters, 'customer', file.keys.customer[i])) continue;
      series += 1;
      const d = file.hist.demand[i];
      add(demand, d);
      add(shipped, file.hist.units_sold[i]);
      d.forEach((v, m) => {
        if (v != null) histRowsByMonth[m] += 1;
      });
      add(p50, file.fc.p50[i]);
      add(revenue, file.fc.revenue_p50_usd[i]);
      forecastRows += file.fc.p50[i].filter((v) => v != null).length;
    }
  }
  const first = histRowsByMonth.findIndex((c) => c > 0);
  const hasAny = series > 0;
  return {
    months,
    nHistory,
    demand: hasAny ? [...demand, ...pad(nForecast)] : pad(months.length),
    shipped: hasAny ? [...shipped, ...pad(nForecast)] : pad(months.length),
    p10: pad(months.length),
    p50: hasAny ? [...pad(nHistory), ...p50] : pad(months.length),
    p90: pad(months.length),
    revenue: hasAny ? [...pad(nHistory), ...revenue] : pad(months.length),
    historyRevenue: false,
    bandAvailable: false,
    counted: {
      series,
      historyRows: histRowsByMonth.reduce((a, b) => a + b, 0),
      forecastRows,
      firstHistoryMonth: first >= 0 ? months[first] : null,
    },
  };
}

/* ---- size, reliability, warnings ---- */

const DIM_BY_FILTER = {
  family: 'Family_Code',
  region: 'Region',
  channel: 'Sales_Channel',
  customer: 'Customer_Name',
} as const;

export function contextRows(table: { columns: string[]; rows: unknown[][] } | undefined): FilterContextRow[] {
  if (!table) return [];
  return table.rows.map((row) => {
    const o: Record<string, unknown> = {};
    table.columns.forEach((c, i) => (o[c] = row[i]));
    return o as unknown as FilterContextRow;
  });
}

export interface SizeInfo {
  seriesCount: number | null;
  rows: number | null;
  /** First month with history for the selection ("YYYY-MM"), else the manifest start. */
  historyFirst: string;
  monthsOfHistory: number | null;
  /** Worst backtest reliability among the active stored dimensions: "high" | "medium" | "low" | null. */
  confidence: string | null;
}

const CONFIDENCE_ORDER = ['high', 'medium', 'low'];

/** Counts for the toolbar context strip. Stored dimensions read filter_context; summed series count themselves. */
export function describeSize(
  filters: FilterState,
  plan: SelectionPlan,
  rows: FilterContextRow[],
  data: SelectionData | null,
  historyStart: string,
): SizeInfo {
  // every selected value of every stored dimension (several per filter when it holds several values)
  const active = (Object.keys(DIM_BY_FILTER) as (keyof typeof DIM_BY_FILTER)[])
    .flatMap((k) => valuesOf(filters, k).map((v) => rows.find((r) => r.dimension === DIM_BY_FILTER[k] && r.key === v)))
    .filter((r): r is FilterContextRow => Boolean(r));
  const worst = active
    .map((r) => r.reliability)
    .filter(Boolean)
    .sort((a, b) => CONFIDENCE_ORDER.indexOf(b) - CONFIDENCE_ORDER.indexOf(a))[0];

  if (plan.grain === 'series' || plan.grain === 'family_region') {
    const c = data?.counted;
    if (!c) return { seriesCount: null, rows: null, historyFirst: historyStart, monthsOfHistory: null, confidence: worst ?? null };
    const first = [c.firstHistoryMonth ?? historyStart, ...active.map((r) => r.history_first)].sort().pop() ?? historyStart;
    return {
      seriesCount: c.series,
      rows: c.historyRows + c.forecastRows,
      historyFirst: first,
      monthsOfHistory: data ? data.nHistory - data.months.indexOf(first) : null,
      confidence: worst ?? null,
    };
  }
  if (plan.grain === 'total') {
    const fam = rows.filter((r) => r.dimension === DIM_BY_FILTER.family);
    if (fam.length === 0) return { seriesCount: null, rows: null, historyFirst: historyStart, monthsOfHistory: null, confidence: null };
    return {
      seriesCount: fam.reduce((a, r) => a + r.series, 0),
      rows: fam.reduce((a, r) => a + r.history_rows + r.forecast_rows, 0),
      historyFirst: historyStart,
      monthsOfHistory: Math.max(...fam.map((r) => r.history_months)),
      confidence: null,
    };
  }
  const r = active[0];
  if (!r) return { seriesCount: null, rows: null, historyFirst: historyStart, monthsOfHistory: null, confidence: null };
  return {
    seriesCount: r.series,
    rows: r.history_rows + r.forecast_rows,
    historyFirst: r.history_first,
    monthsOfHistory: r.history_months,
    confidence: r.reliability ?? null,
  };
}

/** Thresholds: series floor from manifest.json, the row and month floors from config. */
export function thresholdsFromManifest(thinSeriesBelow: number | undefined): Thresholds {
  return resolveThresholds(thinSeriesBelow == null ? null : { minSeries: thinSeriesBelow });
}

export function reliabilityOf(size: SizeInfo, thresholds: Thresholds): boolean | null {
  return isReliable({ series: size.seriesCount, rows: size.rows, months: size.monthsOfHistory }, thresholds);
}

export interface WarningInput {
  filters: FilterState;
  rows: FilterContextRow[];
  historyStart: string;
  priceRises: UpcomingPriceRise[];
  plan: SelectionPlan;
}

/** Plain-words warnings that an aggregate is not comparable. All numbers come from the data files. */
export function buildWarnings({ filters, rows, historyStart, priceRises, plan }: WarningInput): string[] {
  const out: string[] = [];
  if (priceRises.length > 0) {
    const list = priceRises.map((p) => `${formatMonthLabel(p.Start_Date)}: ${formatPct(p.Pct, 'percent')}`).join(', ');
    out.push(`Revenue is not like for like across list-price rises (${list}). Units are comparable.`);
  }
  const lateStarters = rows.filter(
    (r) =>
      (r.dimension === DIM_BY_FILTER.region || r.dimension === DIM_BY_FILTER.customer) &&
      r.history_first > historyStart &&
      !isSet(filters, r.dimension === DIM_BY_FILTER.region ? 'region' : 'customer'),
  );
  if (lateStarters.length > 0) {
    const byStart = new Map<string, string[]>();
    lateStarters.forEach((r) => byStart.set(r.history_first, [...(byStart.get(r.history_first) ?? []), r.key]));
    byStart.forEach((names, start) =>
      out.push(`${names.join(', ')} ${names.length === 1 ? 'has' : 'have'} history only from ${formatMonthLabel(start)}: earlier totals cover fewer regions and customers.`),
    );
  }
  if (plan.grain === 'series' && isSet(filters, 'customer')) {
    out.push('Customer is each series’ current customer for the whole history; a few series changed customer.');
  }
  return out;
}
