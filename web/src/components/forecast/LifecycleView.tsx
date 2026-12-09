'use client';

import { useMemo, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Segmented } from '@/components/ui/segmented';
import { TablesPanel } from '@/components/TablesPanel';
import { Reveal } from '@/components/Reveal';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { EChart } from '@/components/EChart';
import { colors, familyColors } from '@/lib/chartTheme';
import { config } from '@/config';
import { useJson } from '@/lib/data';
import { activeFilterCount, useFilters, valuesOf } from '@/lib/filters';
import { formatInt, formatMonthLabel, formatPct } from '@/lib/format';
import { isReliable, resolveThresholds } from '@/lib/reliability';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { Caption } from './cells';
import { TimelineLines } from './TimelineLines';
import { records, sumAll, sumOrNull, type Manifest, type Table } from './data';
import { familiesFor, statusAt, useMatchedSeries, useSeriesFiles, type SeriesFile, type SeriesRef } from './series';

interface LifecycleJson {
  launch_curve: Table;
  series_status: Table;
  series_status_exclusive: Table;
  series_status_precedence: string[];
  sku_lifecycle: Table;
  insight_detail: Table;
  upcoming: {
    eols: Array<{ EOL_Date: string; SKU_ID: string; Lifecycle_Status: string }>;
    launches: Array<{ Launch_Date: string; SKU_ID: string; Replaces_SKU: string; Lifecycle_Status: string }>;
  };
}

const STATUS_COLOR: Record<string, string> = {
  EOL: colors.ink2,
  'EOL run-down': colors.scenario,
  'lost account': colors.risk,
  'new launch': colors.forecast,
  active: colors.history,
};
const ACTIVE = 'active';
const EOL_STATUSES = ['EOL', 'EOL run-down'];

type Nums = Array<number | null>;

function sumFc(refs: SeriesRef[], key: 'p50' | 'p90', len: number): Nums {
  return Array.from({ length: len }, (_, k) => sumOrNull(refs.map((r) => r.file.fc[key][r.i]?.[k])));
}
function sumHist(refs: SeriesRef[], len: number): Nums {
  return Array.from({ length: len }, (_, k) => sumOrNull(refs.map((r) => r.file.hist.demand[r.i]?.[k])));
}

const SECTIONS = [
  { id: 'status', label: 'Status' },
  { id: 'run-down', label: 'Run-down and launches' },
  { id: 'tables', label: 'Tables' },
] as const;

