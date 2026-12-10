'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { DataTable, type Column } from '@/components/DataTable';
import { EChart } from '@/components/EChart';
import { Insight } from '@/components/Insight';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Note } from '@/components/Note';
import { Panel } from '@/components/Panel';
import { ShareBar } from '@/components/charts/ShareBar';
import { config } from '@/config';
import { colors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { tableObjects, type Table } from '@/lib/dataTypes';
import { formatInt, formatMonthLabel, formatPct, formatUsd } from '@/lib/format';
import { TablesPanel, type TableChoice } from '@/components/TablesPanel';
import { FilterNote, Gate } from './common';
import { SIZE } from './consts';

type Cell = string | number | null;

interface DataHealth {
  issues: Table;
  by_file: Table;
  total_rules: Record<string, string>;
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
  /** Table sizes and status counts (raw rows, clean sales rows, series-month status): rows of the report that are not problems found in a file. */
  is_total: boolean;
}

interface FileHealth {
  file: string;
  checks_run: number;
  issues_found: number;
  rows_affected: number;
  issue_types: string[];
  audit_rows_changed: number;
}

/** Issue types named in a cell of the by-file table before it says "and more". */
const TYPES_SHOWN = 3; // check-numbers: allow layout constant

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

const SECTIONS = [
  { id: 'overview', label: 'Overview' },
  { id: 'files', label: 'By source file' },
  { id: 'treatment', label: 'Treatment' },
  { id: 'tables', label: 'Tables' },
] as const;

export function DataHealthView() {
  const state = useJson<DataHealth>('data_health');
  return (
    <PageFrame
      title="Data health"
      insight={<Insight view="data_health" scope="always" />}
      note={<FilterNote>Filters do not apply: this page describes the whole dataset.</FilterNote>}
      sections={SECTIONS}
    >
      <Gate loading={!state.data} error={state.error} what="the data health tables">
        {state.data ? <Body dh={state.data} /> : null}
      </Gate>
    </PageFrame>
  );
}

function Body({ dh }: { dh: DataHealth }) {
  const issues = useMemo(() => tableObjects<Issue>(dh.issues), [dh.issues]);
  const byFile = useMemo(() => tableObjects<FileHealth>(dh.by_file), [dh.by_file]);
  const taxonomy = useMemo(() => tableObjects<Taxon>(dh.taxonomy), [dh.taxonomy]);
  const repairs = useMemo(() => tableObjects<{ repair: string; rows: number }>(dh.unit_repairs), [dh.unit_repairs]);

  const shares = useMemo(() => {
    const sums: Record<Bucket, number> = { plain: 0, stop: 0, reconstructed: 0, excluded: 0, uncertain: 0 };
    const units: Record<Bucket, number> = { plain: 0, stop: 0, reconstructed: 0, excluded: 0, uncertain: 0 };
    let corrected = 0;
    for (const t of taxonomy) {
      const b = BUCKET[t.situation];
      if (b) {
        sums[b] += t.rows;
        units[b] += t.units_demand ?? 0;
      }
      if (CORRECTED_OVERLAYS.includes(t.situation)) corrected += t.rows;
    }
    const recovered = repairs.find((r) => r.repair === 'recovered_from_revenue')?.rows ?? 0;
    corrected += recovered;
    const total = sums.plain + sums.stop + sums.reconstructed + sums.excluded + sums.uncertain;
    return { sums, units, corrected, total, recovered };
  }, [taxonomy, repairs]);

  const decisions = shares.sums.stop + shares.sums.reconstructed + shares.sums.excluded + shares.sums.uncertain;

  return (
    <>
      <Section id="overview" title="Overview" description="What the cleaning changed, and where the problems were.">
        <div className={`${kpiGrid} lg:grid-cols-4`}>
          <KpiTile label="Corrected in place" value={formatInt(shares.corrected)} detail={`${formatPct(shares.corrected / shares.total)} of rows: sign, scale, recovered units`} />
          <KpiTile label="Demand reconstructed" value={formatInt(shares.sums.reconstructed)} detail={`${formatPct(shares.sums.reconstructed / shares.total)} of rows: stockouts and backorders`} />
          <KpiTile label="Left out of the target" value={formatInt(shares.sums.excluded)} detail={`${formatPct(shares.sums.excluded / shares.total)} of rows: lost rows and ERP gap`} />
          <KpiTile label="Still uncertain" value={formatInt(shares.sums.uncertain)} detail={`${formatPct(shares.sums.uncertain / shares.total)} of rows: estimated stockouts`} tone="risk" />
        </div>
        <IssuesChart issues={issues} />
      </Section>

      <Section id="files" title="Issues by source file" description="What the checks found in each input file.">
        <FilesPanel files={byFile} totals={Object.values(dh.total_rules)} />
      </Section>

      <Section id="treatment" title="Treatment" description="How the rows were treated, and what that did to the units.">
        <CardGrid>
          <SharesPanel shares={shares} decisions={decisions} panelRows={dh.summary.taxonomy.panel_rows} />
          <UnitsBeforeAfter taxonomy={taxonomy} />
        </CardGrid>
      </Section>

      <Section id="tables" title="Tables" description="The full tables behind the figures above, one at a time.">
        <TablesPanel label="Table" tables={tableChoices(dh, taxonomy, issues)} />
      </Section>
    </>
  );
}

function IssuesChart({ issues }: { issues: Issue[] }) {
  const { rows, files } = useMemo(() => {
    const real = issues.filter((i) => !i.is_total);
    const files = [...new Set(real.filter((i) => i.rows_affected > 0).map((i) => i.file))];
    const rows = real
      .filter((i) => i.rows_affected > 0)
      .sort((a, b) => b.rows_affected - a.rows_affected)
      .slice(0, config.chart.barsMax);
    return { rows, files };
  }, [issues]);
  const option = useMemo<EChartsOption>(
    () =>
      ({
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
        // the same gutter on all four sides, so the labels on the left and the plot on the right sit evenly in the card
        grid: { left: SIZE.gridSmall / 2, right: SIZE.gridSmall / 2, top: SIZE.gridSmall / 2, bottom: SIZE.gridSmall / 2 },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.issue_type), axisLabel: { interval: 0 } },
        series: [
          {
            type: 'bar',
            name: 'Rows affected',
            data: rows.map((r) => ({ value: r.rows_affected, itemStyle: { color: colors.history } })),
          },
        ],
      }) as EChartsOption,
    [rows],
  );
  return (
    <Panel
      variant="primary"
      title="Where the problems were"
      description={`The ${formatInt(rows.length)} largest issue types by rows affected, found in ${formatInt(files.length)} source files. Table sizes are not issues and are left out.`}
      hint="Hover a bar for the file, rule and action. Only the largest issue types are drawn; every issue is in the tables below."
    >
      <EChart option={option} label="Rows affected by issue type, largest first" size={{ bars: rows.length }} />
    </Panel>
  );
}

