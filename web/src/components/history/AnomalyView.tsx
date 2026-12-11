'use client';

import { useMemo, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { EmptyState } from '@/components/EmptyState';
import { TablesPanel } from '@/components/TablesPanel';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { InsetList, ListItem } from '@/components/ui/list';
import { config } from '@/config';
import { colors } from '@/lib/chartTheme';
import { useForecastStart, useJson, useMonths } from '@/lib/data';
import { formatChangeNote, formatInt, formatMonthLabel, formatPct } from '@/lib/format';
import { Segmented } from '@/components/ui/segmented';
import { FilterNote, Gate, NoMatch } from './common';
import { EFFECT_LABEL, EFFECT_SHORT, EFFECT_SYMBOL, SIZE } from './consts';
import { typeColor, useAnomalyRows } from './anomalyData';
import { SeriesChart, esc, type Marker } from './SeriesChart';
import { aggregate, selectSeries, useSeriesFiles } from './seriesData';
import { allows, isSet, valuesOf } from '@/lib/filters';
import { useHistFilters } from './selection';
import { Top30Chart, type Top30Basis, type Top30Row } from './Top30Chart';
import type { Anomaly } from './types';

type Kind = 'all' | 'error' | 'event';

interface TopFile {
  by_type: { columns: string[]; rows: (string | number | null)[][] };
  effect_on_counts: Record<string, number>;
  ranking: Record<string, unknown>;
  top: { columns: string[]; rows: (string | number | boolean | null)[][] };
  top30: { columns: string[]; rows: (string | number | boolean | null)[][] };
  top30_basis: Top30Basis;
}

interface TopRow {
  kind: string;
  type: string;
  id: string;
  date: string | null;
  sku: string | null;
  region: string | null;
  impact: number;
  detail: string | null;
  rule: string | null;
  rank: number;
  changes: boolean;
  effect: string;
  /** The register's own classification, reason and action for this row (see the export). */
  classification: string;
  reason: string;
  action: string;
}

const KIND_LABEL: Record<string, string> = { data_error: 'Data error', demand_event: 'Demand event', error: 'Data error', event: 'Event' };

/** The register says "error" or "real event"; shown as the reader's question: is it a data error or a real event. */
const classLabel = (c: string) => (c.startsWith('error') ? `Data error${c.slice('error'.length)}` : c.charAt(0).toUpperCase() + c.slice(1));

const SECTIONS = [
  { id: 'flags', label: 'Flagged points' },
  { id: 'effect', label: 'Effect' },
  { id: 'tables', label: 'Tables' },
] as const;

export function AnomalyView() {
  const { filters, reset } = useHistFilters();
  const [kind, setKind] = useState<Kind>('all');
  const months = useMonths();
  const forecastStart = useForecastStart();
  const series = useSeriesFiles(filters);
  const anomalies = useAnomalyRows(filters);
  const top = useJson<TopFile>('anomaly_top');

  const refs = useMemo(() => (series.files ? selectSeries(series.files, filters) : []), [series.files, filters]);
  const axis = months.data;
  const agg = useMemo(
    () => (axis && series.files && refs.length ? aggregate(refs, { hist: axis.historyMonths, fc: axis.forecastMonths }) : null),
    [axis, series.files, refs],
  );

  const shown = useMemo(() => anomalies.all.filter((a) => kind === 'all' || a.kind === kind), [anomalies.all, kind]);

  /* chart markers: one point per type and month, sitting on the recorded line */
  const { markers, byMonth, undated } = useMemo(() => {
    const groups = new Map<string, Map<string, Anomaly[]>>();
    const hover = new Map<string, Map<string, Anomaly[]>>();
    let none = 0;
    for (const a of shown) {
      if (!a.date || !agg || !agg.months.includes(a.date)) {
        none += 1;
        continue;
      }
      const t = groups.get(a.type) ?? new Map<string, Anomaly[]>();
      groups.set(a.type, t);
      t.set(a.date, [...(t.get(a.date) ?? []), a]);
      const h = hover.get(a.date) ?? new Map<string, Anomaly[]>();
      hover.set(a.date, h);
      h.set(a.type, [...(h.get(a.type) ?? []), a]);
    }
    const list: Marker[] = [...groups.entries()].map(([type, per]) => {
      const first = [...per.values()][0][0];
      return {
        name: type,
        group: EFFECT_LABEL[first.effect] ?? first.effect,
        color: typeColor(type),
        symbol: EFFECT_SYMBOL[first.effect] ?? 'circle',
        points: [...per.keys()].map((month) => {
          const at = agg ? agg.months.indexOf(month) : -1;
          return { month, y: (agg && (agg.shipped[at] ?? agg.demand[at])) || 0 };
        }),
      };
    });
    return { markers: list, byMonth: hover, undated: none };
  }, [shown, agg]);

  const extraHover = useMemo(
    () => (month: string) => {
      const per = byMonth.get(month);
      if (!per) return '';
      const entries = [...per.entries()].sort((a, b) => b[1].length - a[1].length);
      const cut = entries.slice(0, SIZE.topShown);
      const html = cut
        .map(([type, rows]) => {
          const a = rows[0];
          const conf = rows.map((r) => r.confidence).filter((v): v is number => v != null);
          const mean = conf.length ? conf.reduce((t, v) => t + v, 0) / conf.length : null;
          return `<div style="margin-top:6px"><span style="color:${typeColor(type)}">&#9679;</span> <b>${esc(type)}</b>${rows.length > 1 ? ` (${formatInt(rows.length)} points)` : ''}<br/>Effect on: ${esc(EFFECT_SHORT[a.effect] ?? a.effect)}<br/>Reason: ${esc(a.reason)}<br/>Action: ${esc(a.action)}<br/>Confidence: ${formatPct(mean)}</div>`;
        })
        .join('');
      const more = entries.length > cut.length ? `<div style="margin-top:6px">and ${formatInt(entries.length - cut.length)} more types</div>` : '';
      return `<div style="margin-top:6px;border-top:1px solid ${colors.rule}">${html}${more}</div>`;
    },
    [byMonth],
  );

  const counts = useMemo(() => {
    const c: Record<string, number> = { observation: 0, supply: 0, demand: 0, none: 0 };
    for (const a of anomalies.all) c[a.effect] = (c[a.effect] ?? 0) + 1;
    return c;
  }, [anomalies.all]);

  const topRows = useTopRows(top.data, kind, anomalies.raw);
  const top30 = useMemo<Top30Row[]>(() => {
    if (!top.data) return [];
    const c = top.data.top30.columns;
    const at = (name: string) => c.indexOf(name);
    return top.data.top30.rows.map((r) => ({
      rank: Number(r[at('rank')]),
      id: String(r[at('id')]),
      type: String(r[at('type')]),
      date: r[at('Date')] as string | null,
      sku: r[at('SKU_ID')] as string | null,
      region: r[at('Region')] as string | null,
      impact: Number(r[at('impact_units')]),
      detail: r[at('detail')] as string | null,
    }));
  }, [top.data]);
  const loading = series.loading || months.loading || forecastStart.loading || anomalies.loading;
  const err = series.error ?? months.error ?? forecastStart.error ?? anomalies.error;

  return (
    <PageFrame
      title="Anomaly monitor"
      insight={<Insight view="anomaly_monitor" />}
      note={<FilterNote>The register is keyed by SKU and region: channel and customer filters narrow the chart, not the flags.</FilterNote>}
      sections={SECTIONS}
    >
      <Gate loading={loading} error={err} what="flagged points for this selection">
        {!agg || !forecastStart.data ? (
          <NoMatch filters={filters} reset={reset} />
        ) : (
          <>
            <Section id="flags" title="Flagged points" description="How many points were flagged, and where they sit on the series.">
            <div className={`${kpiGrid} lg:grid-cols-4`}>
              <KpiTile label="Flagged points" value={formatInt(anomalies.all.length)} detail={`in this selection; ${formatInt(counts.none)} changed nothing`} />
              <KpiTile label="Data (recording)" value={formatInt(counts.observation)} detail={EFFECT_LABEL.observation} />
              <KpiTile label="Supply events" value={formatInt(counts.supply)} detail={EFFECT_LABEL.supply} />
              <KpiTile label="Demand events" value={formatInt(counts.demand)} detail={EFFECT_LABEL.demand} />
            </div>
            {top30.length ? <Top30Chart rows={top30} basis={top.data?.top30_basis ?? null} /> : null}
            <Panel
              variant="primary"
              title="Flagged points on the series"
              description="Each marker is a type in a month, drawn on the recorded line. Hover a month for the detail."
              actions={
                <Segmented<Kind>
                  label="Which flagged points to show: all, data errors or events"
                  value={kind}
                  onChange={setKind}
                  options={[
                    { value: 'all', label: 'All' },
                    { value: 'error', label: 'Data errors' },
                    { value: 'event', label: 'Events' },
                  ]}
                />
              }
              hint={
                <>
                  <p>A data error is a recording problem in one row (a scale slip, a sign, a missing value) that was corrected or flagged. An event is a real swing or a stockout: it stays in the history and is modelled. The Effect on label says what each flag changes: the recorded data, supply, or customer demand.</p>
                  <p>Each marker is a type in a month, drawn on the recorded line. Hover a month for type, reason, action and confidence.</p>
                  <p>Shape is the effect (circle data, diamond supply, triangle demand, square no effect); colour is the type, named in the hover.{undated ? ` ${formatInt(undated)} flags have no single month and appear in the tables only.` : ''}</p>
                </>
              }
            >
              {markers.length ? (
                <SeriesChart
                  agg={agg}
                  forecastStart={forecastStart.data}
                  label="Monthly units for the selection with flagged points marked by type"
                  markers={markers}
                  extraHover={extraHover}
                />
              ) : (
                <EmptyState className="min-h-40" title="No flagged points for this view" hint="Choose All, or broaden the filters." />
              )}
            </Panel>
            </Section>
            <Section id="effect" title="Effect on the forecast" description="Which types of flag moved the most units, and the largest single points.">
              <CardGrid>
                <ImpactByType top={top.data} kind={kind} />
                <TopFlags rows={topRows} />
              </CardGrid>
            </Section>
            <Section id="tables" title="Tables" description="Every ranked and every flagged point, as tables you can sort, search and download.">
              <TablesPanel
                tables={[
                  {
                    id: 'ranked',
                    label: 'Ranked flags',
                    title: 'All ranked flags',
                    description: 'From the review table of top anomalies, narrowed by SKU, region and family.',
                    hint: 'The ranking uses units changed or at stake. Whole portfolio, narrowed by SKU, region and family filters.',
                    render: () => <TopTable rows={topRows} />,
                  },
                  {
                    id: 'register',
                    label: 'Every point',
                    title: 'Every flagged point in this selection',
                    description: 'Latest first. Sort or filter, then download the rows you see.',
                    render: () => <RegisterTable rows={shown} />,
                  },
                ]}
              />
            </Section>
          </>
        )}
      </Gate>
    </PageFrame>
  );
}

function ImpactByType({ top, kind }: { top: TopFile | null; kind: Kind }) {
  const rows = useMemo(() => {
    if (!top) return [];
    const want = kind === 'all' ? null : kind === 'error' ? 'data_error' : 'demand_event';
    return top.by_type.rows
      .filter((r) => (want ? r[0] === want : true))
      .map((r) => ({ kind: String(r[0]), type: String(r[1]), impact: Number(r[3] ?? 0) }))
      .filter((r) => r.impact > 0)
      .sort((a, b) => b.impact - a.impact);
  }, [top, kind]);
  // the largest types only: as many bars as the list beside it has rows, so the two cards are about as tall; the rest are in the tables below
  const shownRows = useMemo(() => rows.slice(0, config.windows.topFlags), [rows]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: shownRows.map((r) => r.type), axisLabel: { interval: 0 } },
        // one measure, one hue: the type is already the label on the axis
        series: [{ type: 'bar', name: 'Units moved', data: shownRows.map((r) => ({ value: r.impact, itemStyle: { color: colors.history } })) }],
      }) as EChartsOption,
    [shownRows],
  );
  return (
    <Panel
      title="Effect on the forecast, by type"
      description={`Units changed or at stake, per type${rows.length > shownRows.length ? `; the ${formatInt(shownRows.length)} largest of ${formatInt(rows.length)}` : ''}.`}
      hint="Units changed or at stake, summed per type. Ranked by effect, not by how often the flag fires. Whole portfolio."
    >
      {rows.length ? (
        <EChart option={option} label="Total units affected by each type of flagged point" size={{ bars: shownRows.length }} />
      ) : (
        <EmptyState className="min-h-40" title="Nothing to rank" hint="Choose All flagged points." />
      )}
    </Panel>
  );
}

