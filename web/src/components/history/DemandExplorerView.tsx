'use client';

import { useMemo } from 'react';
import { ChevronRight } from 'lucide-react';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Reveal } from '@/components/Reveal';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { config } from '@/config';
import { chartBox, chartVars, colors, familyColors } from '@/lib/chartTheme';
import { useForecastStart, useJson, useMonths } from '@/lib/data';
import { formatInt, formatMonthLabel, formatPct } from '@/lib/format';
import { tableObjects, type Table } from '@/lib/dataTypes';
import { FILTER_LABELS, isSet, valueLabel, valuesOf } from '@/lib/filters';
import { cn } from '@/lib/utils';
import { ErrorBlock, Gate, NoMatch } from './common';
import { SIZE } from './consts';
import { SeriesChart, esc, type Marker } from './SeriesChart';
import { aggregate, groupBy, median, seasonalIndex, selectSeries, sum, useSeriesFiles, type Ref } from './seriesData';
import { LEVELS, LEVEL_LABEL, LEVEL_PLURAL, clearBelow, nextLevel, useHistFilters, type Level } from './selection';
import { lifecycleSkus, type LifecycleFile } from './lifecycleData';
import type { InsightsFile } from './types';

const monthShort = (n: number, locale: string) =>
  new Intl.DateTimeFormat(locale, { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(0, n - 1, 1)));

const SECTIONS = [
  { id: 'timeline', label: 'Timeline' },
  { id: 'drill-down', label: 'Drill down' },
  { id: 'profile', label: 'Profile' },
] as const;

export function DemandExplorerView() {
  const { filters, setMany, reset } = useHistFilters();
  const months = useMonths();
  const forecastStart = useForecastStart();
  const series = useSeriesFiles(filters);
  const lifecycle = useJson<LifecycleFile>('lifecycle');
  const insights = useJson<InsightsFile>('insights');

  const refs = useMemo(() => (series.files ? selectSeries(series.files, filters) : []), [series.files, filters]);
  const axis = months.data;
  const agg = useMemo(
    () => (axis && series.files && refs.length ? aggregate(refs, { hist: axis.historyMonths, fc: axis.forecastMonths }) : null),
    [axis, series.files, refs],
  );

  const level = nextLevel(filters);

  /* lifecycle markers for the SKUs in the selection */
  const lifeEvents = useMemo(() => {
    if (!lifecycle.data || !agg) return null;
    const inSel = new Set(refs.map((r) => r.file.keys.sku[r.i]));
    const byMonth = new Map<string, { launch: string[]; eol: string[] }>();
    const note = (month: string | null, kind: 'launch' | 'eol', sku: string) => {
      if (!month || !agg.months.includes(month)) return;
      const cell = byMonth.get(month) ?? { launch: [], eol: [] };
      cell[kind].push(sku);
      byMonth.set(month, cell);
    };
    for (const s of lifecycleSkus(lifecycle.data)) {
      if (!inSel.has(s.sku)) continue;
      note(s.launch, 'launch', s.sku);
      note(s.eol, 'eol', s.sku);
    }
    return byMonth;
  }, [lifecycle.data, agg, refs]);

  const markers = useMemo<Marker[]>(() => {
    if (!lifeEvents) return [];
    const mk = (kind: 'launch' | 'eol', name: string, color: string, symbol: string): Marker => ({
      name,
      color,
      symbol,
      points: [...lifeEvents.entries()].filter(([, v]) => v[kind].length).map(([month]) => ({ month, y: 0 })),
    });
    return [mk('launch', 'Launch', colors.good, 'triangle'), mk('eol', 'End of life', colors.risk, 'diamond')].filter((m) => m.points.length);
  }, [lifeEvents]);

  const extraHover = useMemo(
    () => (month: string) => {
      const cell = lifeEvents?.get(month);
      if (!cell) return '';
      const list = (skus: string[]) =>
        `${esc(skus.slice(0, SIZE.hoverReasons).join(', '))}${skus.length > SIZE.hoverReasons ? ` and ${formatInt(skus.length - SIZE.hoverReasons)} more` : ''}`;
      return [
        cell.launch.length ? `<div>Launch: <b>${list(cell.launch)}</b></div>` : '',
        cell.eol.length ? `<div>End of life: <b>${list(cell.eol)}</b></div>` : '',
      ].join('');
    },
    [lifeEvents],
  );

  const loading = series.loading || months.loading || forecastStart.loading;
  const err = series.error ?? months.error ?? forecastStart.error;

  const cut = Number(insights.data?.insights.find((i) => i.id === 'demand_explorer.zero_months')?.numbers.cut ?? Number.NaN);

  return (
    <PageFrame title="Demand explorer" insight={<Insight view="demand_explorer" />} note={<Breadcrumbs />} sections={SECTIONS}>
      <Gate loading={loading} error={err} what="series for this selection">
        {!agg || !axis || !forecastStart.data ? (
          <NoMatch filters={filters} reset={reset} />
        ) : (
          <>
            <Section id="timeline" title="Timeline" description="What shipped, what was asked for and what is forecast, for the selection above.">
            <Kpis agg={agg} />
            <Panel
              variant="primary"
              title="Recorded shipments, reconstructed demand and forecast"
              footer={!agg.bandValid ? 'The P10 to P90 band appears when one series is selected: bands from different series do not add up.' : undefined}
              description="Units per month for the selection: what shipped, what was asked for, and the forecast."
              hint={
                <>
                  <p>Pale line: recorded shipments, what left the plant. Solid line: reconstructed demand, what customers asked for: shipments plus units lost to stockouts, minus backorders shipped late. Dashed line: the forecast P50, our central estimate, for the months after the history ends.</p>
                </>
              }
            >
              <SeriesChart
                agg={agg}
                forecastStart={forecastStart.data}
                label={`Monthly units for ${formatInt(agg.nSeries)} series: recorded shipments, reconstructed demand and the forecast, with the forecast start marked.`}
                markers={markers}
                extraHover={extraHover}
              />
            </Panel>
            </Section>
            <Section id="drill-down" title="Drill down" description="The next level of the selection, one row each.">
              <DrillPanel refs={refs} level={level} setMany={setMany} />
            </Section>
            <Section id="profile" title="Profile of the selection" description="How seasonal it is, how often it sits at zero, how often it orders, and when orders are expected.">
              <CardGrid cols="four">
                <SeasonalityPanel refs={refs} histMonths={axis.historyMonths} />
                <ZeroPanel refs={refs} cut={cut} />
                <CyclePanel refs={refs} />
                <OrderTimingPanel families={valuesOf(filters, 'family')} regions={valuesOf(filters, 'region')} narrowed={isSet(filters, 'sku') || isSet(filters, 'customer') || isSet(filters, 'channel')} />
              </CardGrid>
            </Section>
          </>
        )}
      </Gate>
    </PageFrame>
  );
}

