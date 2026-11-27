'use client';

import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { loadJson, loadSeries, useMonths, type MonthAxis } from '@/lib/data';
import type {
  FilterContextFile,
  FiltersFile,
  HierarchyFile,
  LandingFile,
  MonthlyFile,
  SeriesFile,
} from '@/lib/dataTypes';
import { tableObjects } from '@/lib/dataTypes';
import { activeFilterCount, useFilters, type FilterState } from '@/lib/filters';
import {
  buildWarnings,
  contextRows,
  dataFromMonthly,
  dataFromSeries,
  describeSize,
  monthlyFileFor,
  planSelection,
  reliabilityOf,
  thresholdsFromManifest,
  type Grain,
  type SelectionData,
  type SelectionPlan,
} from '@/lib/selectionCore';
import { monthsBetween } from '@/lib/months';

/**
 * useSelection(): the URL filters turned into data. Provided once by <SelectionProvider> in the AppShell;
 * every page and the toolbar's context strip read the same value.
 *
 *   const sel = useSelection();
 *   sel.status            'loading' | 'ready' | 'error'
 *   sel.filters, sel.active                     the five filters from the URL, and whether any is set
 *   sel.plan              { grain, key, families }  which stored file answered ("total", "family", "region",
 *                         "channel", "customer", "family_region") or "series" (summed from series/<FAM>.json)
 *   sel.data              SelectionData | null     aligned arrays over sel.axis.months: demand, shipped,
 *                         p10, p50, p90, revenue (forecast only), bandAvailable
 *   sel.axis              MonthAxis | null         history/forecast months from manifest.json
 *   sel.monthsCovered     "2019-01 to 2028-05"
 *   sel.seriesCount, sel.rows
 *   sel.reliable          true | false | null      thin-selection rule (manifest thin_series_below, config rows/months)
 *   sel.confidence        "high" | "medium" | "low" | null   worst backtest reliability of the active dimensions
 *   sel.nonComparable     string[]                 plain-words warnings (price-rise years, late-starting regions)
 *   sel.empty             true when the filters match no series
 *   sel.hrefFor(path)     path with the current filters in the query string
 */

export interface Selection {
  status: 'loading' | 'ready' | 'error';
  error: Error | null;
  filters: FilterState;
  active: boolean;
  plan: SelectionPlan | null;
  grain: Grain | null;
  axis: MonthAxis | null;
  data: SelectionData | null;
  monthsCovered: string | null;
  seriesCount: number | null;
  rows: number | null;
  reliable: boolean | null;
  confidence: string | null;
  nonComparable: string[];
  empty: boolean;
  hrefFor: (path: string) => string;
}

const LOADING: Selection = {
  status: 'loading',
  error: null,
  filters: {},
  active: false,
  plan: null,
  grain: null,
  axis: null,
  data: null,
  monthsCovered: null,
  seriesCount: null,
  rows: null,
  reliable: null,
  confidence: null,
  nonComparable: [],
  empty: false,
  hrefFor: (path) => path,
};

const SelectionContext = createContext<Selection>(LOADING);

/** Read the shared selection. Outside the provider it returns a loading state. */
export const useSelection = () => useContext(SelectionContext);

interface Aux {
  skuFamily: Record<string, string>;
  families: string[];
  filterContext: FilterContextFile;
  priceRises: LandingFile['landing']['upcoming']['price_rises'];
}

function useAux(): { aux: Aux | null; error: Error | null } {
  const [state, setState] = useState<{ aux: Aux | null; error: Error | null }>({ aux: null, error: null });
  useEffect(() => {
    let live = true;
    Promise.all([
      loadJson<FiltersFile>('filters'),
      loadJson<FilterContextFile>('filter_context'),
      loadJson<LandingFile>('landing'),
    ]).then(
      ([filters, filterContext, landing]) => {
        if (!live) return;
        const skuFamily: Record<string, string> = {};
        tableObjects<{ SKU_ID: string; Family_Code: string }>(filters.skus).forEach((r) => (skuFamily[r.SKU_ID] = r.Family_Code));
        const families = tableObjects<{ Family_Code: string }>(filters.families).map((r) => r.Family_Code);
        setState({ aux: { skuFamily, families, filterContext, priceRises: landing.landing.upcoming.price_rises }, error: null });
      },
      (error: Error) => live && setState({ aux: null, error }),
    );
    return () => {
      live = false;
    };
  }, []);
  return state;
}

