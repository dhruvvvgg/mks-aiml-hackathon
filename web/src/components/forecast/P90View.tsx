'use client';

import { allows, valuesOf, type FilterState } from '@/lib/filters';
import { Note } from '@/components/Note';
import { useMemo } from 'react';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { TablesPanel } from '@/components/TablesPanel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { config } from '@/config';
import { colors, familyColors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { formatInt, formatPct, formatUsd } from '@/lib/format';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { BarCompare } from './BarCompare';
import { TimelineLines } from './TimelineLines';
import { Caption } from './cells';
import { records, sumAll, type Table } from './data';
import { useSelection } from './selection';

interface ExposureJson {
  note: string;
  money: Table;
  table: Table;
  summary: {
    p90_demand_exposure: { meaning: string; inputs_a_real_plan_needs: string[] };
    money: { cost_view_unit_costs: Record<string, number> };
  };
  cost_basis: { final: string; before_top_decile: string };
}
interface HierarchyJson {
  levels: Record<string, Record<string, Record<'p10' | 'p50' | 'p90' | 'revenue_p50_usd' | 'row_p90_sum', number[]>>>;
  months: string[];
  note: string;
}
interface Money {
  section: string;
  key: string;
  metric: string;
  value: number;
  unit: string;
  note: string;
}

const TOTAL = 'Total';
const fmtCost = (v: number | null | undefined) =>
  typeof v === 'number' ? v.toLocaleString(config.format.locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '-';
const PLAN_P50 = 'plan on P50';
const PLAN_P90 = 'plan on P90';

const SECTIONS = [
  { id: 'exposure', label: 'Exposure' },
  { id: 'where', label: 'Where it sits' },
  { id: 'tables', label: 'Tables' },
] as const;

export function P90View() {
  const sel = useSelection();
  const ex = useJson<ExposureJson>('p90_exposure');
  const hier = useJson<HierarchyJson>('hierarchy');

  return (
    <PageFrame
      title="P90 demand exposure"
      context={{
        monthsCovered: sel.manifest ? `${sel.manifest.forecast_start} to ${sel.manifest.forecast_end}` : null,
        seriesCount: sel.seriesCount,
        rows: sel.rows,
        reliable: sel.reliable,
        nonComparable: ['Revenue uses the latest list prices carried forward. Announced price rises are not applied, so revenue is not comparable with a year that has a price rise.'],
      }}
      insight={<Insights view="p90_exposure" reliable={sel.reliable} />}
      sections={SECTIONS}
    >
      <Loadable state={ex} what="P90 exposure">
        {(e) => (
          <>
            <Note tone="amber" title="This is demand exposure, not a procurement plan." hint={<p>{e.summary.p90_demand_exposure.meaning}</p>}>
              It is the high case; a real plan needs inputs that are not in this data.
            </Note>
            <Loadable state={hier} what="the forecast hierarchy">
              {(h) => <ExposureBody e={e} h={h} sel={sel} />}
            </Loadable>
          </>
        )}
      </Loadable>
    </PageFrame>
  );
}

function ExposureBody({ e, h, sel }: { e: ExposureJson; h: HierarchyJson; sel: ReturnType<typeof useSelection> }) {
  const money = useMemo(() => records<Money>(e.money), [e]);
  const level = sel.groupLevel;
  const node = level ? h.levels[level.file]?.[level.key] : undefined;
  const t = sel.timeline;
  const fcMonths = h.months;
  const p50Sum = node ? sumAll(node.p50) : null;
  const p90Sum = node ? sumAll(node.p90) : null;
  const revenue = node ? sumAll(node.revenue_p50_usd) : null;
  const gap = p50Sum !== null && p90Sum !== null ? p90Sum - p50Sum : null;

  return (
    <>
      <Section id="exposure" title="Exposure" description="How far the high case (P90) sits above the central case (P50): the extra units to cover if demand lands high.">
      {!node ? (
        <EmptyState
          title="P90 exposure needs a total, family, region, channel, customer or family and region"
          hint="A P90 does not add up across rows, so a finer selection (a SKU, or a mix of channel and region) has no honest P90. Remove a filter to see it."
        />
      ) : (
        <div className={`${kpiGrid} lg:grid-cols-4`}>
          <KpiTile
            label="Central case (P50), units"
            value={formatInt(p50Sum)}
            detail="Over the forecast window"
            footnote="Sum of whole-unit monthly P50 (rounded point forecasts), the same basis as Today. The demand explorer sums series files to one decimal and the accuracy page sums unrounded P50, so their totals differ slightly: rounding each series month adds up across thousands of series."
          />
          <KpiTile label="High case (P90), units" value={formatInt(p90Sum)} detail="Monthly P90s added up" />
          <KpiTile
            label="Extra demand to cover at P90"
            value={formatInt(gap)}
            detail={p50Sum ? `${formatPct((gap ?? 0) / p50Sum)} above P50` : undefined}
            tone="risk"
          />
          <KpiTile label="Revenue at P50" value={formatUsd(revenue)} detail="At the assumed list prices" />
        </div>
      )}

      {node && t ? (
        <Panel
          variant="primary"
          title="Future forecast: high case against central case by month"
          description={`${t.label}. The band is this group's own P10 to P90 interval.`}
        >
          <TimelineLines
            months={fcMonths}
            label={`P50 and P90 demand by forecast month for ${t.label}`}
            size="hero"
            band={{ name: 'P10 to P90', p10: node.p10, p90: node.p90 }}
            lines={[
              { name: 'P90 (high case)', data: node.p90, kind: 'plain', color: colors.scenario, dash: 'dashed' },
              { name: 'P50 (central case)', data: node.p50, kind: 'forecast' },
            ]}
          />
        </Panel>
      ) : null}
      </Section>

      <Section id="where" title="Where it sits" description="Exposure by family, what planning at P90 would have cost in the backtest, and what a real plan needs.">
        <CardGrid cols="three">
          <FamilyPanel part="chart" money={money} filterFamily={valuesOf(sel.filters, 'family')} />
          <CostPanel part="chart" money={money} basis={e.cost_basis} before={e.summary.money.cost_view_unit_costs} />
          <Panel title="What a real purchasing plan would also need" description="None of these are in the data, so this page stops at demand." footer={e.note}>
            <ul className="flex flex-col text-body">
              {e.summary.p90_demand_exposure.inputs_a_real_plan_needs.map((i) => (
                <li key={i} className="border-t border-rule py-2 first:border-t-0 first:pt-0">
                  {i}
                </li>
              ))}
            </ul>
          </Panel>
        </CardGrid>
      </Section>

      <Section id="tables" title="Tables" description="The tables behind the charts, to sort, search and download.">
        <TablesPanel
          tables={[
            {
              id: 'family',
              label: 'By family',
              title: 'Exposure by family',
              description: "Family P90s are the family's own interval; rows do not add up.",
              render: () => <FamilyPanel part="table" money={money} filterFamily={valuesOf(sel.filters, 'family')} />,
            },
            {
              id: 'cost',
              label: 'Planning cost',
              title: 'Planning cost at stated ratios',
              description: 'Scored on past forecasts, not the future.',
              render: () => <CostPanel part="table" money={money} basis={e.cost_basis} before={e.summary.money.cost_view_unit_costs} />,
            },
            {
              id: 'detail',
              label: 'Family, region, month',
              title: 'Detail: family, region and month',
              description: 'High-case demand per cell of the plan grid.',
              hint: 'Do not add the P90 column across rows or months.',
              render: () => <DetailTable e={e} filters={sel.filters} />,
            },
          ]}
        />
      </Section>
    </>
  );
}

function FamilyPanel({ part, money, filterFamily }: { part: 'chart' | 'table'; money: Money[]; filterFamily?: string[] }) {
  const families = Array.from(new Set(money.filter((m) => m.section === 'revenue' && m.key !== TOTAL).map((m) => m.key)));
  const get = (key: string, metric: string) => money.find((m) => m.section === 'revenue' && m.key === key && m.metric === metric)?.value ?? null;
  const rows = families.map((f) => {
    const p50 = get(f, 'units_p50');
    const p90 = get(f, 'units_p90_hierarchy_month_sum');
    return {
      family: f,
      p50,
      p90,
      gap: p50 !== null && p90 !== null ? p90 - p50 : null,
      share: p50 && p90 !== null ? (p90 - p50) / p50 : null,
      rev: get(f, 'revenue_p50_usd'),
      revGap: get(f, 'revenue_p90_minus_p50_hierarchy_usd'),
    };
  });
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'f', header: 'Family', value: (r) => r.family, render: (r) => <span className={filterFamily?.includes(r.family) ? 'font-semibold' : undefined}>{r.family}{filterFamily?.includes(r.family) ? ' (selected)' : ''}</span> },
    { key: 'p50', header: 'P50 units', numeric: true, value: (r) => r.p50, render: (r) => formatInt(r.p50) },
    { key: 'p90', header: 'P90 units (monthly sum)', numeric: true, value: (r) => r.p90, render: (r) => formatInt(r.p90) },
    { key: 'gap', header: 'Extra units at P90', numeric: true, value: (r) => r.gap, render: (r) => formatInt(r.gap) },
    { key: 'share', header: 'Above P50', numeric: true, value: (r) => r.share, render: (r) => formatPct(r.share) },
    { key: 'rev', header: 'Revenue at P50', numeric: true, value: (r) => r.rev, render: (r) => formatUsd(r.rev) },
    { key: 'rg', header: 'Revenue, P90 minus P50', numeric: true, value: (r) => r.revGap, render: (r) => formatUsd(r.revGap) },
  ];
  if (part === 'table') {
    return (
      <div className="flex flex-col gap-3">
        <DataTable caption="P90 exposure by family" columns={cols} rows={rows} csvName="p90_exposure_by_family" rowKey={(r) => r.family} />
        <Caption>
          Above P50 is the extra units at P90 as a share of P50. It is the same for every family because the aggregate range uses one ratio per level and horizon, applied to each family&apos;s P50 (source: outputs/aggregate_interval_ratios.parquet), so it does not rank families by risk.
        </Caption>
      </div>
    );
  }
  return (
    <Panel title="Where the exposure sits, by family" description="Extra units at P90 above P50, by family." footer="Each family uses its own range, so the bars add up to more than the all-series figure." hint="Family P90s come from the family's own interval, so rows do not add to the total.">
      <BarCompare
        categories={rows.map((r) => r.family)}
        highlight={filterFamily ?? []}
        format={(v) => formatInt(v)}
        label="Extra units at P90 above P50 by family"
        series={[{ name: 'Extra units at P90', data: rows.map((r) => r.gap), color: colors.history }]}
      />
    </Panel>
  );
}

