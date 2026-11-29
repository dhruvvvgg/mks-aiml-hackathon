import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { FilterContextFile, HierarchyFile, LandingFile, MonthlyFile, SeriesFile } from './dataTypes';
import { monthRange } from './months';
import { mixFromMonthly } from './mix';
import { buildWarnings, contextRows, dataFromMonthly, dataFromSeries, describeSize, planSelection } from './selectionCore';
import { seamOf } from './timelineSeam';

const read = <T,>(file: string): T => JSON.parse(readFileSync(join(__dirname, '../../public/data', `${file}.json`), 'utf8')) as T;
const manifest = read<{ history_start: string; history_end: string; forecast_start: string; forecast_end: string }>('manifest');
const months = [...monthRange(manifest.history_start, manifest.history_end), ...monthRange(manifest.forecast_start, manifest.forecast_end)];
const nHistory = monthRange(manifest.history_start, manifest.history_end).length;
const families = ['BSS', 'CSS', 'ELA', 'HYD', 'PMP', 'PTC', 'THM'];

describe('planSelection', () => {
  const skuFamily = { 'BSS-001': 'BSS' };
  it('uses stored grains where they exist', () => {
    expect(planSelection({}, skuFamily, families)).toMatchObject({ grain: 'total', key: 'Total' });
    expect(planSelection({ family: 'BSS' }, skuFamily, families)).toMatchObject({ grain: 'family', key: 'BSS' });
    expect(planSelection({ region: 'Europe' }, skuFamily, families)).toMatchObject({ grain: 'region' });
    expect(planSelection({ family: 'BSS', region: 'Europe' }, skuFamily, families)).toMatchObject({ grain: 'family_region', key: 'BSS|Europe' });
  });
  it('sums series for an SKU or combinations beyond a stored grain', () => {
    expect(planSelection({ sku: 'BSS-001' }, skuFamily, families)).toMatchObject({ grain: 'series', families: ['BSS'] });
    expect(planSelection({ region: 'Europe', channel: 'Export' }, skuFamily, families)).toMatchObject({ grain: 'series', families });
  });
  it('flags a SKU outside the chosen family', () => {
    expect(planSelection({ sku: 'BSS-001', family: 'CSS' }, skuFamily, families).contradictory).toBe(true);
  });
});

describe('stored files agree with each other', () => {
  const total = read<MonthlyFile>('monthly/total');
  const hierarchy = read<HierarchyFile>('hierarchy');
  it('months on the monthly file are the manifest axis, and the seam is history_end / forecast_start', () => {
    expect(total.months).toEqual(months);
    const data = dataFromMonthly(total, hierarchy, planSelection({}, {}, families), months, nHistory)!;
    const seam = seamOf(months, [{ series: { history: data.demand, forecast: data.p50 } }]);
    expect(seam).toEqual({ lastHistory: manifest.history_end, firstForecast: manifest.forecast_start });
    expect(data.bandAvailable).toBe(true);
    expect(data.historyRevenue).toBe(true);
    expect(data.revenue[0]).not.toBeNull();
    expect(data.revenue.length).toBe(months.length);
  });
  it('mix by family adds up to the landing history and forecast windows', () => {
    const landing = read<LandingFile>('landing').landing;
    const rows = mixFromMonthly(read<MonthlyFile>('monthly/family'), 12);
    expect(rows.reduce((a, r) => a + r.last, 0)).toBe(landing.history_last12_demand_units);
    const next = rows.reduce((a, r) => a + r.next, 0);
    // family P50s are the family-level sums; the landing figure sums the rounded rows: they agree within 0.1%
    expect(Math.abs(next / landing.forecast_p50_first12m_units - 1)).toBeLessThan(0.001);
  });
});

describe('series aggregation', () => {
  const files = families.map((f) => read<SeriesFile>(`series/${f}`));
  it('summing every series reproduces the total P50 and history', () => {
    const agg = dataFromSeries(files, {}, months, nHistory);
    const total = read<MonthlyFile>('monthly/total').groups.Total;
    expect(agg.bandAvailable).toBe(false);
    expect(agg.historyRevenue).toBe(false);
    expect(agg.revenue[0]).toBeNull();
    expect(agg.p10.every((v) => v == null)).toBe(true);
    expect(agg.demand[0]).toBe(total.demand[0]);
    // each series P50 is exported at 1 decimal, so the sum of ~3,000 series can differ from the total by up to
    // 0.05 x n_series units; allow that rounding bound, not more
    const bound = 0.05 * files.reduce((a, f) => a + f.n_series, 0);
    expect(Math.abs((agg.p50[nHistory] as number) - (total.p50[nHistory] as number))).toBeLessThanOrEqual(bound);
    expect(agg.counted?.series).toBe(files.reduce((a, f) => a + f.n_series, 0));
  });
  it('an SKU filter keeps only that SKU and reads as thin', () => {
    const fam = files[0];
    const agg = dataFromSeries([fam], { sku: fam.keys.sku[0] }, months, nHistory);
    expect(agg.counted!.series).toBeGreaterThan(0);
    expect(agg.counted!.series).toBeLessThan(fam.n_series);
  });
  it('an impossible combination is empty', () => {
    const agg = dataFromSeries([files[0]], { sku: 'NOPE-000' }, months, nHistory);
    expect(agg.counted!.series).toBe(0);
    expect(agg.demand.every((v) => v == null)).toBe(true);
  });
});

describe('size and warnings', () => {
  const ctx = contextRows(read<FilterContextFile>('filter_context').table);
  const landing = read<LandingFile>('landing').landing;
  it('totals come from the family rows', () => {
    const size = describeSize({}, planSelection({}, {}, families), ctx, null, manifest.history_start);
    expect(size.seriesCount).toBe(ctx.filter((r) => r.dimension === 'Family_Code').reduce((a, r) => a + r.series, 0));
  });
  it('warns about price rises and late-starting regions, from the data', () => {
    const w = buildWarnings({ filters: {}, rows: ctx, historyStart: manifest.history_start, priceRises: landing.upcoming.price_rises, plan: planSelection({}, {}, families) });
    expect(w.some((t) => t.startsWith('Revenue is not like for like'))).toBe(true);
    expect(w.some((t) => t.includes('Middle East & Africa'))).toBe(true);
  });
  it('does not warn about a region the filter already picked', () => {
    const w = buildWarnings({ filters: { region: 'Middle East & Africa' }, rows: ctx, historyStart: manifest.history_start, priceRises: [], plan: planSelection({ region: 'Middle East & Africa' }, {}, families) });
    expect(w.some((t) => t.startsWith('Middle East & Africa'))).toBe(false);
  });
});