function Breadcrumbs() {
  const { filters, setMany } = useHistFilters();
  const crumbs = LEVELS.filter((l) => isSet(filters, l));
  return (
    <nav aria-label="Drill-down path" className="flex flex-wrap items-center gap-1 text-callout">
      <button
        type="button"
        onClick={() => setMany({ family: null, sku: null, region: null, customer: null })}
        className="min-h-9 rounded-control px-2 font-semibold text-tint hover:bg-accent max-lg:min-h-11"
        aria-current={crumbs.length === 0 ? 'page' : undefined}
      >
        All families
      </button>
      {crumbs.map((l, idx) => (
        <span key={l} className="flex items-center gap-1">
          <ChevronRight className="size-4 text-ink-3" aria-hidden />
          <button
            type="button"
            title={`${LEVEL_LABEL[l]}: step back to this level`}
            onClick={() => setMany({ ...clearBelow(l) })}
            aria-current={idx === crumbs.length - 1 ? 'page' : undefined}
            className={cn(
              'min-h-9 rounded-control px-2 hover:bg-accent max-lg:min-h-11',
              idx === crumbs.length - 1 ? 'font-semibold text-ink' : 'text-tint',
            )}
          >
            <span className="text-ink-2">{LEVEL_LABEL[l]} </span>
            {valueLabel(filters, l)}
          </button>
        </span>
      ))}
      {isSet(filters, 'channel') ? (
        <span className="ml-2 rounded-full bg-fill-4 px-3 py-1 text-ink-2">
          {FILTER_LABELS.channel}: <span className="font-semibold text-ink">{valueLabel(filters, 'channel')}</span>
        </span>
      ) : null}
    </nav>
  );
}