export function LifecycleView() {
  const { filters } = useFilters();
  const life = useJson<LifecycleJson>('lifecycle');
  const manifest = useJson<Manifest>('manifest');
  const files = useSeriesFiles(familiesFor(filters));
  const matched = useMatchedSeries(files.data, filters);
  const loose = useMatchedSeries(files.data, { ...filters, sku: undefined });

  const first = files.data?.[0];
  const hLen = first?.hist_months.length ?? 0;
  const fLen = first?.fc_months.length ?? 0;

  // Each series gets one status: the first of the stored precedence list it ever has, so the counts sum to the series total.
  // With no filter these are the stored counts (lifecycle.json series_status_exclusive); with filters the same rule runs on the matched series.
  const precedence = life.data?.series_status_precedence;
  const statuses = useMemo(() => {
    const names = precedence ?? first?.legend.series_status ?? [];
    const one = (r: SeriesRef) => names.find((n) => Array.from({ length: fLen }, (_, m) => statusAt(r, m)).includes(n));
    const own = new Map<SeriesRef, string | undefined>(matched.map((r) => [r, one(r)]));
    const stored = records<{ series_status: string; rows: number; series: number }>(life.data?.series_status_exclusive);
    const unfiltered = activeFilterCount(filters) === 0;
    return names
      .map((name) => {
        const mine = matched.filter((r) => own.get(r) === name);
        const rows = mine.reduce((a, r) => a + Array.from({ length: fLen }, (_, m) => statusAt(r, m)).filter((s) => s !== null && s !== undefined).length, 0);
        const st = unfiltered ? stored.find((x) => x.series_status === name) : undefined;
        return { name, series: st ? st.series : mine.length, rows: st ? st.rows : rows };
      })
      .filter((s) => s.series > 0);
  }, [matched, first, fLen, precedence, life.data, filters]);

  const reliable = isReliable({ series: matched.length }, resolveThresholds());
  const loading = files.loading || life.loading;

  return (
    <PageFrame
      title="Lifecycle: forecast side"
      context={{
        monthsCovered: manifest.data ? `${formatMonthLabel(manifest.data.forecast_start)} to ${formatMonthLabel(manifest.data.forecast_end)}` : null,
        seriesCount: files.data ? matched.length : null,
        rows: files.data ? statuses.reduce((a, s) => a + s.rows, 0) : null,
        reliable: files.data ? reliable : null,
      }}
      insight={<Insights view="lifecycle" reliable={files.data ? reliable : null} />}
      sections={SECTIONS}
    >
      {!loading && (files.error || !files.data || !life.data || !first) ? (
        <EmptyState title="Could not load lifecycle data" hint="Run the export step (make app) so the data files exist, then reload this page." kind="error" />
      ) : (
        <Reveal ready={!loading} placeholder={<LoadingState what="lifecycle data" />}>
          <div className="flex min-w-0 flex-col gap-6">
            {!files.data || !life.data || !first ? null : matched.length === 0 ? (
              <EmptyState title="No series match these filters" hint="Broaden the selection: clear the SKU or customer first, or reset all filters." />
            ) : (
              <>
                <Section id="status" title="Status" description="How many series are active, launching, running down or lost, and when.">
                  <div className={`${kpiGrid} lg:grid-cols-[repeat(var(--n),minmax(0,1fr))]`} style={{ '--n': Math.min(statuses.length, config.layout.kpiMax) } as React.CSSProperties}>
                    {statuses.map((s) => (
                      <KpiTile
                        key={s.name}
                        label={`Series with status: ${s.name}`}
                        value={formatInt(s.series)}
                        detail={`${formatInt(s.rows)} forecast rows`}
                        tone={s.name === 'lost account' ? 'risk' : 'neutral'}
                      />
                    ))}
                  </div>
                  <p className="-mt-1 text-footnote text-ink-2">
                    Each series is counted once, under its most specific status (lost account, then new launch, then end of life, then plain active), so the tiles add up to the {formatInt(statuses.reduce((a, s) => a + s.series, 0))} forecast series in this selection.
                  </p>
                  <StatusPanel statuses={statuses} matched={matched} fLen={fLen} months={first.fc_months} />
                </Section>
                <Section id="run-down" title="Run-down and launches" description="Series reaching end of life, how a launch ramps up, and each planned launch against the SKU it replaces.">
                  <CardGrid cols="three">
                    <EolPanel part="chart" matched={matched} life={life.data} first={first} hLen={hLen} fLen={fLen} forecastStart={manifest.data?.forecast_start} />
                    <LaunchBandPanel life={life.data} />
                    <LaunchPairsPanel life={life.data} loose={loose} first={first} hLen={hLen} fLen={fLen} forecastStart={manifest.data?.forecast_start} skuFilter={valuesOf(filters, 'sku')} />
                  </CardGrid>
                </Section>
                <Section id="tables" title="Tables" description="The tables behind the charts: every series reaching end of life and every planned launch.">
                  <TablesPanel
                    tables={[
                      {
                        id: 'eol',
                        label: 'End of life',
                        title: 'End-of-life run-downs',
                        description: 'Series with an announced end of life: run-down start and the month P50 reaches zero.',
                        render: () => <EolPanel part="table" matched={matched} life={life.data!} first={first} hLen={hLen} fLen={fLen} forecastStart={manifest.data?.forecast_start} />,
                      },
                      {
                        id: 'launches',
                        label: 'Planned launches',
                        title: 'Planned launches and the SKU each one replaces',
                        description: 'Each planned launch replaces an SKU that reaches end of life.',
                        render: () => <LaunchTablePanel life={life.data!} loose={loose} skuFilter={valuesOf(filters, 'sku')} />,
                      },
                    ]}
                  />
                </Section>
              </>
            )}
          </div>
        </Reveal>
      )}
    </PageFrame>
  );
}

function StatusPanel({ statuses, matched, fLen, months }: { statuses: Array<{ name: string; series: number }>; matched: SeriesRef[]; fLen: number; months: string[] }) {
  const option = useMemo<EChartsOption>(() => {
    // month by month a series can sit in EOL run-down before EOL, so the bars list every month-level status except plain active
    const names = Object.keys(STATUS_COLOR).filter((n) => n !== ACTIVE);
    return {
      legend: { data: names },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true },
      xAxis: { type: 'category', data: months, axisLabel: { hideOverlap: true } },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
      series: names.map((n) => ({
        type: 'bar',
        stack: 'status',
        name: n,
        itemStyle: { color: STATUS_COLOR[n] },
        data: Array.from({ length: fLen }, (_, m) => matched.filter((r) => statusAt(r, m) === n).length),
      })),
    } as EChartsOption;
  }, [statuses, matched, fLen, months]);
  const active = statuses.find((s) => s.name === ACTIVE);
  return (
    <Panel
      variant="primary"
      title="Series that are not plain active, by forecast month"
      description="Count of series in each lifecycle status."
      hint={active ? `${formatInt(active.series)} series are plain active and are left out of the bars.` : undefined}
    >
      <EChart option={option} label="Number of series in each non-active lifecycle status by forecast month" />
    </Panel>
  );
}

