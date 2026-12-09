'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { SmallMultiples, needsMultiples } from '@/components/charts/SmallMultiples';
import { EmptyState } from '@/components/EmptyState';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { CardGrid } from '@/components/CardGrid';
import { TablesPanel } from '@/components/TablesPanel';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { config } from '@/config';
import { ROUTES } from '@/lib/links';
import { bandSeries, colors, lineHues, seriesStyle } from '@/lib/chartTheme';
import { useJson, useMonths, type MonthAxis } from '@/lib/data';
import { tableObjects } from '@/lib/dataTypes';
import { formatInt, formatMonthLabel, formatPct } from '@/lib/format';
import { FilterNote, Gate, NoMatch } from './common';
import { SIZE } from './consts';
import { launchPairs, lifecycleSkus, monthsBetween, quantile, valueAtOffset, type LifecycleFile, type LifecycleSku } from './lifecycleData';
import { esc, yearAxisLabel } from './SeriesChart';
import { selectSeries, sum, useSeriesFiles } from './seriesData';
import { allows, isSet } from '@/lib/filters';
import { useHistFilters } from './selection';

const YEAR = config.calendar.monthsPerYear;

interface SkuStats {
  monthly: (number | null)[];
  firstOrder: string | null;
  lastOrder: string | null;
  regions: number;
}

const SECTIONS = [
  { id: 'run-down', label: 'Run-down' },
  { id: 'launches', label: 'Launches and pairs' },
  { id: 'tables', label: 'Tables' },
] as const;

export function LifecycleView() {
  const { filters, reset, hrefFor } = useHistFilters();
  const months = useMonths();
  const life = useJson<LifecycleFile>('lifecycle');
  const series = useSeriesFiles(filters);
  const axis = months.data;

  const stats = useMemo(() => {
    const map = new Map<string, SkuStats>();
    if (!series.files || !axis) return map;
    for (const { file, i } of selectSeries(series.files, filters)) {
      const sku = file.keys.sku[i];
      const cur = map.get(sku) ?? { monthly: new Array<number | null>(axis.historyMonths.length).fill(null), firstOrder: null, lastOrder: null, regions: 0 };
      file.hist.demand[i].forEach((v, j) => {
        if (v != null) cur.monthly[j] = (cur.monthly[j] ?? 0) + v;
      });
      const first = file.keys.profile.first_month[i];
      const last = file.keys.profile.last_month[i];
      if (first && (!cur.firstOrder || first < cur.firstOrder)) cur.firstOrder = first;
      if (last && (!cur.lastOrder || last > cur.lastOrder)) cur.lastOrder = last;
      cur.regions += 1;
      map.set(sku, cur);
    }
    return map;
  }, [series.files, filters, axis]);

  const skus = useMemo(() => {
    if (!life.data) return [];
    const narrowed = isSet(filters, 'region') || isSet(filters, 'channel') || isSet(filters, 'customer');
    return lifecycleSkus(life.data)
      .filter((s) => allows(filters, 'family', s.family))
      .filter((s) => allows(filters, 'sku', s.sku))
      .filter((s) => (narrowed ? stats.has(s.sku) : true));
  }, [life.data, filters, stats]);

  const err = life.error ?? series.error ?? months.error;
  const loading = life.loading || series.loading || months.loading;

  return (
    <PageFrame
      title="Lifecycle: history side"
      insight={<Insight view="lifecycle" />}
      note={<FilterNote>Every filter narrows the series behind these charts and tables.</FilterNote>}
      sections={SECTIONS}
    >
      <Gate loading={loading || !axis || !life.data} error={err} what="lifecycle and series data">
        {!axis || !life.data ? null : skus.length === 0 ? (
          <NoMatch filters={filters} reset={reset} />
        ) : (
          <Body axis={axis} file={life.data} skus={skus} stats={stats} forecastHref={hrefFor(ROUTES.lifecycleForecast)} />
        )}
      </Gate>
    </PageFrame>
  );
}