function Kpis({ agg }: { agg: NonNullable<ReturnType<typeof aggregate>> }) {
  const shipped = sum(agg.shipped);
  const demand = sum(agg.demand);
  const fc = sum(agg.p50);
  return (
    <div className={`${kpiGrid} lg:grid-cols-4`}>
      <KpiTile label="Series in this selection" value={formatInt(agg.nSeries)} detail={`${formatInt(agg.rows)} product-region-months`} />
      <KpiTile label="Recorded shipments" value={formatInt(shipped)} unit="units" detail="units over the history" />
      <KpiTile
        label="Reconstructed demand"
        value={formatInt(demand)}
        unit="units"
        detail={`${formatInt(demand - shipped)} more than shipped (${formatPct(shipped ? (demand - shipped) / shipped : null)})`}
      />
      <KpiTile
        label="Forecast P50"
        value={formatInt(fc)}
        unit="units"
        detail="units over the forecast months"
        footnote="Sum of the P50 in the series files (each series month to one decimal). Today sums rounded point forecasts and the accuracy page sums unrounded P50, so the totals differ slightly: rounding each series month adds up across thousands of series."
      />
    </div>
  );
}

interface Group {
  key: string;
  series: number;
  shipped: number;
  demand: number;
  forecast: number;
  zero: number | null;
  family: string | null;
}

function DrillPanel({
  refs,
  level,
  setMany,
  className,
}: {
  refs: Ref[];
  level: Level | null;
  setMany: ReturnType<typeof useHistFilters>['setMany'];
  className?: string;
}) {
  const groups = useMemo<Group[]>(() => {
    const lvl: Level = level ?? 'customer';
    return [...groupBy(refs, lvl).entries()].map(([key, rs]) => ({
      key,
      series: rs.length,
      shipped: sum(rs.flatMap((r) => r.file.hist.units_sold[r.i])),
      demand: sum(rs.flatMap((r) => r.file.hist.demand[r.i])),
      forecast: sum(rs.flatMap((r) => r.file.fc.p50[r.i])),
      zero: median(rs.map((r) => r.file.keys.profile.zero_month_share[r.i]).filter((v): v is number => v != null)),
      family: rs[0].file.family,
    }));
  }, [refs, level]);

  const lvl: Level = level ?? 'customer';
  const columns: Column<Group>[] = [
    {
      key: 'key',
      header: LEVEL_LABEL[lvl],
      value: (g) => g.key,
      render: (g) =>
        level ? (
          <button
            type="button"
            onClick={() => setMany({ [level]: [g.key] })}
            className="text-left font-semibold text-tint underline-offset-2 hover:underline focus-visible:outline-2"
          >
            {lvl === 'family' && g.family ? (
              <span aria-hidden className="mr-1 inline-block size-2 rounded-full" style={{ background: familyColors[g.family] }} />
            ) : null}
            {g.key}
          </button>
        ) : (
          g.key
        ),
    },
    { key: 'series', header: 'Series', value: (g) => g.series, render: (g) => formatInt(g.series), numeric: true },
    { key: 'demand', header: 'Demand', value: (g) => g.demand, render: (g) => formatInt(g.demand), numeric: true },
    { key: 'forecast', header: 'Forecast P50', value: (g) => g.forecast, render: (g) => formatInt(g.forecast), numeric: true },
    { key: 'zero', header: 'Zero months', value: (g) => g.zero, render: (g) => formatPct(g.zero), numeric: true },
  ];

  return (
    <Panel
      className={className}
      collapsible
      title={level ? `Drill into ${LEVEL_PLURAL[level]}` : 'Customers in this series'}
      description={level ? `Pick a ${LEVEL_LABEL[level].toLowerCase()} to narrow the chart. The path above writes the URL filters.` : 'Every filter level is fixed.'}
    >
      <DataTable
        caption={`Next level of the drill-down: ${LEVEL_PLURAL[lvl]}`}
        columns={columns}
        rows={groups}
        csvName={`demand-explorer-${LEVEL_PLURAL[lvl]}`}
        rowKey={(g) => g.key}
        initialRows={config.table.drillRows}
      />
    </Panel>
  );
}

