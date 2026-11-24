import { config } from '@/config';

export interface Thresholds {
  minSeries: number;
  minRows: number;
  minMonths: number;
}

export interface SelectionSize {
  series?: number | null;
  rows?: number | null;
  months?: number | null;
}

/** Thresholds: defaults from config, overridden by the manifest (thin_series_below becomes minSeries; see selectionCore.thresholdsFromManifest). */
export function resolveThresholds(override?: Partial<Thresholds> | null): Thresholds {
  return { ...config.reliability, ...(override ?? {}) };
}

/**
 * true: selection is large enough; false: thin; null: size not known yet.
 * An empty selection (no series) is thin.
 */
export function isReliable(size: SelectionSize, thresholds: Thresholds = config.reliability): boolean | null {
  const { series, rows, months } = size;
  if (series == null && rows == null && months == null) return null;
  if (series != null && series < thresholds.minSeries) return false;
  if (rows != null && rows < thresholds.minRows) return false;
  if (months != null && months < thresholds.minMonths) return false;
  return true;
}