function Body({ axis, file, skus, stats, forecastHref }: { axis: MonthAxis; file: LifecycleFile; skus: LifecycleSku[]; stats: Map<string, SkuStats>; forecastHref: string }) {
  const hist = axis.historyMonths;
  const eols = useMemo(() => skus.filter((s) => s.eol && s.eol <= axis.historyEnd).sort((a, b) => (a.eol ?? '').localeCompare(b.eol ?? '')), [skus, axis]);
  const launches = useMemo(
    () => skus.filter((s) => s.launch && s.launch >= axis.historyStart && s.launch <= axis.historyEnd).sort((a, b) => (a.launch ?? '').localeCompare(b.launch ?? '')),
    [skus, axis],
  );
  const pairs = useMemo(() => launches.filter((s) => s.replaces), [launches]);
  const plannedLaunch = skus.filter((s) => s.launch && s.launch > axis.historyEnd).length;
  const plannedEol = skus.filter((s) => s.eol && s.eol > axis.historyEnd).length;

  return (
    <>
      <Section id="run-down" title="Run-down" description="How many SKUs launched and ended inside the history, and how orders tapered before the end.">
        <div className={`${kpiGrid} lg:grid-cols-3`}>
          <KpiTile label="Launches in the history" value={formatInt(launches.length)} detail="SKUs first sold after the history began" />
          <KpiTile label="Ended in the history" value={formatInt(eols.length)} detail="SKUs past their end-of-life date" />
          <KpiTile label="Replacement pairs" value={formatInt(pairs.length)} detail="a launch that names a predecessor" />
        </div>
        <EolPanel hist={hist} eols={eols} stats={stats} />
      </Section>

      <Section id="launches" title="Launches and pairs" description="How past launches ramped up, and a launch that took over from another SKU.">
        <CardGrid>
          <RampPanel hist={hist} launches={launches} stats={stats} file={file} />
          <PairsPanel
            hist={hist}
            pairs={pairs}
            all={skus}
            stats={stats}
            footer={
              <>
                {formatInt(plannedLaunch)} planned launches and {formatInt(plannedEol)} announced ends of life look forward: see{' '}
                <Link className="font-semibold text-tint underline-offset-2 hover:underline" href={forecastHref}>
                  Lifecycle: forecast side
                </Link>
                .
              </>
            }
          />
        </CardGrid>
      </Section>

      <Section id="tables" title="Tables" description="Every SKU that ended, every SKU that launched and every replacement pair inside the history.">
        <TablesPanel
          tables={[
            {
              id: 'eol',
              label: 'End of life',
              title: 'End-of-life history',
              description: 'SKUs that reached their end-of-life date inside the history.',
              render: () => <EolTable eols={eols} stats={stats} all={skus} />,
            },
            {
              id: 'launches',
              label: 'Past launches',
              title: 'Past launches',
              description: 'SKUs launched inside the history, with their first order and first-year units.',
              render: () => <LaunchTable launches={launches} stats={stats} hist={hist} />,
            },
            {
              id: 'pairs',
              label: 'Replacement pairs',
              title: 'Replacement pairs and predecessor mapping',
              description: 'A launch that names the SKU it replaces.',
              hint: "The forecast borrows the predecessor's level for the successor, so the hand-over matters.",
              render: () => <PairsTable hist={hist} pairs={pairs} all={skus} stats={stats} file={file} />,
            },
          ]}
        />
      </Section>
    </>
  );
}