function useTopRows(top: TopFile | null, kind: Kind, anomalies: Anomaly[]): TopRow[] {
  const { filters } = useHistFilters();
  return useMemo<TopRow[]>(() => {
    if (!top) return [];
    const c = top.top.columns;
    const at = (name: string) => c.indexOf(name);
    const want = kind === 'all' ? null : kind === 'error' ? 'data_error' : 'demand_event';
    return top.top.rows
      .map((r) => {
        const id = String(r[at('id')]);
        const k = String(r[at('kind')]);
        const hit = k === 'demand_event' ? anomalies.find((a) => a.reason.startsWith(id)) : null;
        return {
          kind: k,
          type: String(r[at('type')]),
          id,
          date: r[at('Date')] as string | null,
          sku: r[at('SKU_ID')] as string | null,
          region: r[at('Region')] as string | null,
          impact: Number(r[at('impact_units')]),
          detail: r[at('detail')] as string | null,
          rule: r[at('impact_rule')] as string | null,
          rank: Number(r[at('rank')]),
          changes: Boolean(r[at('changes_forecast')]),
          effect: k === 'data_error' ? 'observation' : (hit?.effect ?? 'demand'),
          classification: String(r[at('classification')]),
          reason: String(r[at('reason')]),
          action: String(r[at('action')]),
        };
      })
      .filter((r) => (want ? r.kind === want : true))
      .filter((r) => allows(filters, 'sku', r.sku))
      .filter((r) => (r.region ? allows(filters, 'region', r.region) : true))
      .filter((r) => (isSet(filters, 'family') && r.sku ? valuesOf(filters, 'family').some((c) => r.sku?.startsWith(`${c}-`)) : true));
  }, [top, kind, anomalies, filters]);
}