function barOption(categories: string[], values: number[], color: string, yFormatter?: (v: number) => string, name?: string): EChartsOption {
  return {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true },
    xAxis: { type: 'category', data: categories, axisLabel: { interval: 0, hideOverlap: true } },
    yAxis: { type: 'value', axisLabel: { formatter: yFormatter ?? ((v: number) => formatInt(v)) } },
    series: [
      {
        type: 'bar',
        name: name ?? 'Value',
        data: values,
        itemStyle: { color },
      },
    ],
  } as EChartsOption;
}

function SeasonalityPanel({ refs, histMonths }: { refs: Ref[]; histMonths: string[] }) {
  const idx = useMemo(() => seasonalIndex(refs, histMonths), [refs, histMonths]);
  const option = useMemo<EChartsOption>(() => {
    const base = barOption(
      idx.map((i) => monthShort(i.month, 'en-US')),
      idx.map((i) => i.index),
      colors.history,
      (v) => v.toFixed(1),
      'Seasonal index',
    );
    const s = (base.series as { markLine?: unknown }[])[0];
    s.markLine = { silent: true, symbol: 'none', lineStyle: { color: colors.ink2, type: 'dashed' }, label: { show: false }, data: [{ yAxis: 1 }] };
    (base as { tooltip: { valueFormatter: (v: number) => string } }).tooltip.valueFormatter = (v: number) => v.toFixed(2);
    return base;
  }, [idx]);
  const peak = idx.reduce<{ month: number; index: number } | null>((b, i) => (!b || i.index > b.index ? i : b), null);
  return (
    <Panel
      title="Seasonality profile"
      description={peak ? `Average month = 1. Strongest month: ${monthShort(peak.month, 'en-US')} (${peak.index.toFixed(2)}).` : 'Average month = 1.'}
      hint="Each series is divided by its own average, then the selection is averaged. A bar above the dashed line is a month that usually runs above a normal month."
    >
      {idx.length ? <EChart option={option} label="Seasonal index by calendar month" /> : <EmptyState className="min-h-40" title="No history to profile" hint="Broaden the filters." />}
    </Panel>
  );
}

function ZeroPanel({ refs, cut }: { refs: Ref[]; cut: number }) {
  const shares = useMemo(
    () => refs.map((r) => r.file.keys.profile.zero_month_share[r.i]).filter((v): v is number => v != null),
    [refs],
  );
  const bins = useMemo(() => {
    const width = Number.isFinite(cut) && cut > 0 ? cut : 1;
    const n = Math.ceil(1 / width);
    const counts = new Array<number>(n).fill(0);
    for (const v of shares) counts[Math.min(n - 1, Math.floor(v / width))] += 1;
    return counts.map((c, i) => ({ label: `${formatPct(i * width)} to ${formatPct(Math.min(1, (i + 1) * width))}`, count: c }));
  }, [shares, cut]);
  const med = median(shares);
  const lumpy = shares.filter((v) => v > cut).length;
  const option = useMemo(
    () => barOption(bins.map((b) => b.label), bins.map((b) => b.count), colors.shipments, undefined, 'Series'),
    [bins],
  );
  return (
    <Panel
      title="Zero months"
      description={`Share of months with no order. Median ${formatPct(med)}.`}
      hint={
        <>
          <p>{`${formatInt(lumpy)} of ${formatInt(shares.length)} series with a zero-month share on record sit above ${formatPct(cut)}.`}</p>
          <p>A zero month is a month with no order from that customer. In lumpy series it is normal ordering, so it is kept as zero demand and never treated as an error.</p>
        </>
      }
    >
      {shares.length ? <EChart option={option} label="Number of series by share of zero months" /> : <EmptyState className="min-h-40" title="No series" hint="Broaden the filters." />}
    </Panel>
  );
}

