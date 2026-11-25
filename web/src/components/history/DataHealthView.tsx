'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { Hint } from '@/components/Hint';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { PageFrame, PageGrid, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { colors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { tableObjects, type Table } from '@/lib/dataTypes';
import { formatInt, formatMonthLabel, formatPct, formatUsd } from '@/lib/format';
import { Disclosure } from '@/components/ui/disclosure';
import { cn } from '@/lib/utils';
import { FilterNote, Gate } from './common';
import { SIZE } from './consts';

type Cell = string | number | null;

interface DataHealth {
  issues: Table;
  ruled_out: Table;
  taxonomy: Table;
  unit_repairs: Table;
  restated: Table;
  open_items: {
    detail: {
      europe_oem_price: { first_month: string; last_month: string; recorded_over_list: number; revenue_at_list_price_usd: number; revenue_difference_usd: number; revenue_recorded_usd: number; rows_in_audit_log: number; rule: string; units: number; units_changed: number; why: string };
      lost_row_vs_zero: { cells: number; change_pct: number; change_units: number };
      off_phase_lost_rows: { lost_rows: number; off_phase_rows: number; off_phase_units_imputed: number; share_of_imputed_units: number; why_not_changed: string };
      oneoff_cap: { cells: number; change_pct: number; change_units: number; units_capped_out: number; rule: string; method: string };
      recoverable_regions: { rows_after_series_end: number; rows_before_series_start: number; unresolved_rows: number; units: number; why_not_applied: string };
      stockout_months_missing: { carried_in_units_in_those_rows: number; carried_in_units_total: number; reading: string; rows_prior_month_missing_in_file: number; rows_with_carried_in: number; share_of_carried_in_rows: number };
      unlisted_ela_estimate: { extension_overall_wape: number; first_month: string; last_month: string; rows: number; testable: boolean; units: number; validation_row_wape_on_hidden_listed_rows: number; why_untestable: string };
    };
    recoverable_regions: Table;
    stockout_months_missing_from_file: Table;
    europe_price: Table;
  };
  summary: { taxonomy: { panel_rows: number; partition_rows: number } };
}

interface Issue {
  file: string;
  issue_type: string;
  rule: string;
  rows_affected: number;
  action: string;
  before: Cell;
  after: Cell;
  detail: string;
  audit_rows: number;
}

interface Taxon {
  situation: string;
  role: string;
  rows: number;
  units_shipped: number | null;
  units_demand: number | null;
  treatment: string;
  source: string;
  example_sku: string | null;
  example_region: string | null;
  example_date: string | null;
  example_shipped: number | null;
  example_demand: number | null;
  example_treatment: string | null;
}

/** How each situation in the target taxonomy counts toward the four shares. */
type Bucket = 'plain' | 'stop' | 'reconstructed' | 'excluded' | 'uncertain';
const BUCKET: Record<string, Bucket> = {
  'observed shipment': 'plain',
  'observed zero month (no order that month)': 'plain',
  'genuine stop (lost account)': 'stop',
  'listed stockout': 'reconstructed',
  'backorder carried in': 'reconstructed',
  'estimated stockout (unlisted)': 'uncertain',
  'ERP gap (Latin America, EV-033)': 'excluded',
  'lost row (not ERP)': 'excluded',
};
const CORRECTED_OVERLAYS = ['sign error (negative units)', 'scale error (x10, x100, x0.1)'];

export function DataHealthView() {
  const state = useJson<DataHealth>('data_health');
  return (
    <PageFrame
      title="Data health"
      insight={<Insight view="data_health" scope="always" />}
      note={<FilterNote>Data health describes the whole dataset: the filters above do not narrow it.</FilterNote>}
    >
      <Gate loading={!state.data} error={state.error} what="the data health tables">
        {state.data ? <Body dh={state.data} /> : null}
      </Gate>
    </PageFrame>
  );
}