const sentenceCase = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

/** The few largest flags as an inset list: rank, type, where and when, and the units they moved. The full ranking is a table at the foot of the page. */
function TopFlags({ rows }: { rows: TopRow[] }) {
  const shown = rows.slice(0, config.windows.topFlags);
  return (
    <Panel title="Largest flagged points" description="Ranked by units changed or at stake." hint="Ranked by units changed or at stake, so one large scale error outranks many small fixes." flush>
      {shown.length ? (
        <InsetList ordered flush className="pb-2" label="Largest flagged points">
          {shown.map((r) => (
            <ListItem
              key={`${r.id}-${r.rank}`}
              leading={<span className="w-5 text-center text-callout font-semibold tabular-nums text-ink-2">{r.rank}</span>}
              title={sentenceCase(r.type)}
              subtitle={[r.sku, r.region, r.date ? formatMonthLabel(r.date) : 'Series level', r.detail ? formatChangeNote(r.detail.replace(/ -> /g, ' → ')) : null].filter(Boolean).join(' · ')}
              trailing={<span className="font-semibold text-ink">{formatInt(r.impact)} units</span>}
            />
          ))}
        </InsetList>
      ) : (
        <div className="px-4 pb-4">
          <EmptyState inline title="No ranked points match these filters" hint="Clear the SKU or region filter, or choose All." />
        </div>
      )}
    </Panel>
  );
}

