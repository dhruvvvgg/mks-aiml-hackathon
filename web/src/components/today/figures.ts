import { config } from '@/config';
import type { AccuracyFile, ActionsFile, LandingFile } from '@/lib/dataTypes';
import { tableObjects } from '@/lib/dataTypes';
import { allows, isSet, single, type FilterState } from '@/lib/filters';
import { monthlyFileFor, type SelectionData, type SelectionPlan } from '@/lib/selectionCore';

/**
 * Today headline figures. With no filter every figure is landing.json as stored. With filters each tile follows
 * the selection wherever the export has that slice, and otherwise keeps the portfolio value and says so:
 *   forecast and next 12 against last 12   the selection's monthly rows (monthly/<grain>.json, or summed series files)
 *   backtest WAPE                          accuracy.json segments, one filter on family, region, channel or customer
 *   value at risk, units, flagged series   actions.json series rows, filtered on family, SKU, region and customer
 * Nothing is derived as a residual: every figure is a stored value or a plain sum of stored values.
 */

export interface ForecastFigure {
  p50: number;
  band: [number, number] | null;
  source: string;
}
export interface ChangeFigure {
  change: number | null;
  next: number;
  last: number;
  source: string;
}
export interface WapeFigure {
  wape: number;
  naive: number | null;
  /** true when the filter has no accuracy slice and the portfolio value is shown. */
  portfolio: boolean;
  source: string;
}
export interface RiskFigure {
  usd: number;
  units: number;
  series: number;
  portfolio: boolean;
  /** false when the selection has no flagged series: value at risk is not defined for it, and the tile says so instead of showing $0. */
  applicable: boolean;
  source: string;
}

const sum = (values: ReadonlyArray<number | null | undefined>) => values.reduce<number>((a, v) => a + (v ?? 0), 0);

export function forecastFigure(data: SelectionData, plan: SelectionPlan): ForecastFigure {
  const p50 = data.p50.slice(data.nHistory);
  const band: [number, number] | null = data.bandAvailable ? [sum(data.p10.slice(data.nHistory)), sum(data.p90.slice(data.nHistory))] : null;
  return { p50: sum(p50), band, source: plan.grain === 'series' ? 'series files' : `${monthlyFileFor(plan.grain)}.json` };
}

export function changeFigure(data: SelectionData, plan: SelectionPlan): ChangeFigure {
  const w = config.windows.mixMonths;
  const next = sum(data.p50.slice(data.nHistory, data.nHistory + w));
  const last = sum(data.demand.slice(data.nHistory - w, data.nHistory));
  return {
    change: last > 0 ? next / last - 1 : null,
    next,
    last,
    source: plan.grain === 'series' ? 'series files' : `${monthlyFileFor(plan.grain)}.json`,
  };
}

const ACCURACY_DIM = { family: 'Family_Code', region: 'Region', channel: 'Sales_Channel', customer: 'Customer_Name' } as const;

/**
 * WAPE for the selection when exactly one of family, region, channel or customer is set, with exactly one value (and no SKU);
 * else the portfolio value, flagged `portfolio: true` (several values have no single accuracy segment).
 */
export function wapeFigure(filters: FilterState, landing: LandingFile, accuracy: AccuracyFile | null | undefined): WapeFigure {
  const portfolioNaive = tableObjects<{ dimension: string; subset: string; wape_snaive: number }>(accuracy?.segments).find(
    (r) => r.dimension === 'all' && r.subset === 'all origins',
  )?.wape_snaive ?? null;
  const portfolio = { wape: landing.landing.backtest_reliability.row_wape, naive: portfolioNaive, source: 'landing.json, accuracy.json' };
  const set = (Object.keys(filters) as (keyof FilterState)[]).filter((k) => isSet(filters, k));
  if (set.length === 0) return { ...portfolio, portfolio: false };
  const key = set[0] as keyof typeof ACCURACY_DIM;
  const value = single(filters, key);
  if (set.length === 1 && key in ACCURACY_DIM && value !== undefined) {
    const row = tableObjects<{ dimension: string; segment: string; subset: string; wape_final: number; wape_snaive: number }>(accuracy?.segments).find(
      (r) => r.dimension === ACCURACY_DIM[key] && r.segment === value && r.subset === 'all origins',
    );
    if (row) return { wape: row.wape_final, naive: row.wape_snaive, portfolio: false, source: 'accuracy.json' };
  }
  return { ...portfolio, portfolio: true };
}

interface ActionRow {
  series: string;
  row_type: string;
  customer: string;
  Family_Code: string;
  units_at_risk: number;
  value_at_risk_usd: number;
}

/** Value at risk and flagged series. The channel is not on the action rows, so a channel filter keeps the portfolio value. */
export function riskFigure(filters: FilterState, landing: LandingFile, actions: ActionsFile | null | undefined): RiskFigure {
  const L = landing.actions;
  const portfolio = { usd: L.value_at_risk_exception_headline_usd, units: L.units_at_risk_exception_headline, series: L.series_rows, source: 'landing.json' };
  const set = Object.values(filters).some((v) => v.length > 0);
  if (!set) return { ...portfolio, portfolio: false, applicable: true };
  if (isSet(filters, 'channel') || !actions) return { ...portfolio, portfolio: true, applicable: true };
  const rows = tableObjects<ActionRow>(actions.actions).filter((r) => {
    if (r.row_type !== 'series') return false;
    const [sku, region] = r.series.split(' | ');
    return (
      allows(filters, 'family', r.Family_Code) &&
      allows(filters, 'sku', sku) &&
      allows(filters, 'region', region) &&
      allows(filters, 'customer', r.customer)
    );
  });
  return { usd: sum(rows.map((r) => r.value_at_risk_usd)), units: sum(rows.map((r) => r.units_at_risk)), series: rows.length, portfolio: false, applicable: rows.length > 0, source: 'actions.json' };
}