function Body({ dh }: { dh: DataHealth }) {
  const issues = useMemo(() => tableObjects<Issue>(dh.issues), [dh.issues]);
  const taxonomy = useMemo(() => tableObjects<Taxon>(dh.taxonomy), [dh.taxonomy]);
  const repairs = useMemo(() => tableObjects<{ repair: string; rows: number }>(dh.unit_repairs), [dh.unit_repairs]);

  const shares = useMemo(() => {
    const sums: Record<Bucket, number> = { plain: 0, stop: 0, reconstructed: 0, excluded: 0, uncertain: 0 };
    let corrected = 0;
    for (const t of taxonomy) {
      const b = BUCKET[t.situation];
      if (b) sums[b] += t.rows;
      if (CORRECTED_OVERLAYS.includes(t.situation)) corrected += t.rows;
    }
    const recovered = repairs.find((r) => r.repair === 'recovered_from_revenue')?.rows ?? 0;
    corrected += recovered;
    const total = sums.plain + sums.stop + sums.reconstructed + sums.excluded + sums.uncertain;
    return { sums, corrected, total, recovered };
  }, [taxonomy, repairs]);

  const decisions = shares.sums.stop + shares.sums.reconstructed + shares.sums.excluded + shares.sums.uncertain;
  const openCount = 6; // check-numbers: allow count of open-item cards below, named in the spec

  return (
    <>
      <div className={`${kpiGrid} lg:grid-cols-5`}>
        <KpiTile label="Product-region-months" value={formatInt(dh.summary.taxonomy.panel_rows)} detail="in the cleaned history" source="data_taxonomy" />
        <KpiTile label="Corrected in place" value={formatInt(shares.corrected)} detail={`${formatPct(shares.corrected / shares.total)} of rows: sign, scale, recovered units`} source="data_taxonomy" />
        <KpiTile label="Demand reconstructed" value={formatInt(shares.sums.reconstructed)} detail={`${formatPct(shares.sums.reconstructed / shares.total)} of rows: stockouts and backorders`} source="data_taxonomy" />
        <KpiTile label="Left out of the target" value={formatInt(shares.sums.excluded)} detail={`${formatPct(shares.sums.excluded / shares.total)} of rows: lost rows and ERP gap`} source="data_taxonomy" />
        <KpiTile label="Still uncertain" value={formatInt(shares.sums.uncertain)} detail={`${formatPct(shares.sums.uncertain / shares.total)} of rows: estimated stockouts`} tone="risk" source="data_taxonomy" />
      </div>

      <PageGrid>
        <IssuesChart className="xl:col-span-7" issues={issues} />
        <SharesPanel className="xl:col-span-5" shares={shares} decisions={decisions} />
        <UnitsBeforeAfter className="xl:col-span-5" taxonomy={taxonomy} />
        <Panel
          variant="plain"
          className="xl:col-span-7"
          title="Target taxonomy: what each row became"
          description="Every product-region-month falls in exactly one partition row; overlays are repairs or events on top of those rows."
        >
          <TaxonomyTable taxonomy={taxonomy} />
        </Panel>
      </PageGrid>

      <Section title="Every check, in full" description="What the cleaning ran, and what was tested and ruled out.">
        <Panel variant="plain" title="Issues by type and source file" description="Every check the cleaning ran, with the rows it touched and what it did. Before and after are shown where the rule records them.">
          <IssuesTable issues={issues} />
        </Panel>
        <Panel variant="plain" title="Checked and ruled out" description="Hypotheses that were tested and did not hold, or were already handled. Nothing here changes the data.">
          <RuledOut dh={dh} />
        </Panel>
      </Section>

      <Section
        title={`Open items (${formatInt(openCount)}): known, measured and left as they are`}
        description="Each card says what was measured and why it was not changed."
      >
        <OpenItems dh={dh} />
      </Section>
    </>
  );
}