function EolPanel({ part, matched, life, first, hLen, fLen, forecastStart }: { part: 'chart' | 'table'; matched: SeriesRef[]; life: LifecycleJson; first: SeriesFile; hLen: number; fLen: number; forecastStart?: string }) {
  const eol = useMemo(() => matched.filter((r) => Array.from({ length: fLen }, (_, m) => statusAt(r, m)).some((s) => s && EOL_STATUSES.includes(s))), [matched, fLen]);
  const eolDates = useMemo(() => new Map(records<{ SKU_ID: string; EOL_Date: string | null }>(life.sku_lifecycle).map((s) => [s.SKU_ID, s.EOL_Date])), [life]);
  const months = [...first.hist_months, ...first.fc_months];
  const pad = (n: number): Nums => Array.from({ length: n }, () => null);
  const rows = eol.map((r) => {
    const stat = Array.from({ length: fLen }, (_, m) => statusAt(r, m));
    const runDown = stat.findIndex((s) => s === 'EOL run-down');
    const zero = stat.findIndex((s) => s === 'EOL');
    const hist = r.file.hist.demand[r.i];
    return {
      sku: r.sku,
      region: r.region,
      customer: r.customer,
      eolDate: eolDates.get(r.sku) ?? null,
      runDownFrom: runDown >= 0 ? first.fc_months[runDown] : null,
      zeroFrom: zero >= 0 ? first.fc_months[zero] : null,
      p50: sumAll(r.file.fc.p50[r.i]),
      last: sumAll(hist.slice(hist.length - fLen)),
    };
  });
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'sku', header: 'SKU', value: (r) => r.sku },
    { key: 'region', header: 'Region', value: (r) => r.region },
    { key: 'customer', header: 'Customer', value: (r) => r.customer },
    { key: 'eol', header: 'Announced end of life', value: (r) => r.eolDate, render: (r) => formatMonthLabel(r.eolDate) },
    { key: 'rd', header: 'Run-down starts', value: (r) => r.runDownFrom, render: (r) => formatMonthLabel(r.runDownFrom) },
    { key: 'z', header: 'P50 reaches zero', value: (r) => r.zeroFrom, render: (r) => formatMonthLabel(r.zeroFrom) },
    { key: 'last', header: 'Demand in the equal-length period before', numeric: true, value: (r) => r.last, render: (r) => formatInt(r.last) },
    { key: 'p50', header: 'P50 over the window', numeric: true, value: (r) => r.p50, render: (r) => formatInt(r.p50) },
  ];
  if (part === 'table') {
    return <DataTable caption="Series reaching end of life" columns={cols} rows={rows} csvName="eol_run_downs" rowKey={(r) => `${r.sku}-${r.region}`} emptyTitle="No end-of-life series in this selection" emptyHint="Clear the SKU, region or customer filter." />;
  }
  return (
    <Panel
      title="End-of-life run-downs"
      description="History, then the P50 run-down to zero, summed over the series."
      hint="Summed over the series with an announced end of life."
      footer={eol.length > 0 ? 'The solid line is demand as reconstructed from the history; the dashed green line is the P50 forecast running down to zero after the line where the forecast starts. Both are summed over the series with an announced end of life.' : undefined}
    >
      {eol.length === 0 ? (
        <EmptyState className="min-h-40" title="No end-of-life series in this selection" hint="Clear the SKU, region or customer filter, or pick a family with an announced end of life." />
      ) : (
        <TimelineLines
          months={months}
          forecastStart={forecastStart}
          label="Demand history and P50 run-down of series reaching end of life"
          lines={[
            { name: 'Reconstructed demand', data: [...sumHist(eol, hLen), ...pad(fLen)], kind: 'history' },
            { name: 'P50 run-down', data: [...pad(hLen), ...sumFc(eol, 'p50', fLen)], kind: 'forecast' },
          ]}
        />
      )}
    </Panel>
  );
}