async function loadSelectionData(plan: SelectionPlan, filters: FilterState, axis: MonthAxis): Promise<SelectionData | null> {
  const nHistory = axis.historyMonths.length;
  if (plan.grain === 'series') {
    if (plan.families.length === 0) return null;
    const files = await Promise.all(plan.families.map((f) => loadSeries<SeriesFile>(f)));
    return dataFromSeries(files, filters, axis.months, nHistory);
  }
  const [monthly, hierarchy] = await Promise.all([
    loadJson<MonthlyFile>(monthlyFileFor(plan.grain)),
    loadJson<HierarchyFile>('hierarchy'),
  ]);
  if (monthly.months.length !== axis.months.length || monthly.months[nHistory] !== axis.forecastStart) {
    throw new Error('monthly file months do not match manifest.json');
  }
  const data = dataFromMonthly(monthly, hierarchy, plan, axis.months, nHistory);
  if (!data) return null;
  if (plan.grain === 'family_region') {
    const files = await Promise.all(plan.families.map((f) => loadSeries<SeriesFile>(f)));
    const counted = dataFromSeries(files, filters, axis.months, nHistory).counted;
    return { ...data, counted };
  }
  return data;
}

/** Compute the selection. Used only by <SelectionProvider>. Needs a Suspense boundary (reads the URL). */
function useSelectionState(): Selection {
  const { filters, hrefFor } = useFilters();
  const monthsState = useMonths();
  const { aux, error: auxError } = useAux();
  const filterKey = JSON.stringify(filters);

  const plan = useMemo(
    () => (aux ? planSelection(filters, aux.skuFamily, aux.families) : null),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [filterKey, aux],
  );

  const [loaded, setLoaded] = useState<{ key: string; data: SelectionData | null; error: Error | null } | null>(null);
  const axis = monthsState.data;
  const key = `${filterKey}`;
  useEffect(() => {
    if (!plan || !axis) return;
    let live = true;
    loadSelectionData(plan, filters, axis).then(
      (data) => live && setLoaded({ key, data, error: null }),
      (error: Error) => live && setLoaded({ key, data: null, error }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [plan, axis, key]);

  return useMemo<Selection>(() => {
    const error = monthsState.error ?? auxError ?? (loaded?.key === key ? loaded.error : null);
    const active = activeFilterCount(filters) > 0;
    if (error) return { ...LOADING, status: 'error', error, filters, active, hrefFor };
    if (!plan || !axis || !aux || loaded?.key !== key) {
      return { ...LOADING, filters, active, plan, axis, hrefFor };
    }
    const data = loaded.data;
    const rows = contextRows(aux.filterContext.table);
    const size = describeSize(filters, plan, rows, data, axis.historyStart);
    const thresholds = thresholdsFromManifest(axis.thresholds?.thin_series_below);
    const empty = plan.contradictory || (size.seriesCount != null && size.seriesCount === 0) || data === null;
    const first = size.historyFirst;
    const covered = monthsBetween(axis.historyStart, first) > 0 ? first : axis.historyStart;
    return {
      status: 'ready',
      error: null,
      filters,
      active,
      plan,
      grain: plan.grain,
      axis,
      data,
      monthsCovered: `${covered} to ${axis.forecastEnd}`,
      seriesCount: empty ? 0 : size.seriesCount,
      rows: empty ? 0 : size.rows,
      reliable: empty ? false : reliabilityOf(size, thresholds),
      confidence: size.confidence,
      nonComparable: buildWarnings({ filters, rows, historyStart: axis.historyStart, priceRises: aux.priceRises, plan }),
      empty,
      hrefFor,
    };
  }, [filters, hrefFor, monthsState.error, auxError, loaded, key, plan, axis, aux]);
}

/** Wrap the app once, inside a Suspense boundary. */
export function SelectionProvider({ children }: { children: React.ReactNode }) {
  const value = useSelectionState();
  return <SelectionContext.Provider value={value}>{children}</SelectionContext.Provider>;
}
