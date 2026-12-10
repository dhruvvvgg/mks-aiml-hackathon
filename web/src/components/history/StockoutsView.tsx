'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { EmptyState } from '@/components/EmptyState';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { TablesPanel } from '@/components/TablesPanel';
import { colors, topBars } from '@/lib/chartTheme';
import { config } from '@/config';
import { useJson } from '@/lib/data';
import { tableObjects, type Table } from '@/lib/dataTypes';
import { formatInt, formatMonthLabel, formatPct, formatUsd } from '@/lib/format';
import { FilterNote, Gate, NoMatch } from './common';
import { SIZE } from './consts';
import { allows, isSet, valuesOf } from '@/lib/filters';
import { useHistFilters } from './selection';
import { yearAxisLabel } from './SeriesChart';

interface Listed {
  Family_Code: string;
  Date: string;
  Reason: string;
  rows: number;
  requested_units: number;
  shipped_units: number;
  backordered_units: number;
  lost_units: number;
}
interface Est {
  Family_Code: string;
  Date: string;
  rows: number;
  estimated_lost_units: number;
}
interface Carried {
  Family_Code: string;
  Date: string;
  rows: number;
  backorder_carried_in_units: number;
}
interface Missing {
  Date: string;
  SKU_ID: string;
  Region: string;
  Requested_Units: number;
  Carried_In_Units: number;
  Shipped_Units: number;
  Backordered_Units: number;
  Lost_Units: number;
  Fill_Rate_Pct: number;
  Reason: string;
  prior_month: string;
}
interface Segment {
  population: string;
  dimension: string;
  segment: string;
  rows: number;
  requested_units: number;
  unmet_units: number;
  wape: number | null;
  bias: number | null;
  flag_above_2x: boolean;
  small_segment: boolean;
}
interface StockoutsFile {
  listed_by_family_month_reason: Table;
  estimated_unlisted_by_family_month: Table;
  backorder_carried_in_by_family_month: Table;
  missing_from_file: Table;
  segments: Table;
  note: string;
  validation: {
    lost_demand_revenue_usd_at_list_price: number;
    lost_demand_units: Record<string, number>;
    methods: Record<string, { bias: number; monthly_total_wape: number; row_wape: number }>;
    chosen: string;
  };
}

const METHOD_LABEL: Record<string, string> = {
  no_correction: 'Shipments used as demand',
  month_fill_rate: 'Month fill rate',
  month_fill_rate_x_series_factor: 'Month fill rate and series factor (chosen)',
  month_region_fill_rate: 'Month and region fill rate',
};

const sumBy = <T,>(rows: T[], pick: (r: T) => number) => rows.reduce((t, r) => t + pick(r), 0);

const SECTIONS = [
  { id: 'lost-demand', label: 'Lost demand' },
  { id: 'where', label: 'Where it sits' },
  { id: 'tables', label: 'Tables' },
] as const;

export function StockoutsView() {
  const { filters, reset } = useHistFilters();
  const state = useJson<StockoutsFile>('stockouts');
  return (
    <PageFrame
      title="Stockouts and lost sales"
      insight={<Insight view="stockouts" />}
      note={<FilterNote>Family narrows everything; SKU and region only the missing months. Channel and customer do not apply.</FilterNote>}
      sections={SECTIONS}
    >
      <Gate loading={!state.data} error={state.error} what="the stockout tables">
        {state.data ? <Body file={state.data} reset={reset} /> : null}
      </Gate>
    </PageFrame>
  );
}

