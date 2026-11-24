import type { Nums } from '@/lib/dataTypes';

/**
 * The seam of a combined chart: the last month that holds history and the first month that holds a forecast,
 * read from the data itself so a chart can assert them against manifest.json (history_end, forecast_start).
 */

interface SeamSeries {
  series: {
    history?: Nums;
    shipments?: Nums;
    forecast?: Nums;
    scenarios?: { name: string; data: Nums }[];
  };
}

const firstIndex = (data: Nums | undefined) => (data ?? []).findIndex((v) => v != null);
const lastIndex = (data: Nums | undefined) => {
  const d = data ?? [];
  for (let i = d.length - 1; i >= 0; i--) if (d[i] != null) return i;
  return -1;
};

/** The last history month and first forecast month actually present in the data, over every mode. */
export function seamOf(months: string[], modes: SeamSeries[]): { lastHistory: string | null; firstForecast: string | null } {
  let last = -1;
  let first = Number.POSITIVE_INFINITY;
  for (const m of modes) {
    for (const h of [m.series.history, m.series.shipments]) last = Math.max(last, lastIndex(h));
    for (const f of [m.series.forecast, ...(m.series.scenarios ?? []).map((sc) => sc.data)]) {
      const i = firstIndex(f);
      if (i >= 0) first = Math.min(first, i);
    }
  }
  return {
    lastHistory: last >= 0 ? months[last] : null,
    firstForecast: Number.isFinite(first) ? months[first] : null,
  };
}