function EolPanel({ hist, eols, stats }: { hist: string[]; eols: LifecycleSku[]; stats: Map<string, SkuStats> }) {
  const offsets = useMemo(() => Array.from({ length: SIZE.eolBefore + SIZE.eolAfter + 1 }, (_, i) => i - SIZE.eolBefore), []);
  const items = useMemo(
    () =>
      eols
        .filter((s) => stats.has(s.sku))
        .map((s, i) => ({
          sku: s.sku,
          color: lineHues[i % lineHues.length],
          data: offsets.map((o) => valueAtOffset(hist, stats.get(s.sku)?.monthly ?? [], s.eol as string, o)),
        })),
    [eols, stats, hist, offsets],
  );
  /** One line per ended SKU, on a shared category axis; the end-of-life month is the vertical line at 0. */
  const build = (list: typeof items, shared: boolean): EChartsOption => {
    const top = Math.max(0, ...items.flatMap((l) => l.data.map((v) => v ?? 0)));
    const lines = list.map((l, i) => ({
      ...seriesStyle.history,
      type: 'line' as const,
      name: l.sku,
      data: l.data,
      lineStyle: { color: l.color, width: 2 },
      itemStyle: { color: l.color },
      ...(i === 0 ? { markLine: { silent: true, symbol: 'none', lineStyle: { color: colors.ink2, type: 'solid', width: 1 }, label: { show: false }, data: [{ xAxis: String(0) }] } } : {}),
    }));
    return {
      tooltip: { trigger: 'axis', confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
      xAxis: {
        type: 'category',
        data: offsets.map(String),
        boundaryGap: false,
        axisLabel: { interval: 0, hideOverlap: true, formatter: (v: string) => (Number(v) === 0 ? 'EOL' : Number(v) % YEAR === 0 ? `${Number(v) / YEAR} yr` : '') },
      },
      yAxis: { type: 'value', min: 0, ...(shared ? { max: top } : {}), axisLabel: { formatter: (v: number) => formatInt(v) } },
      series: lines,
    } as EChartsOption;
  };
  const many = needsMultiples(items.length);
  return (
    <Panel
      variant="primary"
      title="Run-down around end of life"
      description="Monthly demand per ended SKU, lined up on its end-of-life month (EOL)."
      hint="All regions. Left of EOL is before the end-of-life month; right is after. Orders taper before the end-of-life date and should stop at it. Lines are coloured by product family; with more than four SKUs each gets its own small chart on a shared scale."
    >
      {items.length === 0 ? (
        <EmptyState className="min-h-40" title="No ended SKUs in this selection" hint="Broaden the family or region filter." />
      ) : many ? (
        <SmallMultiples items={items} name={(l) => l.sku} color={(l) => l.color} option={(l) => build([l], true)} label={(l) => `Monthly demand of ${l.sku} relative to its end-of-life month`} />
      ) : (
        <EChart option={build(items, false)} label="Monthly demand of each ended SKU relative to its end-of-life month" size="secondary" />
      )}
    </Panel>
  );
}

function RampPanel({ hist, launches, stats, file }: { hist: string[]; launches: LifecycleSku[]; stats: Map<string, SkuStats>; file: LifecycleFile }) {
  const ages = useMemo(() => tableObjects<{ age_months: number }>(file.launch_curve).map((r) => r.age_months), [file.launch_curve]);
  const ramp = useMemo(() => {
    const rows = launches
      .filter((s) => stats.has(s.sku) && hist.includes(s.launch as string))
      .map((s) => ages.map((a) => valueAtOffset(hist, stats.get(s.sku)?.monthly ?? [], s.launch as string, a)))
      .filter((r) => r.every((v) => v != null));
    const cols = ages.map((_, j) => rows.map((r) => r[j] as number).sort((a, b) => a - b));
    return {
      n: rows.length,
      p10: cols.map((c) => quantile(c, SIZE.qLow) ?? 0),
      p50: cols.map((c) => quantile(c, SIZE.qMid) ?? 0),
      p90: cols.map((c) => quantile(c, SIZE.qHigh) ?? 0),
    };
  }, [launches, stats, hist, ages]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { data: ['Median launch', 'P10 to P90 across launches'] },
        tooltip: { trigger: 'axis', confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'category', data: ages.map(String), boundaryGap: false },
        yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
        series: [
          ...bandSeries('P10 to P90 across launches', ramp.p10, ramp.p90),
          { ...seriesStyle.history, type: 'line', name: 'Median launch', data: ramp.p50 },
        ],
      }) as EChartsOption,
    [ramp, ages],
  );
  return (
    <Panel
      title="How past launches ramped up"
      description={`Median and P10 to P90 spread across ${formatInt(ramp.n)} launches with a full window.`}
      hint="Monthly units per SKU, all regions, by months since launch (0 is the launch month)."
    >
      {ramp.n ? (
        <EChart option={option} label="Median monthly units by months since launch with a P10 to P90 spread" />
      ) : (
        <EmptyState className="min-h-40" title="No launch has a full window here" hint="Broaden the filters: a launch needs the whole ramp inside the history." />
      )}
    </Panel>
  );
}