function Body({ file, reset }: { file: StockoutsFile; reset: () => void }) {
  const { filters } = useHistFilters();
  // Family narrows the family tables: the family filter, else the families of the selected SKUs (any of several).
  const familyActive = isSet(filters, 'family') || isSet(filters, 'sku');
  const inFamilyCode = (code: string) =>
    isSet(filters, 'family') ? allows(filters, 'family', code) : !isSet(filters, 'sku') || valuesOf(filters, 'sku').some((s) => s.split('-')[0] === code);
  const familyKey = `${valuesOf(filters, 'family').join('|')}#${isSet(filters, 'family') ? '' : valuesOf(filters, 'sku').join('|')}`;
  const all = useMemo(
    () => ({
      listed: tableObjects<Listed>(file.listed_by_family_month_reason),
      est: tableObjects<Est>(file.estimated_unlisted_by_family_month),
      carried: tableObjects<Carried>(file.backorder_carried_in_by_family_month),
      missing: tableObjects<Missing>(file.missing_from_file),
    }),
    [file],
  );
  const inFamily = <T extends { Family_Code: string }>(rows: T[]) => (familyActive ? rows.filter((r) => inFamilyCode(r.Family_Code)) : rows);
  const listed = useMemo(() => inFamily(all.listed), [all.listed, familyKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const est = useMemo(() => inFamily(all.est), [all.est, familyKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const carried = useMemo(() => inFamily(all.carried), [all.carried, familyKey]); // eslint-disable-line react-hooks/exhaustive-deps
  const missing = useMemo(
    () =>
      all.missing
        .filter((m) => (isSet(filters, 'family') ? valuesOf(filters, 'family').some((c) => m.SKU_ID.startsWith(`${c}-`)) : true))
        .filter((m) => allows(filters, 'sku', m.SKU_ID))
        .filter((m) => allows(filters, 'region', m.Region)),
    [all.missing, filters],
  );
  const selectedFamilies = useMemo(
    () => (familyActive ? [...new Set([...all.listed, ...all.est].map((r) => r.Family_Code))].filter(inFamilyCode) : undefined),
    [all.listed, all.est, familyKey], // eslint-disable-line react-hooks/exhaustive-deps
  );

  const totals = useMemo(
    () => ({
      lost: sumBy(listed, (r) => r.lost_units),
      est: sumBy(est, (r) => r.estimated_lost_units),
      backordered: sumBy(listed, (r) => r.backordered_units),
      carried: sumBy(carried, (r) => r.backorder_carried_in_units),
      requested: sumBy(listed, (r) => r.requested_units),
      rows: sumBy(listed, (r) => r.rows),
    }),
    [listed, est, carried],
  );

  if (!listed.length && !est.length && !carried.length) {
    return <NoMatch filters={filters} reset={reset} />;
  }

  return (
    <>
      <Section id="lost-demand" title="Lost demand" description="What was asked for and not shipped, month by month.">
      <div className={`${kpiGrid} lg:grid-cols-4`}>
        <KpiTile label="Lost in listed stockouts" value={formatInt(totals.lost)} unit="units" detail="units asked for and never shipped" tone="risk" />
        <KpiTile label="Estimated lost demand" value={formatInt(totals.est)} unit="units" detail="units, for months missing from the file" footnote="An estimate for months the stockout file does not list. It is not recorded." />
        <KpiTile
          label="Unmet demand at list price"
          value={familyActive ? 'All families only' : formatUsd(file.validation.lost_demand_revenue_usd_at_list_price)}
          detail={`${formatInt(file.validation.lost_demand_units.listed_months_unmet_in_month + file.validation.lost_demand_units.estimated_unlisted_months)} units unmet in their month, including units shipped later`}
          footnote={`An estimate at list prices: ${formatInt(file.validation.lost_demand_units.listed_months_unmet_in_month)} units unmet in listed stockout months plus ${formatInt(file.validation.lost_demand_units.estimated_unlisted_months)} estimated units. It includes backordered units, so it is larger than the value of the ${formatInt(file.validation.lost_demand_units.listed_months_never_shipped)} units never shipped.`}
        />
        <KpiTile label="Confirmed backorders" value={formatInt(totals.backordered)} unit="units" detail={`units owed, then shipped later (${formatInt(totals.carried)} carried in, already counted)`} />
      </div>

      <MonthlyLost listed={listed} est={est} />
      </Section>

      <Section id="where" title="Where it sits" description="Backorders over time, lost demand by family and by reason.">
        <CardGrid cols="three">
          <MonthlyBackorders listed={listed} carried={carried} />
          <ByFamily listed={all.listed} est={all.est} selected={selectedFamilies} />
          <ByReason listed={listed} />
        </CardGrid>
      </Section>

      <Section id="tables" title="Tables" description="Where the lost demand sits, the months the stockout file misses, and how the reconstruction was tested.">
        <TablesPanel
          tables={[
            {
              id: 'reason',
              label: 'By reason',
              title: 'By family and reason',
              description: 'Listed stockouts only: the reason is recorded in the stockout file.',
              hint: 'Estimated months carry no reason, so they are not in this table.',
              render: () => <ReasonTable listed={listed} />,
            },
            {
              id: 'missing',
              label: 'Missing months',
              title: 'Stockout months missing from the stockout file',
              description: 'A backorder was carried in, so the month before was a stockout the file does not list.',
              hint: 'A backorder was carried in, so the month before must have been a stockout, but the file has no row for it. Narrowed by family, SKU and region.',
              render: () => <MissingTable rows={missing} />,
            },
            {
              id: 'tested',
              label: 'Method check',
              title: 'How well the reconstruction was tested',
              description: 'Listed stockout rows were hidden, re-estimated and compared with the real figure.',
              hint: (
                <>
                  <p>{file.note}</p>
                  <p>WAPE is the total miss in units divided by total units. A lower figure means the rebuilt demand was closer to the real demand on the rows hidden for the test.</p>
                </>
              ),
              render: () => <MethodTables file={file} />,
            },
          ]}
        />
      </Section>
    </>
  );
}

function monthsOf(...lists: { Date: string }[][]): string[] {
  return [...new Set(lists.flatMap((l) => l.map((r) => r.Date)))].sort();
}

function stackedMonths(months: string[], names: string[], series: number[][], colorsList: string[], extra?: Record<string, unknown>): EChartsOption {
  return {
    legend: { data: names },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      confine: true,
      formatter: (raw: unknown) => {
        const ps = raw as { axisValue: string; seriesName: string; value: number; marker: string }[];
        return `<b>${formatMonthLabel(ps[0].axisValue)}</b>${ps.map((p) => `<div>${p.marker} ${p.seriesName}: <b>${formatInt(p.value)}</b> units</div>`).join('')}`;
      },
    },
    xAxis: { type: 'category', data: months, axisLabel: { interval: 0, formatter: yearAxisLabel, hideOverlap: true } },
    yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
    series: names.map((n, i) => ({
      type: 'bar',
      name: n,
      stack: 'units',
      data: series[i],
      itemStyle: { color: colorsList[i] },
      ...(extra ?? {}),
    })),
  } as EChartsOption;
}

function MonthlyLost({ listed, est }: { listed: Listed[]; est: Est[] }) {
  const option = useMemo(() => {
    const months = monthsOf(listed, est);
    const by = <T extends { Date: string }>(rows: T[], pick: (r: T) => number) => {
      const m = new Map<string, number>();
      rows.forEach((r) => m.set(r.Date, (m.get(r.Date) ?? 0) + pick(r)));
      return months.map((d) => m.get(d) ?? 0);
    };
    return stackedMonths(
      months,
      ['Lost in listed stockouts', 'Estimated lost demand'],
      [by(listed, (r) => r.lost_units), by(est, (r) => r.estimated_lost_units)],
      [colors.risk, colors.scenario],
    );
  }, [listed, est]);
  return (
    <Panel
      variant="primary"
      title="Lost demand by month"
      description="Units customers asked for and never got."
      hint="Units customers asked for and never got. Red is recorded in the stockout file; amber is estimated for months the file does not list."
    >
      <EChart option={option} label="Monthly units lost to stockouts, recorded and estimated, stacked" size="hero" />
    </Panel>
  );
}

/** Trailing mean over `n` months; null until a full window exists. */
function trailingMean(values: number[], n: number): (number | null)[] {
  return values.map((_, i) => (i + 1 < n ? null : values.slice(i + 1 - n, i + 1).reduce((t, v) => t + v, 0) / n));
}

function MonthlyBackorders({ listed, carried }: { listed: Listed[]; carried: Carried[] }) {
  const option = useMemo(() => {
    const months = monthsOf(listed, carried);
    const by = <T extends { Date: string }>(rows: T[], pick: (r: T) => number) => {
      const m = new Map<string, number>();
      rows.forEach((r) => m.set(r.Date, (m.get(r.Date) ?? 0) + pick(r)));
      return months.map((d) => m.get(d) ?? 0);
    };
    const owed = by(listed, (r) => r.backordered_units);
    const shipped = by(carried, (r) => r.backorder_carried_in_units);
    const meanName = `Owed, ${config.chart.meanMonths}-month mean`;
    const thin = { symbol: 'none', lineStyle: { width: 1 } };
    // a monthly column chart this long is a texture, not a chart: monthly lines, and the mean that carries the reading
    return {
      legend: { data: ['Owed in listed stockouts', 'Carried in and shipped', meanName] },
      tooltip: {
        trigger: 'axis',
        confine: true,
        formatter: (raw: unknown) => {
          const ps = raw as { axisValue: string; seriesName: string; value: number | null; marker: string }[];
          return `<b>${formatMonthLabel(ps[0].axisValue)}</b>${ps.filter((p) => p.value != null).map((p) => `<div>${p.marker} ${p.seriesName}: <b>${formatInt(p.value as number)}</b> units</div>`).join('')}`;
        },
      },
      xAxis: { type: 'category', data: months, boundaryGap: false, axisLabel: { interval: 0, formatter: yearAxisLabel, hideOverlap: true } },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
      series: [
        { type: 'line', name: 'Owed in listed stockouts', data: owed, ...thin, lineStyle: { color: colors.shipments, width: 1 }, itemStyle: { color: colors.shipments } },
        { type: 'line', name: 'Carried in and shipped', data: shipped, ...thin, lineStyle: { color: colors.ink3, width: 1 }, itemStyle: { color: colors.ink3 } },
        { type: 'line', name: meanName, data: trailingMean(owed, config.chart.meanMonths), symbol: 'none', lineStyle: { color: colors.history, width: 2 }, itemStyle: { color: colors.history }, z: 2 },
      ],
    } as EChartsOption;
  }, [listed, carried]);
  return (
    <Panel
      title="Confirmed backorders by month"
      description="Kept apart from lost demand: a backorder is shipped late, so it is not lost."
      hint="Light blue: units owed in a stockout month. Grey: units shipped the month after, which are removed from that month's demand. The dark line is the 12-month mean of the units owed."
    >
      <EChart option={option} label="Monthly confirmed backorders: units owed and units carried in, with the 12-month mean of units owed" />
    </Panel>
  );
}

function ByFamily({ listed, est, selected }: { listed: Listed[]; est: Est[]; selected?: string[] }) {
  const rows = useMemo(() => {
    const fams = [...new Set([...listed.map((r) => r.Family_Code), ...est.map((r) => r.Family_Code)])].sort();
    return topBars(
      fams.map((f) => ({
        f,
        lost: sumBy(listed.filter((r) => r.Family_Code === f), (r) => r.lost_units),
        est: sumBy(est.filter((r) => r.Family_Code === f), (r) => r.estimated_lost_units),
      })),
    );
  }, [listed, est]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { data: ['Lost in listed stockouts', 'Estimated lost demand'] },
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: {
          type: 'category',
          inverse: true,
          data: rows.map((r) => r.f),
          axisLabel: { interval: 0, formatter: (v: string) => v, color: colors.ink2 },
        },
        series: [
          { type: 'bar', name: 'Lost in listed stockouts', stack: 'u', data: rows.map((r) => ({ value: r.lost, itemStyle: { color: colors.risk, opacity: selected && !selected.includes(r.f) ? SIZE.fadedOpacity : 1 } })) },
          { type: 'bar', name: 'Estimated lost demand', stack: 'u', data: rows.map((r) => ({ value: r.est, itemStyle: { color: colors.scenario, opacity: selected && !selected.includes(r.f) ? SIZE.fadedOpacity : 1 } })) },
        ],
      }) as EChartsOption,
    [rows, selected],
  );
  return (
    <Panel title="Lost demand by family" description="Every family; the filtered one stays solid.">
      <EChart option={option} label="Lost demand by product family, recorded and estimated" size={{ bars: rows.length }} />
    </Panel>
  );
}

function ByReason({ listed }: { listed: Listed[] }) {
  const rows = useMemo(() => {
    const m = new Map<string, number>();
    listed.forEach((r) => m.set(r.Reason, (m.get(r.Reason) ?? 0) + r.lost_units));
    const all = [...m.entries()].sort((a, b) => b[1] - a[1]);
    // at most eight bars: the smaller reasons are one "Other reasons" bar, and the table below lists them all
    const keep = config.chart.barsMax - 1;
    return all.length > config.chart.barsMax ? [...all.slice(0, keep), ['Other reasons', all.slice(keep).reduce((t, r) => t + r[1], 0)] as [string, number]] : all;
  }, [listed]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: rows.map((r) => r[0]), axisLabel: { interval: 0 } },
        // one measure, one hue; the largest reason is the one bar in the accent (lost demand is a loss, so red)
        series: [{ type: 'bar', name: 'Lost units', data: rows.map((r, i) => ({ value: r[1], itemStyle: { color: i === 0 ? colors.risk : colors.history } })) }],
      }) as EChartsOption,
    [rows],
  );
  return (
    <Panel title="Lost demand by reason" description="Listed stockouts only. The largest reason is in red.">
      {rows.length ? <EChart option={option} label="Units lost by stockout reason" size={{ bars: rows.length }} /> : <EmptyState className="min-h-40" title="No listed stockouts here" hint="The estimated months carry no reason. Broaden the filters." />}
    </Panel>
  );
}