function LaunchBandPanel({ life }: { life: LifecycleJson }) {
  const curve = records<{
    age_months: number;
    curve: number;
    band_p10: number;
    band_p90: number;
    realised_mean_ratio_to_level: number;
    realised_p10: number;
    realised_p90: number;
    rows_in_backtest: number;
    share_inside_band: number;
  }>(life.launch_curve);
  const option = useMemo<EChartsOption>(() => {
    const ages = curve.map((c) => String(c.age_months));
    const band = { type: 'line', stack: 'launch-band', symbol: 'none', silent: true, tooltip: { show: false }, lineStyle: { opacity: 0 } };
    return {
      // three legend entries: the shaded band is the modelled curve's own P10 to P90 and is named in the curve's entry
      legend: { data: ['Modelled curve and its P10 to P90 band', 'Realised mean', 'Realised P10 to P90'] },
      tooltip: {
        trigger: 'axis',
        confine: true,
        valueFormatter: (v: unknown) => (typeof v === 'number' ? formatPct(v) : '-'),
      },
      xAxis: { type: 'category', data: ages, boundaryGap: false },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatPct(v) } },
      series: [
        { ...band, name: 'Launch band base', data: curve.map((c) => c.band_p10), areaStyle: { opacity: 0 } },
        { ...band, name: 'Launch band (P10 to P90)', data: curve.map((c) => c.band_p90 - c.band_p10), areaStyle: { color: colors.band }, tooltip: { show: false } },
        { type: 'line', name: 'Modelled curve and its P10 to P90 band', data: curve.map((c) => c.curve), symbol: 'none', lineStyle: { color: colors.forecast, type: 'dashed', width: 2 }, itemStyle: { color: colors.forecast } }, // check-numbers: allow line width in px
        { type: 'line', name: 'Realised mean', data: curve.map((c) => c.realised_mean_ratio_to_level), symbol: 'circle', symbolSize: 6, lineStyle: { color: colors.history, width: 2 }, itemStyle: { color: colors.history } }, // check-numbers: allow marker size in px
        { type: 'line', name: 'Realised P10 to P90', data: curve.map((c) => c.realised_p90), symbol: 'none', lineStyle: { color: colors.scenario, type: 'dashed', width: 2 }, itemStyle: { color: colors.scenario } },
        { type: 'line', name: 'Realised P10', data: curve.map((c) => c.realised_p10), symbol: 'none', lineStyle: { color: colors.scenario, type: 'dashed', width: 2 }, itemStyle: { color: colors.scenario }, tooltip: { show: false } },
      ],
    } as EChartsOption;
  }, [curve]);
  const limit = curve.length ? curve[curve.length - 1] : null;
  return (
    <Panel
      title="Launch band: how a new launch ramps up"
      description="Share of the steady monthly level by months since launch, in the backtest."
      hint="Share of the steady monthly level by months since launch, against launches in the backtest. This is the backtest, not the future forecast."
      footer={limit ? `At the last month shown, ${formatPct(limit.share_inside_band)} of ${formatInt(limit.rows_in_backtest)} backtest launches sat inside the band.` : undefined}
    >
      <EChart option={option} label="Modelled launch ramp with P10 to P90 band against realised launch months" />
    </Panel>
  );
}

interface LaunchProps {
  life: LifecycleJson;
  loose: SeriesRef[];
  first: SeriesFile;
  hLen: number;
  fLen: number;
  forecastStart?: string;
  /** Selected SKUs; empty = all. */
  skuFilter?: string[];
}

const launchesFor = (life: LifecycleJson, skuFilter: string[] = []) => life.upcoming.launches.filter((l) => skuFilter.length === 0 || skuFilter.includes(l.SKU_ID) || skuFilter.includes(l.Replaces_SKU));

