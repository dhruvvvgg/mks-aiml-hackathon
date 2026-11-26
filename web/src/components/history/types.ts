export interface SeriesProfile {
  cycle_k: (number | null)[];
  first_month: (string | null)[];
  last_month: (string | null)[];
  lifecycle_status: string[];
  observed_months: (number | null)[];
  peak_index: (number | null)[];
  peak_month: (number | null)[];
  zero_month_share: (number | null)[];
  zero_months: (number | null)[];
}

export interface SeriesFile {
  family: string;
  n_series: number;
  hist_months: string[];
  fc_months: string[];
  hist: { demand: (number | null)[][]; units_sold: (number | null)[][]; demand_flag: string[] };
  fc: {
    p10: (number | null)[][];
    p50: (number | null)[][];
    p90: (number | null)[][];
    expected_order: string[];
    series_status: string[];
    lifecycle_flag: string[];
  };
  keys: {
    sku: string[];
    region: string[];
    channel: string[];
    customer: string[];
    powertrain: string[];
    customers_in_history: Record<string, string[]>;
    profile: SeriesProfile;
  };
  legend: { demand_flag: string[]; series_status: string[]; lifecycle_flag: string[] };
}

export interface Table<R extends unknown[] = unknown[]> {
  columns: string[];
  rows: R[];
}

export interface FiltersFile {
  families: Table<[string, string, string]>;
  skus: Table<[string, string, string]>;
  regions: string[];
  channels: string[];
  customers: string[];
}

export interface InsightsFile {
  insights: { id: string; numbers: Record<string, number | string>; source: string; text: string; view: string }[];
}

/** Columnar anomaly file: arrays are parallel; coded columns hold indexes into `dict`. */
export interface AnomalyFile {
  family?: string;
  n: number;
  dict: {
    action: string[];
    classification: string[];
    detector: string[];
    effect_on: string[];
    magnitude_unit: string[];
    scope: string[];
    type: string[];
  };
  action: number[];
  classification: number[];
  confidence: (number | null)[];
  date: (string | null)[];
  detector: number[];
  effect_on: number[];
  id: string[];
  magnitude: (number | null)[];
  magnitude_unit: (number | null)[];
  reason: string[];
  region: (string | null)[];
  scope: number[];
  sku: (string | null)[];
  type: number[];
}

/** One decoded anomaly row. */
export interface Anomaly {
  id: string;
  date: string | null;
  family: string | null;
  sku: string | null;
  region: string | null;
  /** Type label; calendar events drop their scope text so they group together. */
  type: string;
  classification: string;
  scope: string;
  effect: string;
  reason: string;
  action: string;
  detector: string;
  confidence: number | null;
  magnitude: number | null;
  magnitudeUnit: string | null;
  /** Data errors are recording problems; events are real swings or stockouts. */
  kind: 'error' | 'event';
}