function ReasonTable({ listed }: { listed: Listed[] }) {
  const rows = useMemo(() => {
    const m = new Map<string, { family: string; reason: string; rows: number; requested: number; shipped: number; backordered: number; lost: number }>();
    for (const r of listed) {
      const k = `${r.Family_Code}|${r.Reason}`;
      const c = m.get(k) ?? { family: r.Family_Code, reason: r.Reason, rows: 0, requested: 0, shipped: 0, backordered: 0, lost: 0 };
      c.rows += r.rows;
      c.requested += r.requested_units;
      c.shipped += r.shipped_units;
      c.backordered += r.backordered_units;
      c.lost += r.lost_units;
      m.set(k, c);
    }
    return [...m.values()];
  }, [listed]);
  const columns: Column<(typeof rows)[number]>[] = [
    { key: 'family', header: 'Family', value: (r) => r.family },
    { key: 'reason', header: 'Reason', value: (r) => r.reason },
    { key: 'rows', header: 'Stockout rows', value: (r) => r.rows, render: (r) => formatInt(r.rows), numeric: true },
    { key: 'requested', header: 'Requested', value: (r) => r.requested, render: (r) => formatInt(r.requested), numeric: true },
    { key: 'shipped', header: 'Shipped', value: (r) => r.shipped, render: (r) => formatInt(r.shipped), numeric: true },
    { key: 'backordered', header: 'Backordered', value: (r) => r.backordered, render: (r) => formatInt(r.backordered), numeric: true },
    { key: 'lost', header: 'Lost', value: (r) => r.lost, render: (r) => formatInt(r.lost), numeric: true },
  ];
  return <DataTable caption="Listed stockouts by family and reason" columns={columns} rows={rows} csvName="stockouts-by-family-reason" rowKey={(r) => `${r.family}-${r.reason}`} emptyTitle="No listed stockouts for this selection" emptyHint="Broaden the family filter." />;
}