function IssuesChart({ issues, className }: { issues: Issue[]; className?: string }) {
  const { rows, files } = useMemo(() => {
    const files = [...new Set(issues.map((i) => i.file))];
    const rows = issues
      .filter((i) => i.rows_affected > 0)
      .sort((a, b) => b.rows_affected - a.rows_affected)
      .slice(0, SIZE.topIssues);
    return { rows, files };
  }, [issues]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { show: false },
        grid: { top: SIZE.gridSmall, left: 0 },
        tooltip: {
          trigger: 'axis',
          axisPointer: { type: 'shadow' },
          confine: true,
          formatter: (raw: unknown) => {
            const p = (raw as { dataIndex: number }[])[0];
            const r = rows[p.dataIndex];
            return `<b>${r.issue_type}</b><br/>${r.file} (rule ${r.rule})<br/>${formatInt(r.rows_affected)} rows<br/>${r.action}`;
          },
        },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.issue_type), axisLabel: { width: SIZE.labelWidth, overflow: 'truncate', interval: 0 } },
        series: [
          {
            type: 'bar',
            name: 'Rows affected',
            barWidth: SIZE.barWidth,
            data: rows.map((r) => ({ value: r.rows_affected, itemStyle: { color: colors.history } })),
          },
        ],
      }) as EChartsOption,
    [rows],
  );
  return (
    <Panel variant="primary"
      className={className}
      title="Where the problems were"
      description={`The largest issue types by rows affected, across ${formatInt(files.length)} source files. Hover for the file, rule and action.`}
    >
      <EChart option={option} label="Rows affected by issue type, largest first" className="h-96 w-full max-sm:h-80" />
    </Panel>
  );
}

function SharesPanel({
  shares,
  decisions,
  className,
}: {
  shares: { sums: Record<Bucket, number>; corrected: number; total: number; recovered: number };
  decisions: number;
  className?: string;
}) {
  const parts = [
    { name: 'Plain: shipped as recorded or a real zero month', value: shares.sums.plain, color: colors.shipments },
    { name: 'Genuine stop (lost account)', value: shares.sums.stop, color: colors.ink3 },
    { name: 'Reconstructed demand', value: shares.sums.reconstructed, color: colors.history },
    { name: 'Left out of the target', value: shares.sums.excluded, color: colors.scenario },
    { name: 'Still uncertain', value: shares.sums.uncertain, color: colors.risk },
  ];
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { show: false },
        grid: { top: SIZE.gridSmall, bottom: SIZE.gridSmall, left: 0 },
        tooltip: { trigger: 'item', confine: true, formatter: (p: { name: string; value: number }) => `${p.name}<br/><b>${formatInt(p.value)}</b> rows (${formatPct(p.value / shares.total)})` },
        xAxis: { type: 'value', max: shares.total, show: false },
        yAxis: { type: 'category', data: ['Rows'], show: false },
        series: parts.map((p) => ({
          type: 'bar',
          name: p.name,
          stack: 'all',
          data: [p.value],
          itemStyle: { color: p.color },
          barWidth: SIZE.barWidth,
        })),
      }) as EChartsOption,
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [shares],
  );
  return (
    <Panel
      className={className}
      title="Share of rows by treatment"
      description={`${formatPct(decisions / shares.total)} of rows needed a decision beyond taking the shipment as demand.`}
      actions={
        <Hint label="these shares">
          Each row of the history lands in one bucket. Corrected rows had a wrong value fixed from revenue, sign or scale; they stay in the bucket they were in and are not a bucket of their own. Reconstructed rows had a stockout or backorder added back so demand is not understated. Left-out rows have no usable value and are skipped in training. Uncertain rows are estimates that could not be checked against a listed value.
        </Hint>
      }
    >
      <EChart option={option} label="Stacked share of history rows by treatment" className="h-16 w-full" />
      <table className="mt-2 w-full border-collapse text-label tabular-nums">
        <caption className="sr-only">Rows and share by treatment</caption>
        <tbody>
          {parts.map((p) => (
            <tr key={p.name} className="border-b border-rule last:border-b-0">
              <td className="py-1.5 pr-2">
                <span aria-hidden className="mr-2 inline-block size-3 rounded-sm align-middle" style={{ background: p.color }} />
                {p.name}
              </td>
              <td className="py-1.5 text-right font-semibold">{formatInt(p.value)}</td>
              <td className="w-16 py-1.5 text-right text-ink-2">{formatPct(p.value / shares.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-caption text-ink-2">
        Plain rows are the stored categories observed shipment plus observed zero month. Corrected in place ({formatInt(shares.corrected)} rows: sign, scale and {formatInt(shares.recovered)} unit counts recovered from revenue) are repairs on top of these rows, not a separate slice, so they are not added again here.
      </p>
    </Panel>
  );
}

function UnitsBeforeAfter({ taxonomy, className }: { taxonomy: Taxon[]; className?: string }) {
  const rows = useMemo(
    () =>
      taxonomy
        .filter((t) => t.units_shipped != null && t.units_demand != null && Math.abs(t.units_demand - t.units_shipped) > 0)
        .map((t) => ({ name: t.situation, before: t.units_shipped as number, after: t.units_demand as number })),
    [taxonomy],
  );
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { data: ['Recorded shipments (before)', 'Target demand (after)'] },
        grid: { top: SIZE.gridTop, left: 0 },
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.name), axisLabel: { width: SIZE.labelWidth, overflow: 'truncate', interval: 0 } },
        series: [
          { type: 'bar', name: 'Recorded shipments (before)', data: rows.map((r) => r.before), itemStyle: { color: colors.shipments }, barGap: SIZE.barGap },
          { type: 'bar', name: 'Target demand (after)', data: rows.map((r) => r.after), itemStyle: { color: colors.history } },
        ],
      }) as EChartsOption,
    [rows],
  );
  return (
    <Panel
      className={className}
      title="Units before and after cleaning"
      description="Only the situations where the training target differs from what shipped. Plain shipments are unchanged and left out."
    >
      <EChart option={option} label="Units shipped versus target demand for each situation that changed" className="h-96 w-full max-sm:h-80" />
    </Panel>
  );
}