function TopTable({ rows }: { rows: TopRow[] }) {
  const columns: Column<TopRow>[] = [
    { key: 'rank', header: 'Rank', value: (r) => r.rank, numeric: true },
    { key: 'kind', header: 'Kind', value: (r) => KIND_LABEL[r.kind] ?? r.kind },
    {
      key: 'type',
      header: 'Type',
      value: (r) => r.type,
      render: (r) => (
        <span className="inline-flex items-center gap-1">
          <span aria-hidden className="inline-block size-2 shrink-0 rounded-full" style={{ background: typeColor(r.type) }} />
          {r.type}
        </span>
      ),
    },
    { key: 'class', header: 'Error or event', value: (r) => classLabel(r.classification) },
    { key: 'effect', header: 'Effect on', value: (r) => EFFECT_SHORT[r.effect] ?? r.effect },
    { key: 'date', header: 'Month', value: (r) => r.date, render: (r) => (r.date ? formatMonthLabel(r.date) : 'Series level') },
    { key: 'sku', header: 'SKU', value: (r) => r.sku },
    { key: 'region', header: 'Region', value: (r) => r.region },
    { key: 'impact', header: 'Effect (units)', value: (r) => r.impact, render: (r) => formatInt(r.impact), numeric: true },
    { key: 'detail', header: 'What changed', value: (r) => r.detail },
    { key: 'rule', header: 'How it is measured', value: (r) => r.rule },
    { key: 'reason', header: 'Reason', value: (r) => r.reason },
    { key: 'action', header: 'Action', value: (r) => r.action },
    { key: 'changes', header: 'Changes forecast', value: (r) => (r.changes ? 'Yes' : 'No') },
  ];
  return (
    <DataTable
      caption="Largest flagged points ranked by effect"
      columns={columns}
      rows={rows}
      csvName="anomaly-top-ranked"
      emptyTitle="No ranked points match these filters"
      emptyHint="The ranking covers only the largest flags; clear the SKU or region filter, or choose All."
      rowKey={(r) => `${r.id}-${r.rank}`}
    />
  );
}