function MissingTable({ rows }: { rows: Missing[] }) {
  const columns: Column<Missing>[] = [
    { key: 'date', header: 'Month with carried-in units', value: (r) => r.Date, render: (r) => formatMonthLabel(r.Date) },
    { key: 'prior', header: 'Missing stockout month', value: (r) => r.prior_month, render: (r) => formatMonthLabel(r.prior_month) },
    { key: 'sku', header: 'SKU', value: (r) => r.SKU_ID },
    { key: 'region', header: 'Region', value: (r) => r.Region },
    { key: 'carried', header: 'Carried in', value: (r) => r.Carried_In_Units, render: (r) => formatInt(r.Carried_In_Units), numeric: true },
    { key: 'shipped', header: 'Shipped', value: (r) => r.Shipped_Units, render: (r) => formatInt(r.Shipped_Units), numeric: true },
    { key: 'lost', header: 'Lost', value: (r) => r.Lost_Units, render: (r) => formatInt(r.Lost_Units), numeric: true },
    { key: 'fill', header: 'Fill rate', value: (r) => r.Fill_Rate_Pct, render: (r) => formatPct(r.Fill_Rate_Pct, 'percent'), numeric: true },
    { key: 'reason', header: 'Reason', value: (r) => r.Reason },
  ];
  return (
    <DataTable
      caption="Stockout months missing from the stockout file"
      columns={columns}
      rows={rows}
      csvName="stockout-months-missing"
      rowKey={(r, i) => `${r.Date}-${r.SKU_ID}-${r.Region}-${i}`}
      emptyTitle="No missing months for this selection"
      emptyHint="Clear the SKU or region filter to see the others."
    />
  );
}

