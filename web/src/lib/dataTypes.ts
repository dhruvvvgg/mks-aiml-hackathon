/**
 * Typed shapes of the export files under /public/data that more than one page reads.
 * Source of truth: export_schema.md. Only fields the app reads are typed; the rest stays open.
 * Month strings are "YYYY-MM"; arrays named p10/p50/p90 are aligned with the file's month list.
 */

export type Nums = (number | null)[];

export interface Thresholds {
  reliability_high_wape_below: number;
  reliability_medium_wape_below: number;
  thin_series_below: number;
  source?: string;
}

export interface ManifestFile {
  forecast_start: string;
  forecast_end: string;
  history_start: string;
  history_end: string;
  thresholds: Thresholds;
  [key: string]: unknown;
}

/** monthly/<grain>.json */
export interface MonthlyGroup {
  demand: Nums;
  shipped_units: Nums;
  p10: Nums;
  p50: Nums;
  p90: Nums;
  p50_ev_switch_off: Nums;
  p50_ev_switch_on: Nums;
  /** Recorded revenue of the cleaned sales rows in history months; P50 times the assumed price in forecast months. */
  revenue_usd: Nums;
}
export interface MonthlyFile {
  grain: string;
  key_column: string | null;
  months: string[];
  n_history: number;
  note: string;
  groups: Record<string, MonthlyGroup>;
}

/** hierarchy.json: forecast months only, each key has its own P10 to P90. */
export interface HierarchyGroup {
  p10: number[];
  p50: number[];
  p90: number[];
  p50_raw: number[];
  revenue_p50_usd: number[];
  row_p10_sum: number[];
  row_p90_sum: number[];
}
export interface HierarchyFile {
  months: string[];
  levels: Record<string, Record<string, HierarchyGroup>>;
}

/** series/<FAM>.json */
export interface SeriesFile {
  family: string;
  n_series: number;
  hist_months: string[];
  fc_months: string[];
  hist: { demand: Nums[]; units_sold: Nums[]; demand_flag: string[] };
  fc: {
    p10: Nums[];
    p50: Nums[];
    p90: Nums[];
    revenue_p50_usd: Nums[];
    series_status: string[];
    expected_order: string[];
    lifecycle_flag: string[];
  };
  keys: {
    sku: string[];
    region: string[];
    channel: string[];
    customer: string[];
    powertrain: string[];
  };
}

export interface Table<C extends string = string> {
  columns: C[];
  rows: (string | number | boolean | null)[][];
}

export interface FilterContextRow {
  dimension: string;
  key: string;
  forecast_rows: number;
  series: number;
  history_rows: number;
  history_months: number;
  history_first: string;
  history_last: string;
  reliability: string;
  reliability_flag: string;
  interval_available: boolean;
  backtest_wape_clean: number | null;
}
export interface FilterContextFile {
  table: Table;
  thresholds: Thresholds;
}

export interface FiltersFile {
  channels: string[];
  customers: string[];
  regions: string[];
  families: Table;
  skus: Table;
}

export interface Decision {
  confidence: string;
  owner: string;
  rank: number;
  risk_type: string;
  row_type: string;
  series: string;
  suggested_action: string;
  units_at_risk: number;
  value_at_risk_usd: number;
}

export interface UpcomingEvent {
  Description: string;
  Event_ID: string;
  Event_Type: string;
  Scope_Value: string;
  Start_Date: string;
  End_Date: string;
}
export interface UpcomingPriceRise {
  Description: string;
  Event_ID: string;
  Pct: number;
  Start_Date: string;
}
export interface LandingFile {
  landing: {
    backtest_reliability: {
      bias: number;
      interval_coverage_80_all_origins: number;
      late_wape: number;
      model: string;
      row_wape: number;
      scope: string;
      wape_month_total: number;
    };
    change_vs_last12_demand: number;
    change_last12_vs_prior12_demand: number;
    forecast_p50_19m_units: number;
    forecast_p50_first12m_units: number;
    forecast_window: [string, string];
    history_last12_demand_units: number;
    history_prior12_demand_units: number;
    next_month: { Date: string; p10: number; p50: number; p90: number };
    range_19m_sum_of_monthly_p10_p90: [number, number];
    range_first12m_sum_of_monthly_p10_p90: [number, number];
    range_note: string;
    revenue_p50_usd: number;
    top_exceptions: Decision[];
    upcoming: {
      eols: { EOL_Date: string; Lifecycle_Status: string; SKU_ID: string }[];
      events: UpcomingEvent[];
      launches: { Launch_Date: string; Lifecycle_Status: string; Replaces_SKU: string | null; SKU_ID: string }[];
      price_rises: UpcomingPriceRise[];
    };
  };
  actions: {
    series_rows: number;
    units_at_risk_exception_headline: number;
    value_at_risk_exception_headline_usd: number;
    rules: { value_at_risk: string; note: string; confidence: string };
  };
  definitions: Record<string, string>;
  money: { average_price_assumed: number; revenue_p50_usd: number; value_at_risk_exceptions_usd: number };
  price_pull_forward: { base_assumption: string };
  top5_decisions_for_tomorrow: Decision[];
  [key: string]: unknown;
}

export interface AccuracyFile {
  segments: Table;
  scope: { row_wape: number; scope: string };
}

export interface InsightRow {
  id: string;
  view: string;
  text: string;
  source: string;
  numbers: Record<string, number | string>;
}
export interface InsightsFile {
  insights: InsightRow[];
}

export interface ActionsFile {
  actions: Table;
}

/** Turn a TABLE into objects keyed by column name. */
export function tableObjects<T = Record<string, unknown>>(table: Table | undefined | null): T[] {
  if (!table) return [];
  const { columns, rows } = table;
  return rows.map((row) => {
    const out: Record<string, unknown> = {};
    columns.forEach((c, i) => {
      out[c] = row[i];
    });
    return out as T;
  });
}
