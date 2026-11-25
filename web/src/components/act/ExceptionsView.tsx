'use client';

import { useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { PageFrame } from '@/components/PageFrame';
import { PageGrid, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { EmptyState } from '@/components/EmptyState';
import { colors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { useFilters, type FilterState } from '@/lib/filters';
import { formatInt, formatMonthLabel, formatPct, formatUsd } from '@/lib/format';
import { cn } from '@/lib/utils';
import { Insights } from '@/components/forecast/insights';
import { Loadable } from '@/components/forecast/Loadable';
import { Segmented } from '@/components/forecast/Segmented';
import { BarCompare } from '@/components/forecast/BarCompare';
import { Caption } from '@/components/forecast/cells';
import { familyOfSku } from '@/components/forecast/series';
import { records, sumAll, type Manifest, type Table } from '@/components/forecast/data';
import { isReliable, resolveThresholds } from '@/lib/reliability';
import { ExceptionTable, SelectFilter, type ExColumn } from './ExceptionTable';

interface ActionsJson {
  actions: Table;
  dormant: Table;
  ev_drivers: Table;
  exception_list: Table;
  summary: { actions: { series_rows: number; confidence_counts: Record<string, number>; rules: { note: string; value_at_risk: string; confidence: string } } };
}
interface Action {
  series: string;
  row_type: string;
  customer: string;
  Family_Code: string;
  expected_demand_p50_19m: number;
  p90_19m_row_sum: number;
  risk_type: string;
  reasons_all: string;
  units_at_risk: number;
  value_at_risk_usd: number;
  suggested_action: string;
  owner: string;
  confidence: string;
  confidence_basis: string;
  rank: number;
}
interface Dormant {
  SKU_ID: string;
  Region: string;
  last_order: string;
  zero_months_at_origin: number;
  p50_sum: number;
  p90_sum: number;
  Family_Code: string;
  p90_revenue_usd: number;
  Customer_Name: string;
  status: string;
  reactivation_prob_upper95: number;
  resumed_cases: number;
  cases_n: number;
}
interface Flag {
  SKU_ID: string;
  Region: string;
  Family_Code: string;
  Customer_Name: string;
  reason: string;
  detail: string;
  forecast_19m_units: number;
  p90_minus_p50_units: number;
  units_at_risk: number;
  rank: number;
}
interface Driver {
  view: string;
  scenario: string | null;
  key_type: string;
  key: string;
  rank: number;
  units_last12: number | null;
  units_prior12: number | null;
  change: number | null;
  share_of_net_fall: number | null;
  base_units: number | null;
  scenario_units: number | null;
  diff_vs_base: number | null;
}

type Tab = 'actions' | 'dormant' | 'flags' | 'ev';

/** "PTC-005 | North America" gives its SKU and region. */
function splitSeries(series: string): { sku: string; region: string } | null {
  const [sku, region] = series.split(' | ');
  return region ? { sku, region } : null;
}

interface Where {
  sku?: string;
  region?: string;
  family?: string;
  customer?: string;
}
function inScope(w: Where, f: FilterState): boolean {
  if (f.family && w.family !== f.family) return false;
  if (f.sku && w.sku !== f.sku) return false;
  if (f.region && w.region !== f.region) return false;
  if (f.customer && w.customer !== f.customer) return false;
  return true;
}

const DOWNLOADS: Partial<Record<Tab, string>> = {
  actions: 'exceptions_actions.csv',
  dormant: 'dormant_accounts.csv',
  flags: 'exceptions_list.csv',
};

export function ExceptionsView() {
  const { filters } = useFilters();
  const params = useSearchParams();
  // ?series=<SKU | Region> (from the Today page) or ?sku=&region= mark a row; the series form carries no filters.
  const fromSeries = splitSeries(params.get('series') ?? '');
  const target: Where = fromSeries ?? { sku: filters.sku, region: filters.region };
  const data = useJson<ActionsJson>('actions');
  const manifest = useJson<Manifest>('manifest');
  const [tab, setTab] = useState<Tab | null>(null);
  const [limit, setLimit] = useState(true);
  const [owner, setOwner] = useState('');
  const [risk, setRisk] = useState('');
  const [conf, setConf] = useState('');
  const [reason, setReason] = useState('');
  const [view, setView] = useState('');

  const parsed = useMemo(() => {
    const d = data.data;
    if (!d) return null;
    return {
      actions: records<Action>(d.actions),
      dormant: records<Dormant>(d.dormant),
      flags: records<Flag>(d.exception_list),
      drivers: records<Driver>(d.ev_drivers),
    };
  }, [data.data]);

  const hasSelection = Boolean(target.sku);
  const scoped = Object.values(filters).some(Boolean);
  const apply = limit && scoped;

  const model = useMemo(() => {
    if (!parsed) return null;
    const whereAction = (r: Action): Where => ({ ...(splitSeries(r.series) ?? {}), family: r.Family_Code, customer: r.customer });
    const series = parsed.actions.filter((r) => r.row_type === 'series');
    const groups = parsed.actions.filter((r) => r.row_type !== 'series');
    const matchAction = (r: Action) => inScope(whereAction(r), filters);
    const matchDormant = (r: Dormant) => inScope({ sku: r.SKU_ID, region: r.Region, family: r.Family_Code, customer: r.Customer_Name }, filters);
    const matchFlag = (r: Flag) => inScope({ sku: r.SKU_ID, region: r.Region, family: r.Family_Code, customer: r.Customer_Name }, filters);
    const matchDriver = (r: Driver) =>
      inScope(
        {
          sku: r.key_type === 'SKU_ID' ? r.key : undefined,
          family: r.key_type === 'SKU_ID' ? familyOfSku(r.key) : undefined,
          customer: r.key_type === 'Customer_Name' ? r.key : undefined,
        },
        // A driver row names only a SKU or a customer, so only those filters can apply to it.
        { sku: filters.sku, family: filters.family, customer: filters.customer },
      ) || (r.key_type === 'SKU_ID' ? false : false);
    return { series, groups, matchAction, matchDormant, matchFlag, matchDriver, whereAction };
  }, [parsed, filters]);

  const counts = useMemo(() => {
    if (!parsed || !model) return null;
    return {
      actions: parsed.actions.filter((r) => r.row_type === 'series' && model.matchAction(r)).length,
      dormant: parsed.dormant.filter(model.matchDormant).length,
      flags: parsed.flags.filter(model.matchFlag).length,
      ev: parsed.drivers.filter(model.matchDriver).length,
    };
  }, [parsed, model]);

  const active: Tab = tab ?? (hasSelection && counts ? (counts.actions ? 'actions' : counts.flags ? 'flags' : counts.dormant ? 'dormant' : 'actions') : 'actions');

  const actionRows = useMemo(() => {
    if (!model) return [];
    const base = model.series.filter((r) => (apply ? model.matchAction(r) : true));
    return base.filter((r) => (!owner || r.owner === owner) && (!risk || r.risk_type === risk) && (!conf || r.confidence === conf));
  }, [model, apply, owner, risk, conf]);

  const matchedActions = model ? model.series.filter(model.matchAction) : [];
  const kpiRows = scoped ? matchedActions : (model?.series ?? []);
  const reliable = isReliable({ series: kpiRows.length }, resolveThresholds());

  return (
    <PageFrame
      title="Exception list"
      context={{
        monthsCovered: manifest.data ? `${formatMonthLabel(manifest.data.forecast_start)} to ${formatMonthLabel(manifest.data.forecast_end)}` : null,
        seriesCount: parsed ? kpiRows.length : null,
        rows: parsed ? kpiRows.length : null,
        reliable: parsed ? (scoped ? reliable : true) : null,
        nonComparable: filters.channel ? ['The channel filter does not apply here: exceptions are not stored by channel.'] : [],
      }}
      insight={<Insights view="exceptions" reliable={parsed && scoped ? reliable : null} />}
    >
      <Loadable state={data} what="the exception list">
        {(d) =>
          !parsed || !model || !counts ? null : (
            <>
              <div className={`${kpiGrid} lg:grid-cols-4`}>
                <KpiTile label="Series flagged for action" value={formatInt(kpiRows.length)} detail={scoped ? 'Matching your filters' : 'All series-level actions'} source="actions.json" />
                <KpiTile label="Value at risk" value={formatUsd(sumAll(kpiRows.map((r) => r.value_at_risk_usd)))} detail="Units at risk times assumed price" tone="risk" source="actions.json" />
                <KpiTile label="Units at risk" value={formatInt(sumAll(kpiRows.map((r) => r.units_at_risk)))} detail="Across the flagged series" source="actions.json" />
                <KpiTile
                  label="Low-confidence actions"
                  value={formatInt(kpiRows.filter((r) => r.confidence === 'low').length)}
                  detail={`${formatInt(kpiRows.filter((r) => r.confidence !== 'low').length)} medium or high`}
                  source="actions.json"
                />
              </div>

              <Panel
                variant="primary"
                title="Exceptions"
                description="Sortable, filterable and downloadable. The shared filters apply; the series in the URL is marked."
                actions={
                  scoped ? (
                    <label className="flex min-h-10 items-center gap-2 text-label max-lg:min-h-11">
                      <input type="checkbox" checked={limit} onChange={(e) => setLimit(e.target.checked)} className="size-4 accent-history" />
                      Only rows matching the filters
                    </label>
                  ) : null
                }
              >
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <Segmented
                    className="max-sm:overflow-x-auto"
                    label="Exception table"
                    value={active}
                    onChange={(v) => setTab(v)}
                    options={[
                      { value: 'actions', label: `Planner actions (${formatInt(apply ? counts.actions : model.series.length)})` },
                      { value: 'dormant', label: `Dormant accounts (${formatInt(apply ? counts.dormant : parsed.dormant.length)})` },
                      { value: 'flags', label: `All flags (${formatInt(apply ? counts.flags : parsed.flags.length)})` },
                      { value: 'ev', label: `EV drivers (${formatInt(apply ? counts.ev : parsed.drivers.length)})` },
                    ]}
                  />
                  {DOWNLOADS[active] ? (
                    <a href={`/data/download/${DOWNLOADS[active]}`} download className="inline-flex min-h-10 items-center text-label font-medium text-history underline max-lg:min-h-11">
                      Download the full file: {DOWNLOADS[active]}
                    </a>
                  ) : null}
                </div>

                <div className="min-h-[24rem]">
                {active === 'actions' ? (
                  <ActionsTable
                    rows={actionRows}
                    allRows={model.series}
                    owner={owner}
                    setOwner={setOwner}
                    risk={risk}
                    setRisk={setRisk}
                    conf={conf}
                    setConf={setConf}
                    target={target}
                  />
                ) : null}
                {active === 'dormant' ? <DormantTable rows={parsed.dormant.filter((r) => (apply ? model.matchDormant(r) : true))} target={target} /> : null}
                {active === 'flags' ? (
                  <FlagsTable
                    rows={parsed.flags.filter((r) => (apply ? model.matchFlag(r) : true)).filter((r) => !reason || r.reason === reason)}
                    all={parsed.flags}
                    target={target}
                    reason={reason}
                    setReason={setReason}
                  />
                ) : null}
                {active === 'ev' ? <DriversTable rows={parsed.drivers.filter((r) => (apply ? model.matchDriver(r) : true)).filter((r) => !view || r.view === view)} all={parsed.drivers} view={view} setView={setView} /> : null}
                </div>
              </Panel>

              <Section title="Where the value at risk sits" description="By owner and by kind of risk, from the series-level actions in view.">
                <PageGrid className="lg:grid-cols-2 xl:grid-cols-2">
                  <Panel title="Value at risk by owner" description="Who has to act, from the series-level actions in view.">
                    <GroupBars rows={kpiRows} by={(r) => r.owner} label="Value at risk by owner" />
                  </Panel>
                  <Panel title="Value at risk by risk type" description="What kind of risk it is. Group rows are left out so nothing is counted twice.">
                    <GroupBars rows={kpiRows} by={(r) => r.risk_type} label="Value at risk by risk type" />
                  </Panel>
                </PageGrid>
              </Section>

              <Panel variant="plain" title="Portfolio groups" description="Group rows cover many series at once. They overlap the series rows above, so never add the two together.">
                <div className="grid gap-3 md:grid-cols-3">
                  {model.groups.map((g) => (
                    <div key={g.series} className="min-w-0 rounded-panel border border-rule bg-paper p-3">
                      <p className="text-label font-semibold">{g.series}</p>
                      <p className="mt-1 text-label text-ink-2">{g.risk_type}</p>
                      <p className="mt-2 font-display text-section font-semibold tabular-nums text-risk">{formatUsd(g.value_at_risk_usd)}</p>
                      <p className="text-label tabular-nums text-ink-2">
                        {formatInt(g.units_at_risk)} units at risk. Owner: {g.owner}. Confidence: {g.confidence}.
                      </p>
                      <p className="mt-1 text-label text-ink-2">{g.suggested_action}</p>
                    </div>
                  ))}
                </div>
                <div className="mt-2 flex flex-col gap-1">
                  <Caption>{d.summary.actions.rules.value_at_risk}.</Caption>
                  <Caption>Confidence rule: {d.summary.actions.rules.confidence}.</Caption>
                </div>
              </Panel>
            </>
          )
        }
      </Loadable>
    </PageFrame>
  );
}

function GroupBars({ rows, by, label }: { rows: Action[]; by: (r: Action) => string; label: string }) {
  const names = Array.from(new Set(rows.map(by)));
  const totals = names.map((n) => ({ n, v: sumAll(rows.filter((r) => by(r) === n).map((r) => r.value_at_risk_usd)) })).sort((a, b) => b.v - a.v);
  if (totals.length === 0) return <EmptyState className="h-56" title="No actions in this selection" hint="Broaden the filters: clear the SKU or customer first." />;
  return (
    <BarCompare
      categories={totals.map((t) => t.n)}
      horizontal
      format={(v) => formatUsd(v)}
      label={label}
      className="h-56 w-full"
      worst="max"
      series={[{ name: 'Value at risk', data: totals.map((t) => t.v), color: colors.risk }]}
    />
  );
}

function ConfidenceTag({ c }: { c: string }) {
  return <span className={cn('rounded-control border px-1 text-caption', c === 'low' ? 'border-risk text-risk' : 'border-rule text-ink-2')}>{c}</span>;
}

function useMark(target: Where) {
  return (w: Where) => Boolean(target.sku) && w.sku === target.sku && (!target.region || w.region === target.region);
}

function ActionsTable({
  rows,
  allRows,
  target,
  owner,
  setOwner,
  risk,
  setRisk,
  conf,
  setConf,
}: {
  rows: Action[];
  allRows: Action[];
  target: Where;
  owner: string;
  setOwner: (v: string) => void;
  risk: string;
  setRisk: (v: string) => void;
  conf: string;
  setConf: (v: string) => void;
}) {
  const mark = useMark(target);
  const uniq = (f: (r: Action) => string) => Array.from(new Set(allRows.map(f))).sort();
  const cols: ExColumn<Action>[] = [
    { key: 'rank', header: 'Rank', numeric: true, value: (r) => r.rank, render: (r) => formatInt(r.rank) },
    { key: 'series', header: 'Series', value: (r) => r.series },
    { key: 'customer', header: 'Customer', value: (r) => r.customer },
    { key: 'risk', header: 'Risk type', value: (r) => r.risk_type },
    { key: 'owner', header: 'Owner', value: (r) => r.owner },
    { key: 'units', header: 'Units at risk', numeric: true, value: (r) => r.units_at_risk, render: (r) => formatInt(r.units_at_risk) },
    { key: 'val', header: 'Value at risk', numeric: true, value: (r) => r.value_at_risk_usd, render: (r) => formatUsd(r.value_at_risk_usd) },
    { key: 'conf', header: 'Confidence', value: (r) => r.confidence, render: (r) => <ConfidenceTag c={r.confidence} /> },
    { key: 'basis', header: 'Confidence basis', value: (r) => r.confidence_basis },
    { key: 'act', header: 'Suggested action', value: (r) => r.suggested_action, render: (r) => <span className="block min-w-64 max-w-md">{r.suggested_action}</span> },
  ];
  return (
    <ExceptionTable
      caption="Series-level planner actions"
      columns={cols}
      rows={rows}
      csvName="exceptions_actions_view"
      rowKey={(r) => `${r.series}-${r.rank}`}
      initialSort={{ key: 'rank', dir: 'asc' }}
      highlight={target.sku ? (r) => mark({ ...(splitSeries(r.series) ?? {}) }) : undefined}
      emptyTitle="No planner actions match these filters"
      emptyHint="Broaden the filters (clear the SKU, region or customer), or untick Only rows matching the filters. Other tabs may still list this series."
      toolbar={
        <>
          <SelectFilter label="Owner" value={owner} options={uniq((r) => r.owner)} onChange={setOwner} />
          <SelectFilter label="Risk type" value={risk} options={uniq((r) => r.risk_type)} onChange={setRisk} />
          <SelectFilter label="Confidence" value={conf} options={uniq((r) => r.confidence)} onChange={setConf} />
        </>
      }
    />
  );
}

function DormantTable({ rows, target }: { rows: Dormant[]; target: Where }) {
  const mark = useMark(target);
  const cols: ExColumn<Dormant>[] = [
    { key: 'sku', header: 'SKU', value: (r) => r.SKU_ID },
    { key: 'region', header: 'Region', value: (r) => r.Region },
    { key: 'cust', header: 'Customer', value: (r) => r.Customer_Name },
    { key: 'fam', header: 'Family', value: (r) => r.Family_Code },
    { key: 'status', header: 'Status', value: (r) => r.status },
    { key: 'last', header: 'Last order', value: (r) => r.last_order, render: (r) => formatMonthLabel(r.last_order) },
    { key: 'zero', header: 'Months without an order', numeric: true, value: (r) => r.zero_months_at_origin, render: (r) => formatInt(r.zero_months_at_origin) },
    { key: 'p50', header: 'P50 over the window', numeric: true, value: (r) => r.p50_sum, render: (r) => formatInt(r.p50_sum) },
    { key: 'p90', header: 'P90 if they return', numeric: true, value: (r) => r.p90_sum, render: (r) => formatInt(r.p90_sum) },
    { key: 'rev', header: 'Value at P90', numeric: true, value: (r) => r.p90_revenue_usd, render: (r) => formatUsd(r.p90_revenue_usd) },
    { key: 'prob', header: 'Chance of return, upper bound', numeric: true, value: (r) => r.reactivation_prob_upper95, render: (r) => formatPct(r.reactivation_prob_upper95) },
    { key: 'cases', header: 'Past cases that resumed', numeric: true, value: (r) => r.resumed_cases, render: (r) => `${formatInt(r.resumed_cases)} of ${formatInt(r.cases_n)}` },
  ];
  return (
    <ExceptionTable
      caption="Dormant and lost accounts"
      columns={cols}
      rows={rows}
      csvName="dormant_accounts_view"
      rowKey={(r) => `${r.SKU_ID}-${r.Region}`}
      highlight={target.sku ? (r) => mark({ sku: r.SKU_ID, region: r.Region }) : undefined}
      emptyTitle="No dormant accounts match these filters"
      emptyHint="Clear the SKU, region or customer filter, or untick Only rows matching the filters."
    />
  );
}

function FlagsTable({ rows, all, target, reason, setReason }: { rows: Flag[]; all: Flag[]; target: Where; reason: string; setReason: (v: string) => void }) {
  const mark = useMark(target);
  const reasons = Array.from(new Set(all.map((r) => r.reason))).sort();
  const cols: ExColumn<Flag>[] = [
    { key: 'rank', header: 'Rank', numeric: true, value: (r) => r.rank, render: (r) => formatInt(r.rank) },
    { key: 'sku', header: 'SKU', value: (r) => r.SKU_ID },
    { key: 'region', header: 'Region', value: (r) => r.Region },
    { key: 'cust', header: 'Customer', value: (r) => r.Customer_Name },
    { key: 'reason', header: 'Reason', value: (r) => r.reason },
    { key: 'f19', header: 'Forecast P50, window', numeric: true, value: (r) => r.forecast_19m_units, render: (r) => formatInt(r.forecast_19m_units) },
    { key: 'gap', header: 'P90 minus P50', numeric: true, value: (r) => r.p90_minus_p50_units, render: (r) => formatInt(r.p90_minus_p50_units) },
    { key: 'risk', header: 'Units at risk', numeric: true, value: (r) => r.units_at_risk, render: (r) => formatInt(r.units_at_risk) },
    { key: 'detail', header: 'Detail', value: (r) => r.detail, render: (r) => <span className="block min-w-56 max-w-md">{r.detail}</span> },
  ];
  return (
    <ExceptionTable
      caption="Every exception flag"
      columns={cols}
      rows={rows}
      csvName="exceptions_flags_view"
      rowKey={(r, i) => `${r.SKU_ID}-${r.Region}-${r.reason}-${i}`}
      initialSort={{ key: 'rank', dir: 'asc' }}
      highlight={target.sku ? (r) => mark({ sku: r.SKU_ID, region: r.Region }) : undefined}
      emptyTitle="No flags match these filters"
      emptyHint="Clear the SKU, region or customer filter, or untick Only rows matching the filters."
      toolbar={<SelectFilter label="Reason" value={reason} options={reasons} onChange={setReason} />}
    />
  );
}

const VIEW_LABEL: Record<string, string> = {
  scenario_driver_decline: 'Decline scenario: largest falls',
  scenario_driver_recovery: 'Recovery scenario: largest moves',
  history_sku: 'History: change by SKU',
  history_customer: 'History: change by customer',
};

function DriversTable({ rows, all, view, setView }: { rows: Driver[]; all: Driver[]; view: string; setView: (v: string) => void }) {
  const views = Array.from(new Set(all.map((r) => r.view)));
  const cols: ExColumn<Driver>[] = [
    { key: 'view', header: 'View', value: (r) => VIEW_LABEL[r.view] ?? r.view },
    { key: 'key', header: 'SKU or customer', value: (r) => r.key },
    { key: 'rank', header: 'Rank', numeric: true, value: (r) => r.rank, render: (r) => formatInt(r.rank) },
    { key: 'l12', header: 'Units, latest year', numeric: true, value: (r) => r.units_last12, render: (r) => formatInt(r.units_last12) },
    { key: 'p12', header: 'Units, year before', numeric: true, value: (r) => r.units_prior12, render: (r) => formatInt(r.units_prior12) },
    { key: 'chg', header: 'Change', numeric: true, value: (r) => r.change, render: (r) => formatInt(r.change) },
    { key: 'share', header: 'Share of net fall', numeric: true, value: (r) => r.share_of_net_fall, render: (r) => formatPct(r.share_of_net_fall) },
    { key: 'base', header: 'Base units', numeric: true, value: (r) => r.base_units, render: (r) => formatInt(r.base_units) },
    { key: 'sc', header: 'Scenario units', numeric: true, value: (r) => r.scenario_units, render: (r) => formatInt(r.scenario_units) },
    { key: 'diff', header: 'Scenario minus base', numeric: true, value: (r) => r.diff_vs_base, render: (r) => formatInt(r.diff_vs_base) },
  ];
  return (
    <ExceptionTable
      caption="EV drivers"
      columns={cols}
      rows={rows}
      csvName="ev_drivers_view"
      rowKey={(r, i) => `${r.view}-${r.key}-${i}`}
      emptyTitle="No EV drivers match these filters"
      emptyHint="Drivers are stored by SKU and customer. Clear the region filter or the SKU filter."
      toolbar={<SelectFilter label="View" value={view} options={views} onChange={setView} />}
    />
  );
}