function CostPanel({ part, money, basis, before }: { part: 'chart' | 'table'; money: Money[]; basis: ExposureJson['cost_basis']; before: Record<string, number> }) {
  const cost = money.filter((m) => m.section === 'cost_view');
  const ratios = Array.from(new Set(cost.map((m) => /cost_ratio_(\d+)$/.exec(m.metric)?.[1]).filter((x): x is string => Boolean(x))));
  const val = (plan: string, metric: string) => cost.find((m) => m.key === plan && m.metric === metric)?.value ?? null;
  const rows = ratios.map((r) => {
    const p50 = val(PLAN_P50, `cost_ratio_${r}`);
    const p90 = val(PLAN_P90, `cost_ratio_${r}`);
    const assumption = cost.find((m) => m.metric === `cost_ratio_${r}`)?.note ?? null;
    return { ratio: r, assumption, p50, p90, cheaper: p50 !== null && p90 !== null ? (p90 < p50 ? 'Plan on P90' : 'Plan on P50') : null };
  });
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'r', header: 'Shortage cost vs holding cost', value: (r) => Number(r.ratio), render: (r) => `${r.ratio} to 1` },
    { key: 'p50', header: 'Cost per actual unit, plan on P50', numeric: true, value: (r) => r.p50, render: (r) => fmtCost(r.p50) },
    { key: 'p90', header: 'Cost per actual unit, plan on P90', numeric: true, value: (r) => r.p90, render: (r) => fmtCost(r.p90) },
    { key: 'c', header: 'Lower cost', value: (r) => r.cheaper },
    { key: 'a', header: 'Assumption', value: (r) => r.assumption },
  ];
  const ratioTwo = ratios[0] ?? '';
  const short50 = val(PLAN_P50, 'shortage_units_per_actual_unit');
  const hold50 = val(PLAN_P50, 'holding_units_per_actual_unit');
  const short90 = val(PLAN_P90, 'shortage_units_per_actual_unit');
  const hold90 = val(PLAN_P90, 'holding_units_per_actual_unit');
  if (part === 'table') {
    return <DataTable caption="Planning cost at stated ratios" columns={cols} rows={rows} csvName="p90_planning_cost" rowKey={(r) => r.ratio} />;
  }
  return (
    <Panel
      title="Backtest: planning at P90 instead of P50"
      description="Scored on past forecasts, not the future. The ratios are assumptions."
      hint={
        <>
          <p>One unit of holding cost is the unit; no currency is in the data. Cost is measured in units of holding cost per actual unit. Lower is better.</p>
          <p>
            Plan on P90 in the table is {fmtCost(rows.find((r) => r.ratio === ratioTwo)?.p90)} at {ratioTwo} to 1: {basis.final} The same plan reads {fmtCost(before[`P90_r${ratioTwo}`])} at {ratioTwo} to 1 in the exported summary block and exposure table rows: {basis.before_top_decile}
          </p>
        </>
      }
      footer={`Planning at P50 left ${formatPct(short50)} of actual units short and ${formatPct(hold50)} over. Planning at P90 left ${formatPct(short90)} of actual units short and ${formatPct(hold90)} over.`}
    >
      <BarCompare
        categories={rows.map((r) => `${r.ratio} to 1`)}
        format={(v) => fmtCost(v)}
        label="Backtest planning cost per actual unit at each shortage-to-holding ratio"
        series={[
          { name: 'Plan on P50', data: rows.map((r) => r.p50), color: colors.history },
          { name: 'Plan on P90', data: rows.map((r) => r.p90), color: colors.scenario },
        ]}
      />
    </Panel>
  );
}