function TaxonomyTable({ taxonomy }: { taxonomy: Taxon[] }) {
  const columns: Column<Taxon>[] = [
    { key: 'situation', header: 'Situation', value: (t) => t.situation },
    { key: 'role', header: 'Role', value: (t) => t.role },
    { key: 'rows', header: 'Rows', value: (t) => t.rows, render: (t) => formatInt(t.rows), numeric: true },
    { key: 'shipped', header: 'Units shipped', value: (t) => t.units_shipped, render: (t) => formatInt(t.units_shipped), numeric: true },
    { key: 'demand', header: 'Units as target', value: (t) => t.units_demand, render: (t) => formatInt(t.units_demand), numeric: true },
    { key: 'treatment', header: 'Treatment', value: (t) => t.treatment },
    {
      key: 'example',
      header: 'Example',
      value: (t) => (t.example_sku ? `${t.example_sku} ${t.example_region} ${t.example_date}: ${t.example_treatment}` : null),
    },
  ];
  return <DataTable caption="Target taxonomy" columns={columns} rows={taxonomy} csvName="data-health-taxonomy" rowKey={(t) => t.situation} />;
}

function IssuesTable({ issues }: { issues: Issue[] }) {
  const columns: Column<Issue>[] = [
    { key: 'file', header: 'Source file', value: (i) => i.file },
    { key: 'type', header: 'Issue type', value: (i) => i.issue_type },
    { key: 'rule', header: 'Rule', value: (i) => i.rule },
    { key: 'rows', header: 'Rows affected', value: (i) => i.rows_affected, render: (i) => formatInt(i.rows_affected), numeric: true },
    { key: 'action', header: 'Action', value: (i) => i.action },
    { key: 'before', header: 'Before', value: (i) => i.before },
    { key: 'after', header: 'After', value: (i) => i.after },
    { key: 'detail', header: 'Detail', value: (i) => i.detail },
  ];
  return <DataTable caption="Issues by type and source file" columns={columns} rows={issues} csvName="data-health-issues" rowKey={(i, n) => `${i.file}-${i.rule}-${i.issue_type}-${n}`} />;
}

