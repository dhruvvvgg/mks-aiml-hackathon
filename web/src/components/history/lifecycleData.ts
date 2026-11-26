import { tableObjects, type Table } from '@/lib/dataTypes';
import { monthsBetween } from '@/lib/months';

export interface LifecycleFile {
  sku_lifecycle: Table;
  launch_curve: Table;
  launch_pairs: Table;
  launch_headline: Table;
}

export interface LifecycleSku {
  sku: string;
  family: string;
  description: string;
  powertrain: string;
  launch: string | null;
  eol: string | null;
  replaces: string | null;
  status: string;
}

export function lifecycleSkus(file: LifecycleFile): LifecycleSku[] {
  return tableObjects<Record<string, string | null>>(file.sku_lifecycle).map((r) => ({
    sku: String(r.SKU_ID),
    family: String(r.Family_Code),
    description: String(r.SKU_Description ?? ''),
    powertrain: String(r.Powertrain_Application ?? ''),
    launch: r.Launch_Date ?? null,
    eol: r.EOL_Date ?? null,
    replaces: r.Replaces_SKU ?? null,
    status: String(r.Lifecycle_Status),
  }));
}

export interface PairError {
  sku: string;
  predecessor: string;
  level: string;
  wape: number | null;
  bias: number | null;
}

export function launchPairs(file: LifecycleFile): PairError[] {
  return tableObjects<Record<string, string | number | null>>(file.launch_pairs).map((r) => ({
    sku: String(r.SKU_ID),
    predecessor: String(r.Replaces_SKU),
    level: String(r.level),
    wape: r.wape as number | null,
    bias: r.bias as number | null,
  }));
}

/** Value of a monthly array at an offset from a month (months may be outside the axis). */
export function valueAtOffset(months: string[], values: (number | null)[], month: string, offset: number): number | null {
  const at = months.indexOf(month);
  if (at < 0) return null;
  const v = values[at + offset];
  return v ?? null;
}

export { monthsBetween };

/** Nearest-rank percentile of a sorted array; q between 0 and 1. */
export function quantile(sorted: number[], q: number): number | null {
  if (!sorted.length) return null;
  const at = Math.min(sorted.length - 1, Math.max(0, Math.round(q * (sorted.length - 1))));
  return sorted[at];
}