function CyclePanel({ refs }: { refs: Ref[] }) {
  const cycles = useMemo(() => {
    const map = new Map<number, number>();
    for (const r of refs) {
      const k = r.file.keys.profile.cycle_k[r.i];
      if (k != null) map.set(k, (map.get(k) ?? 0) + 1);
    }
    return [...map.entries()].sort((a, b) => a[0] - b[0]);
  }, [refs]);
  const peakMonths = useMemo(() => {
    const map = new Map<number, number>();
    for (const r of refs) {
      const m = r.file.keys.profile.peak_month[r.i];
      if (m != null) map.set(m, (map.get(m) ?? 0) + 1);
    }
    let best: [number, number] | null = null;
    for (const e of map) if (!best || e[1] > best[1]) best = e;
    return best;
  }, [refs]);
  const total = cycles.reduce((t, c) => t + c[1], 0);
  const option = useMemo(
    () => barOption(cycles.map((c) => (c[0] === 0 ? 'No fixed cycle' : c[0] === 1 ? 'Monthly' : `Every ${c[0]} months`)), cycles.map((c) => c[1]), colors.history, undefined, 'Series'),
    [cycles],
  );
  const monthly = cycles.find((c) => c[0] === 1)?.[1] ?? 0;
  return (
    <Panel
      title="Order cycle"
      description={`${formatInt(monthly)} of ${formatInt(total)} series order every month${peakMonths ? `; the peak month is most often ${monthShort(peakMonths[0], 'en-US')}` : ''}.`}
      hint="Some customers order every few months, not monthly. The cycle is how many months pass between orders, found from each series history. The forecast puts its orders in the expected months only."
    >
      {cycles.length ? <EChart option={option} label="Number of series by ordering cycle" /> : <EmptyState className="min-h-40" title="No cycle data" hint="Broaden the filters." />}
    </Panel>
  );
}


interface OrderTimingRow {
  Family_Code: string;
  Region: string;
  Date: string;
  series: number;
  expected_orders: number;
}

/** Expected orders per forecast month for the selected family and region (outputs/dashboard/order_timing_family_region). */
/** The order-timing rows are keyed by family and region, so several of either are filtered row by row. */
function OrderTimingPanel({ families, regions, narrowed }: { families: string[]; regions: string[]; narrowed: boolean }) {
  const file = useJson<{ months: string[]; table: Table }>('order_timing');
  const rows = useMemo(() => tableObjects<OrderTimingRow>(file.data?.table), [file.data]);
  const byMonth = useMemo(() => {
    const map = new Map<string, { orders: number; series: number }>();
    for (const r of rows) {
      if ((families.length && !families.includes(r.Family_Code)) || (regions.length && !regions.includes(r.Region))) continue;
      const cell = map.get(r.Date) ?? { orders: 0, series: 0 };
      cell.orders += r.expected_orders;
      cell.series += r.series;
      map.set(r.Date, cell);
    }
    return (file.data?.months ?? []).filter((m) => map.has(m)).map((m) => ({ month: m, ...(map.get(m) as { orders: number; series: number }) }));
  }, [rows, families, regions, file.data]);
  const option = useMemo<EChartsOption>(() => {
    const base = barOption(
      byMonth.map((b) => b.month),
      byMonth.map((b) => b.orders),
      colors.forecast,
      undefined,
      'Expected orders',
    );
    (base as { xAxis: { axisLabel: Record<string, unknown> } }).xAxis.axisLabel = { interval: 0, hideOverlap: true, formatter: (v: string) => formatMonthLabel(v) };
    (base as { tooltip: { valueFormatter: (v: number) => string } }).tooltip.valueFormatter = (v: number) => `${formatInt(v)} series`;
    return base;
  }, [byMonth]);
  const scope = [families.join(', '), regions.join(', ')].filter(Boolean).join(' in ') || 'all families and regions';
  const series = byMonth[0]?.series;
  return (
    <Panel
      title="Expected orders per month"
      description={`Series expected to place an order in each forecast month, for ${scope}.`}
      hint={
        <>
          <p>{`How many of the ${series != null ? formatInt(series) : ''} series are expected to place an order.${narrowed ? ' Shown for the family and region only; SKU, customer and channel are not split further.' : ''}`}</p>
          <p>A series that orders every few months has no order in most months. This counts the series expected to order in each forecast month, from each series order cycle. Months with fewer orders carry the zeros in the forecast.</p>
        </>
      }
    >
      {file.error ? (
        <ErrorBlock what="the order timing file" error={file.error} />
      ) : (
        <Reveal ready={!file.loading} placeholder={<div style={chartVars('secondary')}><LoadingState what="order timing" shape="chart" className={chartBox} /></div>}>
          {byMonth.length ? (
            <EChart option={option} label={`Series expected to order in each forecast month for ${scope}`} />
          ) : (
            <EmptyState className="min-h-40" title="No forecast orders for this family and region" hint="Broaden the filters." />
          )}
        </Reveal>
      )}
    </Panel>
  );
}