function RuledOut({ dh }: { dh: DataHealth }) {
  const rows = useMemo(() => tableObjects<{ check: string; test_used: string; result: string; verdict: string; status: string }>(dh.ruled_out), [dh.ruled_out]);
  const columns: Column<(typeof rows)[number]>[] = [
    { key: 'check', header: 'Check', value: (r) => r.check },
    { key: 'test', header: 'Test used', value: (r) => r.test_used },
    { key: 'result', header: 'Result', value: (r) => r.result },
    { key: 'verdict', header: 'Verdict', value: (r) => r.verdict },
    { key: 'status', header: 'Status', value: (r) => r.status },
  ];
  return <DataTable caption="Checked and ruled out" columns={columns} rows={rows} csvName="data-health-ruled-out" rowKey={(r) => r.check} />;
}

function Fig({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-caption text-ink-2">{label}</dt>
      <dd className="text-body font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function OpenCard({ title, figures, why, children, className }: { title: string; figures: [string, string][]; why: string; children?: React.ReactNode; className?: string }) {
  return (
    <article data-panel="default" className={cn('group/panel flex min-w-0 flex-col gap-2 rounded-panel border border-rule/70 bg-surface p-4 shadow-card', className)}>
      <header className="flex items-start justify-between gap-2">
        <h3 className="text-section font-semibold">{title}</h3>
        <span className="shrink-0 text-caption text-ink-2">Open</span>
      </header>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1">{figures.map(([l, v]) => <Fig key={l} label={l} value={v} />)}</dl>
      <p className="text-label text-ink-2">{why}</p>
      {children}
    </article>
  );
}

/** A closed table inside an open-item card: the card grows to the table's height and the cards below it move with it. */
function Detail({ summary, children }: { summary: string; children: React.ReactNode }) {
  return (
    <Disclosure summary={summary} className="-ml-1.5" buttonClassName="font-medium text-history" bodyClassName="pt-2">
      {children}
    </Disclosure>
  );
}

function OpenItems({ dh }: { dh: DataHealth }) {
  const d = dh.open_items.detail;
  const region = useMemo(() => tableObjects<Record<string, string | number | boolean | null>>(dh.open_items.recoverable_regions), [dh.open_items.recoverable_regions]);
  const missing = useMemo(() => tableObjects<Record<string, string | number | boolean | null>>(dh.open_items.stockout_months_missing_from_file), [dh.open_items.stockout_months_missing_from_file]);
  const price = useMemo(() => tableObjects<Record<string, string | number | boolean | null>>(dh.open_items.europe_price), [dh.open_items.europe_price]);
  const generic = (rows: Record<string, string | number | boolean | null>[], name: string, columns: string[]) => {
    const cols: Column<Record<string, string | number | boolean | null>>[] = columns.map((c) => ({
      key: c,
      header: c.replace(/_/g, ' '),
      value: (r) => (typeof r[c] === 'boolean' ? (r[c] ? 'Yes' : 'No') : (r[c] as string | number | null)),
      numeric: typeof rows[0]?.[c] === 'number',
    }));
    return <DataTable caption={name} columns={cols} rows={rows} csvName={name.toLowerCase().replace(/\W+/g, '-')} />;
  };
  return (
    <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2 2xl:grid-cols-3">
      <OpenCard
        title={`${formatInt(d.recoverable_regions.unresolved_rows)} rows with a recoverable region`}
        figures={[
          ['Units in those rows', formatInt(d.recoverable_regions.units)],
          ['Before the series starts', formatInt(d.recoverable_regions.rows_before_series_start)],
          ['After the series ends', formatInt(d.recoverable_regions.rows_after_series_end)],
        ]}
        why={d.recoverable_regions.why_not_applied}
      >
        <Detail summary="Show the rows">{generic(region, 'Recoverable regions', ['Date', 'SKU_ID', 'Region_unique_match', 'Customer_Name', 'Sales_Channel', 'units'])}</Detail>
      </OpenCard>

      <OpenCard
        title={`${formatInt(d.stockout_months_missing.rows_prior_month_missing_in_file)} stockout months missing from the stockout file`}
        figures={[
          ['Rows with a backorder carried in', formatInt(d.stockout_months_missing.rows_with_carried_in)],
          ['Share of those rows', formatPct(d.stockout_months_missing.share_of_carried_in_rows)],
          ['Carried-in units in these rows', formatInt(d.stockout_months_missing.carried_in_units_in_those_rows)],
          ['Carried-in units in total', formatInt(d.stockout_months_missing.carried_in_units_total)],
        ]}
        why={d.stockout_months_missing.reading}
      >
        <Detail summary="Show the months">{generic(missing, 'Stockout months missing from the file', ['Date', 'SKU_ID', 'Region', 'Carried_In_Units', 'Shipped_Units', 'Reason', 'prior_month'])}</Detail>
      </OpenCard>

      <OpenCard
        title="EU Direct OEM price below list"
        figures={[
          ['Months', `${formatMonthLabel(d.europe_oem_price.first_month)} to ${formatMonthLabel(d.europe_oem_price.last_month)}`],
          ['Rows', formatInt(d.europe_oem_price.rows_in_audit_log)],
          ['Recorded vs list price', formatPct(d.europe_oem_price.recorded_over_list)],
          ['Revenue difference', formatUsd(d.europe_oem_price.revenue_difference_usd)],
          ['Units changed', formatInt(d.europe_oem_price.units_changed)],
        ]}
        why={d.europe_oem_price.why}
      >
        <Detail summary="Show the rows">{generic(price, 'Europe OEM price rows', ['period', 'SKU', 'Reg', 'Sales_Channel', 'u', 'p', 'ref_price', 'rev'])}</Detail>
      </OpenCard>

      <OpenCard
        title="Unlisted ELA stockouts are an assumption"
        figures={[
          ['Months', `${formatMonthLabel(d.unlisted_ela_estimate.first_month)} to ${formatMonthLabel(d.unlisted_ela_estimate.last_month)}`],
          ['Rows estimated', formatInt(d.unlisted_ela_estimate.rows)],
          ['Units added', formatInt(d.unlisted_ela_estimate.units)],
          ['Error on listed rows', formatPct(d.unlisted_ela_estimate.validation_row_wape_on_hidden_listed_rows)],
          ['Error on the extension', formatPct(d.unlisted_ela_estimate.extension_overall_wape)],
          ['Can it be tested?', d.unlisted_ela_estimate.testable ? 'Yes' : 'No'],
        ]}
        why={d.unlisted_ela_estimate.why_untestable}
      />

      <OpenCard
        title="One-off order cap"
        figures={[
          ['Cells capped', formatInt(d.oneoff_cap.cells)],
          ['Units capped out', formatInt(d.oneoff_cap.units_capped_out)],
          ['Effect on forecast total', formatPct(d.oneoff_cap.change_pct, 'percent')],
          ['Units', formatInt(d.oneoff_cap.change_units)],
        ]}
        why={`${d.oneoff_cap.rule}. ${d.oneoff_cap.method}.`}
      />

      <OpenCard
        title="Off-phase imputation of lost rows"
        figures={[
          ['Lost rows imputed', formatInt(d.off_phase_lost_rows.lost_rows)],
          ['Off the ordering cycle', formatInt(d.off_phase_lost_rows.off_phase_rows)],
          ['Share of imputed units', formatPct(d.off_phase_lost_rows.share_of_imputed_units)],
          ['If set to zero instead', formatPct(d.lost_row_vs_zero.change_pct, 'percent')],
        ]}
        why={d.off_phase_lost_rows.why_not_changed}
      />
    </div>
  );
}