/** One card for the planned launches: a segmented control picks the launch, the chart shows the predecessor's history and run-down against the successor's P50. */
function LaunchPairsPanel({ life, loose, first, hLen, fLen, forecastStart, skuFilter }: LaunchProps) {
  const launches = launchesFor(life, skuFilter).filter((l) => loose.some((r) => r.sku === l.Replaces_SKU || r.sku === l.SKU_ID));
  const [pick, setPick] = useState<string | null>(null);
  const l = launches.find((x) => x.SKU_ID === pick) ?? launches[0];
  const months = [...first.hist_months, ...first.fc_months];
  const pad = (n: number): Nums => Array.from({ length: n }, () => null);
  if (!l) {
    return (
      <Panel title="Planned launches" description="Each planned launch replaces an SKU that reaches end of life.">
        <EmptyState inline title="No planned launch matches this selection" hint="Clear the SKU filter, or choose a family with a planned launch." />
      </Panel>
    );
  }
  const pred = loose.filter((r) => r.sku === l.Replaces_SKU);
  const succ = loose.filter((r) => r.sku === l.SKU_ID);
  return (
    <Panel title={`${l.SKU_ID} replaces ${l.Replaces_SKU}`} description="Predecessor history and run-down against the successor's P50." hint="Pick a planned launch with the control above the chart. Each replaces an SKU that reaches end of life.">
      <div className="flex min-w-0 flex-col gap-3">
        {launches.length > 1 ? <Segmented compact label="Planned launch" value={l.SKU_ID} options={launches.map((x) => ({ value: x.SKU_ID, label: x.SKU_ID }))} onChange={setPick} /> : null}
        <TimelineLines
          months={months}
          forecastStart={forecastStart}
          label={`Predecessor ${l.Replaces_SKU} history and run-down against successor ${l.SKU_ID} P50`}
          seamLabel={false}
          lines={[
            { name: `${l.Replaces_SKU} demand`, data: [...sumHist(pred, hLen), ...pad(fLen)], kind: 'history' },
            { name: `${l.Replaces_SKU} P50`, data: [...pad(hLen), ...sumFc(pred, 'p50', fLen)], kind: 'forecast' },
            { name: `${l.SKU_ID} P50`, data: [...pad(hLen), ...sumFc(succ, 'p50', fLen)], kind: 'plain', color: familyColors[succ[0]?.family ?? pred[0]?.family ?? ''] ?? colors.ink, dash: 'solid' },
          ]}
        />
      </div>
    </Panel>
  );
}

function LaunchTablePanel({ life, loose, skuFilter }: { life: LifecycleJson; loose: SeriesRef[]; skuFilter?: string[] }) {
  const detail = useMemo(() => records<{ SKU_ID: string; Region: string; insight: string; analogue: string; backtest_wape_of_method: number; units: number; p90: number }>(life.insight_detail).filter((d) => d.insight === 'launch and analogue quality'), [life]);
  const eolDates = useMemo(() => new Map(records<{ SKU_ID: string; EOL_Date: string | null }>(life.sku_lifecycle).map((s) => [s.SKU_ID, s.EOL_Date])), [life]);
  const launches = launchesFor(life, skuFilter);
  const rows = launches.map((l) => {
    const mine = loose.filter((r) => r.sku === l.SKU_ID);
    const d = detail.filter((x) => x.SKU_ID === l.SKU_ID);
    return {
      sku: l.SKU_ID,
      launch: l.Launch_Date,
      replaces: l.Replaces_SKU,
      predEol: eolDates.get(l.Replaces_SKU) ?? null,
      regions: mine.length,
      p50: sumAll(mine.map((r) => sumAll(r.file.fc.p50[r.i]))),
      p90: sumAll(mine.map((r) => sumAll(r.file.fc.p90[r.i]))),
      method: d[0]?.analogue ?? null,
      wape: d[0]?.backtest_wape_of_method ?? null,
    };
  });
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'sku', header: 'Launch', value: (r) => r.sku },
    { key: 'launch', header: 'Launch month', value: (r) => r.launch, render: (r) => formatMonthLabel(r.launch) },
    { key: 'rep', header: 'Replaces', value: (r) => r.replaces },
    { key: 'eol', header: 'Predecessor end of life', value: (r) => r.predEol, render: (r) => formatMonthLabel(r.predEol) },
    { key: 'reg', header: 'Regions', numeric: true, value: (r) => r.regions, render: (r) => formatInt(r.regions) },
    { key: 'p50', header: 'P50 over the window', numeric: true, value: (r) => r.p50, render: (r) => formatInt(r.p50) },
    { key: 'p90', header: 'Row P90 sum (ceiling)', numeric: true, value: (r) => r.p90, render: (r) => formatInt(r.p90) },
    { key: 'm', header: 'Level method', value: (r) => r.method },
    { key: 'w', header: 'Backtest WAPE of method', numeric: true, value: (r) => r.wape, render: (r) => formatPct(r.wape) },
  ];
  return <DataTable caption="Planned launches and the SKUs they replace" columns={cols} rows={rows} csvName="launch_mapping" rowKey={(r) => r.sku} emptyTitle="No planned launch matches this selection" emptyHint="Clear the SKU filter." />;
}