function DetailTable({ e, filters }: { e: ExposureJson; filters: FilterState }) {
  const all = useMemo(() => records<{ Family_Code: string; Region: string; Date: string; h: number; p10: number; p50: number; p90: number; coverage_80: number }>(e.table), [e]);
  const rows = all.filter((r) => allows(filters, 'family', r.Family_Code) && allows(filters, 'region', r.Region));
  const cols: Column<(typeof all)[number]>[] = [
    { key: 'f', header: 'Family', value: (r) => r.Family_Code },
    { key: 'r', header: 'Region', value: (r) => r.Region },
    { key: 'd', header: 'Month', value: (r) => r.Date },
    { key: 'p10', header: 'P10', numeric: true, value: (r) => r.p10, render: (r) => formatInt(r.p10) },
    { key: 'p50', header: 'P50', numeric: true, value: (r) => r.p50, render: (r) => formatInt(r.p50) },
    { key: 'p90', header: 'P90', numeric: true, value: (r) => r.p90, render: (r) => formatInt(r.p90) },
    { key: 'cov', header: 'Backtest coverage', numeric: true, value: (r) => r.coverage_80, render: (r) => formatPct(r.coverage_80) },
  ];
  return <DataTable caption="P90 demand exposure by family, region and month" columns={cols} rows={rows} csvName="p90_exposure_detail" emptyTitle="No family and region cells match these filters" emptyHint="Clear the channel, customer or SKU filter, or choose another region." rowKey={(r) => `${r.Family_Code}-${r.Region}-${r.Date}`} />;
}