function FilesPanel({ files, totals }: { files: FileHealth[]; totals: string[] }) {
  const columns: Column<FileHealth>[] = [
    { key: 'file', header: 'Source file', value: (f) => f.file },
    { key: 'checks', header: 'Checks run', value: (f) => f.checks_run, render: (f) => formatInt(f.checks_run), numeric: true },
    { key: 'found', header: 'Issues found', value: (f) => f.issues_found, render: (f) => formatInt(f.issues_found), numeric: true },
    { key: 'rows', header: 'Rows affected', value: (f) => f.rows_affected, render: (f) => formatInt(f.rows_affected), numeric: true },
    {
      key: 'types',
      header: 'Issue types',
      value: (f) => (f.issue_types.length ? f.issue_types.join('; ') : 'None found'),
      render: (f) =>
        f.issue_types.length
          ? `${f.issue_types.slice(0, TYPES_SHOWN).join('; ')}${f.issue_types.length > TYPES_SHOWN ? `; and ${formatInt(f.issue_types.length - TYPES_SHOWN)} more` : ''}`
          : 'None found',
    },
    { key: 'audit', header: 'Rows changed (audit log)', value: (f) => f.audit_rows_changed, render: (f) => formatInt(f.audit_rows_changed), numeric: true },
  ];
  const unlogged = files.filter((f) => f.audit_rows_changed === 0).map((f) => f.file);
  return (
    <Panel
      title="Issues by source file"
      description="One row per input file: issues found, rows affected, the types, and rows changed in the audit log."
      hint="Issues found counts the checks that touched at least one row. Rows affected adds those rows up, so a row hit by two checks is counted twice. Rows changed is the number of audit log lines for that file."
    >
      <div data-testid="issues-by-file">
        <DataTable caption="Issues by source file" columns={columns} rows={files} csvName="data-health-by-file" rowKey={(f) => f.file} />
      </div>
      <Note tone="neutral" className="mt-3">
        {unlogged.length ? `The audit log holds no row changes for ${unlogged.join(', ')}. ` : ''}Rows changed are not split by issue type: the audit log is counted by rule, and one rule can cover several issue types. Left out as table sizes, not issues: {totals.join(', ')}.
      </Note>
    </Panel>
  );
}