function RegisterTable({ rows }: { rows: Anomaly[] }) {
  const sorted = useMemo(() => [...rows].sort((a, b) => (b.date ?? '').localeCompare(a.date ?? '')), [rows]);
  const columns: Column<Anomaly>[] = [
    { key: 'date', header: 'Month', value: (r) => r.date, render: (r) => (r.date ? formatMonthLabel(r.date) : 'Series level') },
    {
      key: 'type',
      header: 'Type',
      value: (r) => r.type,
      render: (r) => (
        <span className="inline-flex items-center gap-1">
          <span aria-hidden className="inline-block size-2 shrink-0 rounded-full" style={{ background: typeColor(r.type) }} />
          {r.type}
        </span>
      ),
    },
    { key: 'effect', header: 'Effect on', value: (r) => EFFECT_SHORT[r.effect] ?? r.effect },
    { key: 'sku', header: 'SKU', value: (r) => r.sku },
    { key: 'region', header: 'Region', value: (r) => r.region },
    { key: 'reason', header: 'Reason', value: (r) => r.reason },
    { key: 'action', header: 'Action taken', value: (r) => r.action },
    { key: 'confidence', header: 'Confidence', value: (r) => r.confidence, render: (r) => formatPct(r.confidence), numeric: true },
    { key: 'id', header: 'Register id', value: (r) => r.id },
  ];
  return <DataTable caption="Anomaly register for the selection" columns={columns} rows={sorted} csvName="anomaly-register-selection" rowKey={(r) => r.id} />;
}