function PairsPanel({ hist, pairs, all, stats, footer }: { hist: string[]; pairs: LifecycleSku[]; all: LifecycleSku[]; stats: Map<string, SkuStats>; footer?: React.ReactNode }) {
  const [pick, setPick] = useState<string | null>(null);
  const chosen = pairs.find((p) => p.sku === pick) ?? pairs[0];
  const pred = chosen ? all.find((s) => s.sku === chosen.replaces) : undefined;

  const option = useMemo<EChartsOption>(() => {
    if (!chosen || !pred) return { series: [] };
    const preM = stats.get(pred.sku)?.monthly ?? [];
    const sucM = stats.get(chosen.sku)?.monthly ?? [];
    /*
     * The two hand-over markers sit only a few months apart, so their labels never share a row: the earlier marker's label is at the top,
     * the later one's is one step lower, each beside its own line (on the left of a marker in the right part of the plot), on a solid
     * ground so a line behind a label does not strike through it.
     */
    const found = [
      { at: chosen.launch, text: 'Successor launch', color: colors.good },
      ...(pred.eol ? [{ at: pred.eol, text: 'Predecessor ends', color: colors.risk }] : []),
    ]
      .filter((m): m is { at: string; text: string; color: string } => Boolean(m.at))
      .sort((a, b) => a.at.localeCompare(b.at));
    const markers = found.map((m, i) => {
      const left = hist.indexOf(m.at) > (hist.length - 1) * SIZE.markLabelFlip;
      return {
        at: m.at,
        color: m.color,
        label: {
          formatter: m.text,
          color: colors.ink2,
          position: 'insideEndTop',
          rotate: 0,
          align: left ? 'right' : 'left',
          backgroundColor: colors.surface,
          padding: [2, SIZE.markLabelGap],
          offset: [left ? -SIZE.markLabelGap : SIZE.markLabelGap, i * SIZE.markLabelStagger],
        },
      };
    });
    return {
      legend: { data: [pred.sku, chosen.sku] },
      tooltip: { trigger: 'axis', confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
      xAxis: { type: 'category', data: hist, boundaryGap: false, axisLabel: { interval: 0, formatter: yearAxisLabel, hideOverlap: true } },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
      series: [
        { ...seriesStyle.history, type: 'line', name: pred.sku, data: preM, lineStyle: { ...seriesStyle.history.lineStyle, color: colors.ink2 }, itemStyle: { color: colors.ink2 } },
        {
          ...seriesStyle.history,
          type: 'line',
          name: chosen.sku,
          data: sucM,
          markLine: {
            silent: true,
            symbol: 'none',
            data: markers.map((m) => ({ xAxis: m.at, label: m.label, lineStyle: { color: m.color, type: 'solid' } })),
          },
        },
      ],
    } as EChartsOption;
  }, [chosen, pred, stats, hist]);

  return (
    <Panel
      title="A launch that replaced another SKU"
      footer={footer}
      description={chosen ? `${esc(chosen.sku)} (all regions) against its predecessor ${esc(pred?.sku ?? '')}.` : 'A launch that names the SKU it replaces.'}
      legend={
        pairs.length > 1 ? (
          <label className="flex w-full min-w-0 items-center gap-2 text-callout text-ink-2">
            <span className="shrink-0">Pair</span>
            <select
              value={chosen?.sku ?? ''}
              onChange={(e) => setPick(e.target.value)}
              className="min-h-10 min-w-0 flex-1 rounded-control bg-control px-2 text-callout text-ink ring-1 ring-inset ring-rule-strong max-lg:min-h-11"
            >
              {pairs.map((p) => (
                <option key={p.sku} value={p.sku}>
                  {p.sku} replaces {p.replaces}
                </option>
              ))}
            </select>
          </label>
        ) : undefined
      }
    >
      {pairs.length === 0 ? (
        <EmptyState className="min-h-40" title="No replacement pair in this selection" hint="Clear the family or SKU filter: pairs sit in a few product families." />
      ) : (
        <EChart option={option} label={`Monthly demand of ${pred?.sku ?? 'the predecessor'} and ${chosen?.sku ?? 'the successor'} with the hand-over marked`} />
      )}
    </Panel>
  );
}

function PairsTable({ hist, pairs, all, stats, file }: { hist: string[]; pairs: LifecycleSku[]; all: LifecycleSku[]; stats: Map<string, SkuStats>; file: LifecycleFile }) {
  const errors = useMemo(() => launchPairs(file), [file]);
  const rows = useMemo(
    () =>
      pairs.map((p) => {
        const pre = all.find((s) => s.sku === p.replaces);
        const preSeries = stats.get(p.replaces as string);
        const sucSeries = stats.get(p.sku);
        const preFinal = preSeries && pre?.eol ? sum(Array.from({ length: YEAR }, (_, k) => valueAtOffset(hist, preSeries.monthly, pre.eol as string, -k))) : null;
        const sucFirst = sucSeries && p.launch ? sum(Array.from({ length: YEAR }, (_, k) => valueAtOffset(hist, sucSeries.monthly, p.launch as string, k))) : null;
        const err = errors.find((e) => e.sku === p.sku && e.level === 'blend');
        return {
          sku: p.sku,
          family: p.family,
          predecessor: p.replaces as string,
          preEol: pre?.eol ?? null,
          launch: p.launch,
          gap: pre?.eol && p.launch ? monthsBetween(p.launch, pre.eol) : null,
          preFinal,
          sucFirst,
          wape: err?.wape ?? null,
        };
      }),
    [pairs, all, stats, hist, errors],
  );
  const columns: Column<(typeof rows)[number]>[] = [
    { key: 'sku', header: 'Successor', value: (r) => r.sku },
    { key: 'family', header: 'Family', value: (r) => r.family },
    { key: 'pre', header: 'Replaces', value: (r) => r.predecessor },
    { key: 'preEol', header: 'Predecessor ended', value: (r) => r.preEol, render: (r) => (r.preEol ? formatMonthLabel(r.preEol) : '-') },
    { key: 'launch', header: 'Successor launched', value: (r) => r.launch, render: (r) => (r.launch ? formatMonthLabel(r.launch) : '-') },
    { key: 'gap', header: 'Overlap (months both sold)', value: (r) => r.gap, render: (r) => (r.gap == null ? '-' : formatInt(r.gap)), numeric: true },
    { key: 'preFinal', header: 'Predecessor, last year of demand', value: (r) => r.preFinal, render: (r) => formatInt(r.preFinal), numeric: true },
    { key: 'sucFirst', header: 'Successor, first year of demand', value: (r) => r.sucFirst, render: (r) => formatInt(r.sucFirst), numeric: true },
    { key: 'wape', header: 'Backtest error borrowing from predecessor', value: (r) => r.wape, render: (r) => formatPct(r.wape), numeric: true },
  ];
  return <DataTable caption="Replacement pairs" columns={columns} rows={rows} csvName="lifecycle-replacement-pairs" rowKey={(r) => r.sku} emptyTitle="No replacement pair in this selection" emptyHint="Clear the family or SKU filter: pairs sit in a few product families." />;
}

function EolTable({ eols, stats, all }: { eols: LifecycleSku[]; stats: Map<string, SkuStats>; all: LifecycleSku[] }) {
  const rows = useMemo(
    () =>
      eols.map((s) => {
        const st = stats.get(s.sku);
        const succ = all.find((x) => x.replaces === s.sku);
        return { ...s, last: st?.lastOrder ?? null, regions: st?.regions ?? null, successor: succ?.sku ?? null, status: s.status };
      }),
    [eols, stats, all],
  );
  const columns: Column<(typeof rows)[number]>[] = [
    { key: 'sku', header: 'SKU', value: (r) => r.sku },
    { key: 'family', header: 'Family', value: (r) => r.family },
    { key: 'desc', header: 'Description', value: (r) => r.description },
    { key: 'eol', header: 'End of life', value: (r) => r.eol, render: (r) => (r.eol ? formatMonthLabel(r.eol) : '-') },
    { key: 'last', header: 'Last order', value: (r) => r.last, render: (r) => (r.last ? formatMonthLabel(r.last) : '-') },
    { key: 'regions', header: 'Series', value: (r) => r.regions, render: (r) => formatInt(r.regions), numeric: true },
    { key: 'successor', header: 'Replaced by', value: (r) => r.successor },
    { key: 'status', header: 'Status in master', value: (r) => r.status },
  ];
  return <DataTable caption="SKUs that ended inside the history" columns={columns} rows={rows} csvName="lifecycle-eol-history" rowKey={(r) => r.sku} emptyTitle="No ended SKUs in this selection" emptyHint="Broaden the family filter." />;
}

function LaunchTable({ launches, stats, hist }: { launches: LifecycleSku[]; stats: Map<string, SkuStats>; hist: string[] }) {
  const rows = useMemo(
    () =>
      launches.map((s) => {
        const st = stats.get(s.sku);
        const first = st ? sum(Array.from({ length: YEAR }, (_, k) => valueAtOffset(hist, st.monthly, s.launch as string, k))) : null;
        return { ...s, firstOrder: st?.firstOrder ?? null, firstYear: first };
      }),
    [launches, stats, hist],
  );
  const columns: Column<(typeof rows)[number]>[] = [
    { key: 'sku', header: 'SKU', value: (r) => r.sku },
    { key: 'family', header: 'Family', value: (r) => r.family },
    { key: 'desc', header: 'Description', value: (r) => r.description },
    { key: 'pt', header: 'Powertrain', value: (r) => r.powertrain },
    { key: 'launch', header: 'Launch date', value: (r) => r.launch, render: (r) => (r.launch ? formatMonthLabel(r.launch) : '-') },
    { key: 'first', header: 'First order', value: (r) => r.firstOrder, render: (r) => (r.firstOrder ? formatMonthLabel(r.firstOrder) : '-') },
    { key: 'fy', header: 'First-year units', value: (r) => r.firstYear, render: (r) => formatInt(r.firstYear), numeric: true },
    { key: 'rep', header: 'Replaces', value: (r) => r.replaces },
  ];
  return <DataTable caption="SKUs launched inside the history" columns={columns} rows={rows} csvName="lifecycle-past-launches" rowKey={(r) => r.sku} emptyTitle="No launches in this selection" emptyHint="Broaden the family filter." />;
}
