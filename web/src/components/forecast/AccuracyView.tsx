'use client';

import { useMemo, useState } from 'react';
import { CardGrid } from '@/components/CardGrid';
import { FilterNote } from '@/components/FilterNote';
import { TablesPanel } from '@/components/TablesPanel';
import { PageFrame, Section } from '@/components/PageFrame';
import { Reveal } from '@/components/Reveal';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { config } from '@/config';
import { chartBox, chartVars, colors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { GLOSSARY } from '@/lib/glossary';
import { formatInt, formatMonthLabel, formatPct, formatSignedPct } from '@/lib/format';
import { isSet, valuesOf, type FilterKey, type FilterState } from '@/lib/filters';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { Segmented } from '@/components/ui/segmented';
import { BarCompare } from './BarCompare';
import { TimelineLines } from './TimelineLines';
import { BiasCell, BiasLegend, Caption } from './cells';
import { records, sumAll, type Table } from './data';
import { useSelection } from './selection';

interface AccuracyJson {
  scope: { scope: string; model: string; row_wape: number; bias: number; wape_month_total: number; interval_coverage_80_all_origins: number };
  segments: Table;
  interval_width: Table;
  scorecard: Table;
  series_vs_snaive: Table;
}
interface LifecycleJson {
  launch_headline: Table;
  launch_pairs: Table;
}
interface Seg {
  dimension: string;
  segment: string;
  subset: string;
  rows: number;
  units: number;
  wape_final: number;
  bias_final: number;
  wape_snaive: number;
  bias_snaive: number;
  wape_gain_vs_snaive: number;
}
interface Width {
  dimension: string;
  segment: string;
  model: string;
  rows: number;
  units_weighted_width: number;
  median_rel_width: number;
  coverage_80: number;
  below_p10: number;
  above_p90: number;
}

const DIMS = [
  { value: 'Family_Code', label: 'Family', filter: 'family' as FilterKey },
  { value: 'Region', label: 'Region', filter: 'region' as FilterKey },
  { value: 'Sales_Channel', label: 'Channel', filter: 'channel' as FilterKey },
  { value: 'h_bucket', label: 'Horizon', filter: null },
  { value: 'Customer_Name', label: 'Customer', filter: 'customer' as FilterKey },
  { value: 'Powertrain_Application', label: 'Powertrain', filter: null },
];

const COVERAGE_KEY = 'coverage_80';
const nominalCoverage = Number(/\d+/.exec(COVERAGE_KEY)?.[0]) / config.format.percentScale;
const FINAL_WIDTH_MODEL = 'final (calibrated)';
const NAIVE_WIDTH_MODEL = 'naive: seasonal naive x LOO ratio quantiles';

const SECTIONS = [
  { id: 'forecast', label: 'Forecast' },
  { id: 'backtest', label: 'Backtest' },
  { id: 'launches', label: 'Launches' },
  { id: 'tables', label: 'Tables' },
] as const;

export function AccuracyView() {
  const sel = useSelection();
  const acc = useJson<AccuracyJson>('accuracy');
  const life = useJson<LifecycleJson>('lifecycle');
  const [dim, setDim] = useState('Family_Code');
  const [subset, setSubset] = useState('all origins');

  const fc = sel.manifest;
  const t = sel.timeline;

  return (
    <PageFrame
      title="Forecast and accuracy"
      context={{ monthsCovered: sel.monthsCovered, seriesCount: sel.seriesCount, rows: sel.rows, reliable: sel.reliable }}
      insight={<Insights view="forecast_accuracy" reliable={sel.reliable} />}
      sections={SECTIONS}
    >
      <div className="flex flex-col gap-6">
        <Section id="forecast" title="Future forecast" description="Where demand is heading, and how far the model can be trusted.">
        <Loadable state={acc} what="accuracy figures" shape="kpis">
          {(a) => <Kpis a={a} filtered={Object.values(sel.filters).some((v) => v.length > 0)} />}
        </Loadable>

        <Panel
          variant="primary"
          title={fc ? `Future forecast: ${formatMonthLabel(fc.forecast_start)} to ${formatMonthLabel(fc.forecast_end)}` : 'Future forecast'}
          description={`History and the forecast for ${t?.label ?? 'the selection'}: the future, not a backtest.`}
          hint={
            <>
              <p>{GLOSSARY.find((g) => g.term.startsWith('P10'))?.definition} Totals and groups use their own range; a P90 never adds up across rows.</p>
              <p>The P50 total here is the sum of unrounded monthly P50 (monthly files). Today sums rounded point forecasts (landing.json) and the demand explorer sums series files to one decimal, so the totals, and next month, differ slightly: rounding each series month adds up across thousands of series.</p>
            </>
          }
          footer={
            t
              ? `${
                  t.band === 'group'
                    ? 'The band is the interval of this group itself, not a sum of row intervals.'
                    : t.band === 'series'
                      ? 'The band is the interval of this single series.'
                      : 'No band for this selection: row quantiles do not add up. Pick a total, family, region, channel, customer, family and region, or a single series to see one.'
                } P50 over the window: ${formatInt(sumAll(t.p50))} units.`
              : undefined
          }
        >
          <Reveal ready={!sel.loading} placeholder={<div style={chartVars('hero')}><LoadingState what="the forecast" shape="chart" className={chartBox} /></div>}>
            {!t ? (
              <EmptyState className="min-h-40" title="No series match these filters" hint="Broaden the selection: clear the SKU or customer first, or reset all filters." />
            ) : (
              <>
                <TimelineLines
                  months={t.months}
                  forecastStart={fc?.forecast_start}
                  label={`Demand history and P50 forecast with P10 to P90 band for ${t.label}`}
                  band={t.band === 'none' ? null : { name: 'P10 to P90', p10: t.p10, p90: t.p90 }}
                  lines={[
                    { name: 'Recorded shipments', data: t.shipped, kind: 'shipments' },
                    { name: 'Reconstructed demand', data: t.demand, kind: 'history' },
                    { name: 'P50 forecast', data: t.p50, kind: 'forecast' },
                  ]}
                  size="hero"
                />
              </>
            )}
          </Reveal>
        </Panel>
        </Section>

        <Loadable state={acc} what="backtest accuracy" shape="chart">
          {(a) => (
            <BacktestPanels
              life={life.data}
              a={a}
              dim={dim}
              setDim={setDim}
              subset={subset}
              setSubset={setSubset}
              filters={sel.filters}
              skuSelected={isSet(sel.filters, 'sku')}
            />
          )}
        </Loadable>

      </div>
    </PageFrame>
  );
}

/** The scope line on every tile while a filter is set: these four figures are portfolio backtest figures and ignore the filters. */
const PORTFOLIO_TAG = 'Portfolio, filter not applied';

function Kpis({ a, filtered }: { a: AccuracyJson; filtered: boolean }) {
  const segs = records<Seg>(a.segments);
  const all = segs.find((s) => s.dimension === 'all' && s.subset === 'all origins');
  const cards = records<Record<string, number | string>>(a.scorecard);
  const naive = cards.find((c) => c.candidate === 'seasonal naive');
  const tag = filtered ? PORTFOLIO_TAG : undefined;
  return (
    <div className={`${kpiGrid} lg:grid-cols-4`}>
      <KpiTile label="Row WAPE (SKU-region-month), final model" value={formatPct(a.scope.row_wape)} detail={all ? `Level: row (SKU-region-month). Seasonal naive: ${formatPct(all.wape_snaive)}` : undefined} tone="good" tag={tag} />
      <KpiTile label="Row bias (SKU-region-month), final model" value={formatSignedPct(a.scope.bias)} detail={all ? `Level: row (SKU-region-month). Seasonal naive: ${formatSignedPct(all.bias_snaive)}` : undefined} tag={tag} />
      <KpiTile label="Company total by month (WAPE)" value={formatPct(a.scope.wape_month_total)} detail={naive ? `Level: company total by month. Seasonal naive: ${formatPct(naive.wape_month_total as number)}` : undefined} tag={tag} />
      <KpiTile label="Row range coverage (P10 to P90)" value={formatPct(a.scope.interval_coverage_80_all_origins)} detail={`Level: row (SKU-region-month). Nominal: ${formatPct(nominalCoverage)}`} tag={tag} />
    </div>
  );
}

function BacktestPanels({
  life,
  a,
  dim,
  setDim,
  subset,
  setSubset,
  filters,
  skuSelected,
}: {
  /** Launch backtest: its charts follow the backtest charts and its table joins the reference tables at the foot. */
  life: LifecycleJson | null;
  a: AccuracyJson;
  dim: string;
  setDim: (v: string) => void;
  subset: string;
  setSubset: (v: string) => void;
  filters: FilterState;
  skuSelected: boolean;
}) {
  const segs = useMemo(() => records<Seg>(a.segments), [a]);
  const widths = useMemo(() => records<Width>(a.interval_width), [a]);
  const subsets = useMemo(() => Array.from(new Set(segs.map((s) => s.subset))), [segs]);
  const dimInfo = DIMS.find((d) => d.value === dim) ?? DIMS[0];
  const rows = segs.filter((s) => s.dimension === dim && s.subset === subset);
  // every selected value of this dimension's filter is highlighted (one value: exactly as before)
  const selected = dimInfo.filter ? valuesOf(filters, dimInfo.filter) : [];
  const cats = rows.map((r) => r.segment);
  const horizontal = dim === 'Customer_Name';
  // a bar list shows at most eight bars: the customers with the most units; the tables below list every segment
  const shown = horizontal ? [...rows].sort((x, y) => y.units - x.units).slice(0, config.chart.barsMax) : rows;
  const shownCats = shown.map((r) => r.segment);
  const limit = Math.max(...rows.flatMap((r) => [Math.abs(r.bias_final), Math.abs(r.bias_snaive)]), 0);
  const cover = cats.map((c) => ({
    seg: c,
    final: widths.find((w) => w.dimension === dim && w.segment === c && w.model === FINAL_WIDTH_MODEL),
    naive: widths.find((w) => w.dimension === dim && w.segment === c && w.model === NAIVE_WIDTH_MODEL),
  }));
  const worse = records<{ group: string; share_worse_unweighted: number; series: number }>(a.series_vs_snaive)[0];

  const segCols: Column<Seg>[] = [
    {
      key: 'segment',
      header: dimInfo.label,
      value: (r) => r.segment,
      render: (r) => (
        <span className={selected.includes(r.segment) ? 'font-semibold text-ink' : undefined}>
          {r.segment}
          {selected.includes(r.segment) ? ' (selected)' : ''}
        </span>
      ),
    },
    { key: 'rows', header: 'Rows', numeric: true, value: (r) => r.rows, render: (r) => formatInt(r.rows) },
    { key: 'wf', header: 'WAPE, final', numeric: true, value: (r) => r.wape_final, render: (r) => formatPct(r.wape_final) },
    { key: 'ws', header: 'WAPE, seasonal naive', numeric: true, value: (r) => r.wape_snaive, render: (r) => formatPct(r.wape_snaive) },
    { key: 'gain', header: 'Gain over naive', numeric: true, value: (r) => r.wape_gain_vs_snaive, render: (r) => formatPct(r.wape_gain_vs_snaive) },
    { key: 'bf', header: 'Bias, final', numeric: true, value: (r) => r.bias_final, render: (r) => <BiasCell value={r.bias_final} limit={limit} /> },
    { key: 'bs', header: 'Bias, seasonal naive', numeric: true, value: (r) => r.bias_snaive, render: (r) => <BiasCell value={r.bias_snaive} limit={limit} /> },
  ];
  const covCols: Column<(typeof cover)[number]>[] = [
    { key: 'seg', header: dimInfo.label, value: (r) => r.seg },
    { key: 'cf', header: 'Coverage, final', numeric: true, value: (r) => r.final?.coverage_80, render: (r) => formatPct(r.final?.coverage_80) },
    { key: 'cn', header: 'Coverage, naive', numeric: true, value: (r) => r.naive?.coverage_80, render: (r) => formatPct(r.naive?.coverage_80) },
    { key: 'wf', header: 'Width, final', numeric: true, value: (r) => r.final?.units_weighted_width, render: (r) => formatPct(r.final?.units_weighted_width) },
    { key: 'wn', header: 'Width, naive', numeric: true, value: (r) => r.naive?.units_weighted_width, render: (r) => formatPct(r.naive?.units_weighted_width) },
    { key: 'lo', header: 'Actual below P10', numeric: true, value: (r) => r.final?.below_p10, render: (r) => formatPct(r.final?.below_p10) },
    { key: 'hi', header: 'Actual above P90', numeric: true, value: (r) => r.final?.above_p90, render: (r) => formatPct(r.final?.above_p90) },
  ];

  return (
    <>
      <Section
        id="backtest"
        title="Backtest: past forecasts scored against what happened"
        description={`${a.scope.scope}. Final ensemble next to a seasonal naive forecast that repeats last year.`}
        actions={
          <>
            <Segmented compact label="Break down by" value={dim} options={DIMS.map((d) => ({ value: d.value, label: d.label }))} onChange={setDim} />
            <Segmented label="Origins" value={subset} options={subsets.map((s) => ({ value: s, label: s.charAt(0).toUpperCase() + s.slice(1) }))} onChange={setSubset} compact />
          </>
        }
      >
        {skuSelected ? <FilterNote>Backtests are kept by family, region, channel, customer and horizon, not by SKU.</FilterNote> : null}
        {rows.length === 0 ? (
          <EmptyState title="No backtest rows for this breakdown" hint="Choose another breakdown or the other origins." />
        ) : (
          <CardGrid>
            <Panel title="Error (WAPE): lower is better" description="Row level (SKU-region-month): final model next to the seasonal naive forecast.">
              <BarCompare
                categories={shownCats}
                highlight={selected}
                horizontal={horizontal}
                format={(v) => formatPct(v)}
                label={`Backtest WAPE by ${dimInfo.label}, final model next to seasonal naive`}
                series={[
                  { name: 'Final model', data: shown.map((r) => r.wape_final), color: colors.forecast },
                  { name: 'Seasonal naive', data: shown.map((r) => r.wape_snaive), color: colors.ink3 },
                ]}
              />
            </Panel>
            <Panel title="Range coverage: share of actuals inside P10 to P90" description="Row level (SKU-region-month). The nominal level is the dashed line.">
              <BarCompare
                categories={shownCats}
                highlight={selected}
                horizontal={horizontal}
                format={(v) => formatPct(v)}
                reference={{ value: nominalCoverage, label: `Nominal ${formatPct(nominalCoverage)}` }}
                label={`Interval coverage by ${dimInfo.label}`}
                series={[
                  { name: 'Final model', data: shownCats.map((c) => cover.find((x) => x.seg === c)?.final?.coverage_80 ?? null), color: colors.forecast },
                  { name: 'Seasonal naive range', data: shownCats.map((c) => cover.find((x) => x.seg === c)?.naive?.coverage_80 ?? null), color: colors.ink3 },
                ]}
              />
            </Panel>
          </CardGrid>
        )}
      </Section>
      {life ? <LaunchCharts l={life} overall={a} /> : null}
      <Section id="tables" title="Tables" description="Every segment behind the charts, to sort, search and download.">
        <TablesPanel
          tables={[
            {
              id: 'accuracy',
              label: 'Accuracy',
              title: `Accuracy by ${dimInfo.label}`,
              description: 'Error, bias and the naive comparison for each segment.',
              render: () => (
                <div className="flex flex-col gap-3">
                  <BiasLegend />
                  <DataTable caption={`Backtest accuracy by ${dimInfo.label}`} columns={segCols} rows={rows} csvName={`backtest_by_${dim}`} rowKey={(r) => r.segment} />
                </div>
              ),
            },
            {
              id: 'interval',
              label: 'Interval width',
              title: `Interval width and coverage by ${dimInfo.label}`,
              description: 'A narrower range with the same coverage is better.',
              hint: 'Width is P90 minus P10 as a share of P50, weighted by units.',
              render: () => (
                <>
                  <DataTable caption={`Interval coverage and width by ${dimInfo.label}`} columns={covCols} rows={cover} csvName={`interval_by_${dim}`} rowKey={(r) => r.seg} />
                  {worse ? (
                    <div className="mt-3">
                      <Caption>
                        {formatPct(worse.share_worse_unweighted)} of {formatInt(worse.series)} series scored worse than seasonal naive.
                      </Caption>
                    </div>
                  ) : null}
                </>
              ),
            },
            ...(life
              ? [
                  {
                    id: 'launch',
                    label: 'Launch pairs',
                    title: 'Launch backtest by replacement pair',
                    description: 'Error of each level method and the bias of the blend, per launch.',
                    render: () => <LaunchTable l={life} />,
                  },
                ]
              : []),
          ]}
        />
      </Section>
    </>
  );
}

function useLaunch(l: LifecycleJson) {
  const heads = records<{ headline: string; rows: number; series_or_pairs: number; wape_recomputed: number; bias_recomputed: number }>(l.launch_headline);
  const pairs = records<{ SKU_ID: string; Replaces_SKU: string; level: string; rows: number; regions: number; wape: number; bias: number }>(l.launch_pairs);
  const skus = Array.from(new Set(pairs.map((p) => p.SKU_ID)));
  const levels = Array.from(new Set(pairs.map((p) => p.level)));
  const byPair = skus.map((sku) => {
    const mine = pairs.filter((p) => p.SKU_ID === sku);
    const blend = mine.find((p) => p.level === 'blend');
    return { sku, replaces: mine[0]?.Replaces_SKU, rows: mine[0]?.rows, regions: mine[0]?.regions, mine, blend };
  });
  return { heads, pairs, levels, byPair };
}
const levelName = (lv: string) => lv.replace(/_/g, ' ');

function LaunchCharts({ l, overall }: { l: LifecycleJson; overall: AccuracyJson | null }) {
  const { heads, levels, byPair } = useLaunch(l);
  /** Reference level: recorded blue; the predecessor's level: grey (the comparison); the blend: forecast green (the model). Anything else: scenario orange. */
  const levelColor = (lv: string) => (lv === 'blend' ? colors.forecast : lv === 'reference_level' ? colors.history : lv === 'predecessor_level' ? colors.ink3 : colors.scenario);
  const overallRow = records<Seg>(overall?.segments).find((s) => s.dimension === 'all' && s.subset === 'all origins');
  return (
    <Section
      id="launches"
      title="Launches are the weakest area"
      description="New launches with little or no history are scored on their own backtest, without a naive comparison."
    >
      <CardGrid>
        <Panel title="Error (WAPE) by group" description="Row level (SKU-region-month). The highest error is in red.">
          <BarCompare
            categories={[...(overallRow ? ['All rows, final model'] : []), ...heads.map((h) => h.headline)]}
            horizontal
            format={(v) => formatPct(v)}
            label="Backtest WAPE for launches against the whole portfolio"
            worst="max"
            series={[{ name: 'WAPE', data: [...(overallRow ? [overallRow.wape_final] : []), ...heads.map((h) => h.wape_recomputed)], color: colors.history }]}
          />
        </Panel>
        <Panel title="Per replacement pair, by level method">
          <BarCompare
            categories={byPair.map((p) => `${p.sku} replaces ${p.replaces}`)}
            horizontal
            format={(v) => formatPct(v)}
            label="Backtest WAPE for each replacement pair and method"
            series={levels.map((lv) => ({
              name: levelName(lv),
              data: byPair.map((p) => p.mine.find((m) => m.level === lv)?.wape ?? null),
              color: levelColor(lv),
            }))}
          />
        </Panel>
      </CardGrid>
    </Section>
  );
}

function LaunchTable({ l }: { l: LifecycleJson }) {
  const { pairs, levels, byPair } = useLaunch(l);
  const limit = Math.max(...pairs.map((p) => Math.abs(p.bias)), 0);
  const cols: Column<(typeof byPair)[number]>[] = [
    { key: 'sku', header: 'Launch', value: (r) => r.sku },
    { key: 'rep', header: 'Replaces', value: (r) => r.replaces },
    { key: 'reg', header: 'Regions', numeric: true, value: (r) => r.regions, render: (r) => formatInt(r.regions) },
    { key: 'rows', header: 'Rows', numeric: true, value: (r) => r.rows, render: (r) => formatInt(r.rows) },
    ...levels.map((lv) => ({
      key: `w-${lv}`,
      header: `WAPE, ${levelName(lv)}`,
      numeric: true,
      value: (r: (typeof byPair)[number]) => r.mine.find((p) => p.level === lv)?.wape,
      render: (r: (typeof byPair)[number]) => formatPct(r.mine.find((p) => p.level === lv)?.wape),
    })),
    { key: 'bias', header: 'Bias, blend', numeric: true, value: (r) => r.blend?.bias, render: (r) => <BiasCell value={r.blend?.bias} limit={limit} /> },
  ];
  return <DataTable caption="Launch backtest by replacement pair" columns={cols} rows={byPair} csvName="launch_pairs" rowKey={(r) => r.sku} />;
}