function MethodTables({ file }: { file: StockoutsFile }) {
  const methods = useMemo(
    () => Object.entries(file.validation.methods).map(([key, m]) => ({ key, name: METHOD_LABEL[key] ?? key, ...m, chosen: key === file.validation.chosen })),
    [file],
  );
  const segs = useMemo(() => tableObjects<Segment>(file.segments), [file.segments]);
  const mcols: Column<(typeof methods)[number]>[] = [
    { key: 'name', header: 'Method', value: (m) => m.name },
    { key: 'row', header: 'Row error (WAPE)', value: (m) => m.row_wape, render: (m) => formatPct(m.row_wape), numeric: true },
    { key: 'tot', header: 'Monthly total error', value: (m) => m.monthly_total_wape, render: (m) => formatPct(m.monthly_total_wape), numeric: true },
    { key: 'bias', header: 'Bias', value: (m) => m.bias, render: (m) => formatPct(m.bias), numeric: true },
  ];
  const scols: Column<Segment>[] = [
    { key: 'dim', header: 'Cut', value: (s) => s.dimension },
    { key: 'seg', header: 'Segment', value: (s) => s.segment },
    { key: 'rows', header: 'Rows', value: (s) => s.rows, render: (s) => formatInt(s.rows), numeric: true },
    { key: 'req', header: 'Requested units', value: (s) => s.requested_units, render: (s) => formatInt(s.requested_units), numeric: true },
    { key: 'unmet', header: 'Unmet units', value: (s) => s.unmet_units, render: (s) => formatInt(s.unmet_units), numeric: true },
    { key: 'wape', header: 'Error (WAPE)', value: (s) => s.wape, render: (s) => formatPct(s.wape), numeric: true },
    { key: 'bias', header: 'Bias', value: (s) => s.bias, render: (s) => formatPct(s.bias), numeric: true },
    { key: 'flag', header: 'Above twice the overall error', value: (s) => (s.flag_above_2x ? 'Yes' : 'No') },
  ];
  return (
    <div className="flex flex-col gap-6">
      <DataTable caption="Reconstruction methods compared on hidden stockout rows" columns={mcols} rows={methods} csvName="stockouts-methods" rowKey={(m) => m.key} />
      <DataTable caption="Reconstruction error by segment" columns={scols} rows={segs} csvName="stockouts-segments" rowKey={(s, i) => `${s.dimension}-${s.segment}-${i}`} />
    </div>
  );
}