function SharesPanel({
  shares,
  decisions,
  panelRows,
}: {
  shares: { sums: Record<Bucket, number>; units: Record<Bucket, number>; corrected: number; total: number; recovered: number };
  decisions: number;
  panelRows: number;
}) {
  const parts = [
    { name: 'Plain: shipped as recorded or a real zero month', value: shares.sums.plain, units: shares.units.plain, color: colors.shipments },
    { name: 'Genuine stop (lost account)', value: shares.sums.stop, units: shares.units.stop, color: colors.ink3 },
    { name: 'Reconstructed demand', value: shares.sums.reconstructed, units: shares.units.reconstructed, color: colors.history },
    { name: 'Left out of the target', value: shares.sums.excluded, units: shares.units.excluded, color: colors.scenario },
    { name: 'Still uncertain', value: shares.sums.uncertain, units: shares.units.uncertain, color: colors.risk },
  ];
  const totalUnits = parts.reduce((a, p) => a + p.units, 0);
  return (
    <Panel
      title="Share of rows by treatment"
      description={`${formatPct(decisions / shares.total)} of ${formatInt(panelRows)} product-region-months needed a decision.`}
      hint={
        <p>
          Plain rows are the stored categories observed shipment plus observed zero month. Corrected in place ({formatInt(shares.corrected)} rows: sign, scale and {formatInt(shares.recovered)} unit counts recovered from revenue) are repairs on top of these rows, not a separate slice, so they are not added again here. Each row of the history lands in one bucket. Corrected rows had a wrong value fixed from revenue, sign or scale; they stay in the bucket they were in and are not a bucket of their own. Reconstructed rows had a stockout or backorder added back so demand is not understated. Left-out rows have no usable value and are skipped in training. Uncertain rows are estimates that could not be checked against a listed value.
        </p>
      }
    >
      <div data-fill="" className="flex grow flex-col justify-between gap-3">
        <ShareBar parts={parts} />
        <table className="w-full border-collapse text-callout tabular-nums">
          <caption className="sr-only">Rows, share and target units by treatment</caption>
          <thead>
            <tr className="text-footnote text-ink-2">
              <th scope="col" className="pb-1 text-left font-medium">Treatment</th>
              <th scope="col" className="pb-1 text-right font-medium">Rows</th>
              <th scope="col" className="w-16 pb-1 text-right font-medium">Share</th>
              <th scope="col" className="pb-1 pl-3 text-right font-medium">Target units</th>
            </tr>
          </thead>
          <tbody>
            {parts.map((p) => (
              <tr key={p.name} className="border-t border-rule">
                <td className="py-1.5 pr-2">
                  <span aria-hidden className="mr-2 inline-block size-3 rounded-sm align-middle" style={{ background: p.color }} />
                  {p.name}
                </td>
                <td className="py-1.5 text-right font-semibold">{formatInt(p.value)}</td>
                <td className="w-16 py-1.5 text-right text-ink-2">{formatPct(p.value / shares.total)}</td>
                <td className="py-1.5 pl-3 text-right text-ink-2">{formatInt(p.units)}</td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t border-rule-strong font-semibold">
              <td className="py-1.5 pr-2">All rows</td>
              <td className="py-1.5 text-right">{formatInt(shares.total)}</td>
              <td className="w-16 py-1.5 text-right">{formatPct(1)}</td>
              <td className="py-1.5 pl-3 text-right">{formatInt(totalUnits)}</td>
            </tr>
          </tfoot>
        </table>
        <p className="border-t border-rule pt-2 text-callout text-ink-2">
          Of these rows, {formatInt(shares.corrected)} were corrected in place ({formatPct(shares.corrected / shares.total)}): sign, scale and recovered unit counts.
        </p>
      </div>
    </Panel>
  );
}

function UnitsBeforeAfter({ taxonomy }: { taxonomy: Taxon[] }) {
  const rows = useMemo(
    () =>
      taxonomy
        .filter((t) => t.units_shipped != null && t.units_demand != null && Math.abs(t.units_demand - t.units_shipped) > 0)
        .map((t) => ({ name: t.situation, before: t.units_shipped as number, after: t.units_demand as number }))
        .sort((a, b) => Math.abs(b.after - b.before) - Math.abs(a.after - a.before))
        .slice(0, config.chart.barsMax),
    [taxonomy],
  );
  const option = useMemo<EChartsOption>(
    () =>
      ({
        legend: { data: ['Recorded shipments (before)', 'Target demand (after)'] },
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, confine: true, valueFormatter: (v: number) => `${formatInt(v)} units` },
        xAxis: { type: 'value', axisLabel: { hideOverlap: true, formatter: (v: number) => formatInt(v) } },
        yAxis: { type: 'category', inverse: true, data: rows.map((r) => r.name), axisLabel: { interval: 0 } },
        series: [
          { type: 'bar', name: 'Recorded shipments (before)', data: rows.map((r) => r.before), itemStyle: { color: colors.shipments } },
          { type: 'bar', name: 'Target demand (after)', data: rows.map((r) => r.after), itemStyle: { color: colors.history } },
        ],
      }) as EChartsOption,
    [rows],
  );
  return (
    <Panel
      title="Units before and after cleaning"
      description="Only the situations where the training target differs from what shipped."
      hint="Plain shipments are unchanged by the cleaning and are left out. The largest changes are drawn; the taxonomy table lists every situation."
    >
      <EChart option={option} label="Units shipped versus target demand for each situation that changed" size={{ bars: rows.length }} />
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
    { key: 'counts', header: 'Counted as', value: (i) => (i.is_total ? 'Table size, not an issue' : 'Issue') },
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

type Rec = Record<string, string | number | boolean | null>;

/** A table of rows the open items point at: every column of the export, named in plain words. */
function GenericTable({ rows, name, columns }: { rows: Rec[]; name: string; columns: string[] }) {
  const cols: Column<Rec>[] = columns.map((c) => ({
    key: c,
    header: c.replace(/_/g, ' '),
    value: (r) => (typeof r[c] === 'boolean' ? (r[c] ? 'Yes' : 'No') : (r[c] as string | number | null)),
    numeric: typeof rows[0]?.[c] === 'number',
  }));
  return <DataTable caption={name} columns={cols} rows={rows} csvName={name.toLowerCase().replace(/\W+/g, '-')} />;
}

/** One open item as a table row: what it is, what was measured, and why it was left as it is. */
interface OpenRow {
  item: string;
  measured: string;
  why: string;
}

function openRows(d: DataHealth['open_items']['detail']): OpenRow[] {
  const f = (pairs: [string, string][]) => pairs.map(([l, v]) => `${l}: ${v}`).join('; ');
  return [
    {
      item: `${formatInt(d.recoverable_regions.unresolved_rows)} rows with a recoverable region`,
      measured: f([
        ['Units in those rows', formatInt(d.recoverable_regions.units)],
        ['Before the series starts', formatInt(d.recoverable_regions.rows_before_series_start)],
        ['After the series ends', formatInt(d.recoverable_regions.rows_after_series_end)],
      ]),
      why: d.recoverable_regions.why_not_applied,
    },
    {
      item: `${formatInt(d.stockout_months_missing.rows_prior_month_missing_in_file)} stockout months missing from the stockout file`,
      measured: f([
        ['Rows with a backorder carried in', formatInt(d.stockout_months_missing.rows_with_carried_in)],
        ['Share of those rows', formatPct(d.stockout_months_missing.share_of_carried_in_rows)],
        ['Carried-in units in these rows', formatInt(d.stockout_months_missing.carried_in_units_in_those_rows)],
        ['Carried-in units in total', formatInt(d.stockout_months_missing.carried_in_units_total)],
      ]),
      why: d.stockout_months_missing.reading,
    },
    {
      item: 'EU Direct OEM price below list',
      measured: f([
        ['Months', `${formatMonthLabel(d.europe_oem_price.first_month)} to ${formatMonthLabel(d.europe_oem_price.last_month)}`],
        ['Rows', formatInt(d.europe_oem_price.rows_in_audit_log)],
        ['Recorded vs list price', formatPct(d.europe_oem_price.recorded_over_list)],
        ['Revenue difference', formatUsd(d.europe_oem_price.revenue_difference_usd)],
        ['Units changed', formatInt(d.europe_oem_price.units_changed)],
      ]),
      why: d.europe_oem_price.why,
    },
    {
      item: 'Unlisted ELA stockouts are an assumption',
      measured: f([
        ['Months', `${formatMonthLabel(d.unlisted_ela_estimate.first_month)} to ${formatMonthLabel(d.unlisted_ela_estimate.last_month)}`],
        ['Rows estimated', formatInt(d.unlisted_ela_estimate.rows)],
        ['Units added', formatInt(d.unlisted_ela_estimate.units)],
        ['Error on listed rows', formatPct(d.unlisted_ela_estimate.validation_row_wape_on_hidden_listed_rows)],
        ['Error on the extension', formatPct(d.unlisted_ela_estimate.extension_overall_wape)],
        ['Can it be tested?', d.unlisted_ela_estimate.testable ? 'Yes' : 'No'],
      ]),
      why: d.unlisted_ela_estimate.why_untestable,
    },
    {
      item: 'One-off order cap',
      measured: f([
        ['Cells capped', formatInt(d.oneoff_cap.cells)],
        ['Units capped out', formatInt(d.oneoff_cap.units_capped_out)],
        ['Effect on forecast total', formatPct(d.oneoff_cap.change_pct, 'percent')],
        ['Units', formatInt(d.oneoff_cap.change_units)],
      ]),
      why: `${d.oneoff_cap.rule}. ${d.oneoff_cap.method}.`,
    },
    {
      item: 'Off-phase imputation of lost rows',
      measured: f([
        ['Lost rows imputed', formatInt(d.off_phase_lost_rows.lost_rows)],
        ['Off the ordering cycle', formatInt(d.off_phase_lost_rows.off_phase_rows)],
        ['Share of imputed units', formatPct(d.off_phase_lost_rows.share_of_imputed_units)],
        ['If set to zero instead', formatPct(d.lost_row_vs_zero.change_pct, 'percent')],
      ]),
      why: d.off_phase_lost_rows.why_not_changed,
    },
  ];
}

function OpenItemsTable({ rows }: { rows: OpenRow[] }) {
  const columns: Column<OpenRow>[] = [
    { key: 'item', header: 'Open item', value: (r) => r.item },
    { key: 'measured', header: 'What was measured', value: (r) => r.measured },
    { key: 'why', header: 'Why it was left as it is', value: (r) => r.why },
  ];
  return <DataTable caption="Open items" columns={columns} rows={rows} csvName="data-health-open-items" rowKey={(r) => r.item} />;
}

/** The seven tables of the page, for the one "Tables" card: the open items (known, measured and left as they are), the three full checks, and the rows the open items point at. */
function tableChoices(dh: DataHealth, taxonomy: Taxon[], issues: Issue[]): TableChoice[] {
  const region = tableObjects<Rec>(dh.open_items.recoverable_regions);
  const missing = tableObjects<Rec>(dh.open_items.stockout_months_missing_from_file);
  const price = tableObjects<Rec>(dh.open_items.europe_price);
  const open = openRows(dh.open_items.detail);
  return [
    {
      id: 'open',
      label: 'Open items',
      title: `Open items (${formatInt(open.length)})`,
      description: 'Known, measured and left as they are.',
      hint: 'Each row is a check that found something and was not applied to the data, with what was measured and why.',
      render: () => <OpenItemsTable rows={open} />,
    },
    {
      id: 'taxonomy',
      label: 'Taxonomy',
      title: 'Target taxonomy: what each row became',
      description: 'Every product-region-month falls in exactly one partition row.',
      hint: 'Overlays are repairs or events on top of those rows.',
      render: () => <TaxonomyTable taxonomy={taxonomy} />,
    },
    {
      id: 'issues',
      label: 'Issues',
      title: 'Issues by type and source file',
      description: 'Every check the cleaning ran, with the rows it touched and what it did.',
      render: () => <IssuesTable issues={issues} />,
    },
    {
      id: 'ruled-out',
      label: 'Ruled out',
      title: 'Checked and ruled out',
      description: 'Hypotheses that were tested and did not hold, or were already handled.',
      hint: 'Nothing here changes the data.',
      render: () => <RuledOut dh={dh} />,
    },
    {
      id: 'regions',
      label: 'Regions',
      title: 'Rows with a recoverable region',
      description: 'The rows behind the first open item.',
      render: () => <GenericTable rows={region} name="Recoverable regions" columns={['Date', 'SKU_ID', 'Region_unique_match', 'Customer_Name', 'Sales_Channel', 'units']} />,
    },
    {
      id: 'missing',
      label: 'Missing months',
      title: 'Stockout months missing from the file',
      description: 'The rows behind the second open item.',
      render: () => <GenericTable rows={missing} name="Stockout months missing from the file" columns={['Date', 'SKU_ID', 'Region', 'Carried_In_Units', 'Shipped_Units', 'Reason', 'prior_month']} />,
    },
    {
      id: 'eu-price',
      label: 'EU price',
      title: 'EU Direct OEM price rows',
      description: 'The rows behind the third open item.',
      render: () => <GenericTable rows={price} name="Europe OEM price rows" columns={['period', 'SKU', 'Reg', 'Sales_Channel', 'u', 'p', 'ref_price', 'rev']} />,
    },
  ];
}
