'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { InsetList, ListItem } from '@/components/ui/list';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { EmptyState } from '@/components/EmptyState';
import { colors, topBars } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { allows, isSet, single, useFilters, type FilterState } from '@/lib/filters';
import { formatInt, formatMonthLabel, formatPct, formatUsd } from '@/lib/format';
import { ROUTES } from '@/lib/links';
import { cn } from '@/lib/utils';
import { Insights } from '@/components/forecast/insights';
import { Loadable } from '@/components/forecast/Loadable';
import { Segmented } from '@/components/ui/segmented';
import { BarCompare } from '@/components/forecast/BarCompare';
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
  return allows(f, 'family', w.family) && allows(f, 'sku', w.sku) && allows(f, 'region', w.region) && allows(f, 'customer', w.customer);
}

const SECTIONS = [
  { id: 'summary', label: 'Summary' },
  { id: 'breakdown', label: 'Where the risk sits' },
  { id: 'exceptions', label: 'Exceptions' },
] as const;

export function ExceptionsView() {
  const { filters } = useFilters();
  const params = useSearchParams();
  // ?series=<SKU | Region> (from the Today page) or ?sku=&region= mark a row; the series form carries no filters.
  const fromSeries = splitSeries(params.get('series') ?? '');
  const target: Where = fromSeries ?? { sku: single(filters, 'sku'), region: single(filters, 'region') };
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
  const scoped = Object.values(filters).some((v) => v.length > 0);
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
        nonComparable: isSet(filters, 'channel') ? ['The channel filter does not apply here: exceptions are not stored by channel.'] : [],
      }}
      insight={<Insights view="exceptions" reliable={parsed && scoped ? reliable : null} />}
      sections={SECTIONS}
    >
      <Loadable state={data} what="the exception list">
        {(d) =>
          !parsed || !model || !counts ? null : (
            <>
              <Section id="summary" title="Summary" description="What is flagged for action, and what it is worth.">
              <div className={`${kpiGrid} lg:grid-cols-4`}>
                <KpiTile label="Series flagged for action" value={formatInt(kpiRows.length)} detail={scoped ? 'Matching your filters' : 'All series-level actions'} />
                <KpiTile
                  label="Value at risk"
                  value={kpiRows.length === 0 ? 'Not applicable' : formatUsd(sumAll(kpiRows.map((r) => r.value_at_risk_usd)))}
                  detail={kpiRows.length === 0 ? 'Value at risk is only defined for flagged series, and none match these filters.' : 'Units at risk times assumed price'}
                  tone={kpiRows.length === 0 ? 'neutral' : 'risk'}
                />
                <KpiTile label="Units at risk" value={formatInt(sumAll(kpiRows.map((r) => r.units_at_risk)))} unit="units" detail="Across the flagged series" />
                <KpiTile
                  label="Low-confidence actions"
                  value={formatInt(kpiRows.filter((r) => r.confidence === 'low').length)}
                  detail={`${formatInt(kpiRows.filter((r) => r.confidence !== 'low').length)} medium or high`}
                />
              </div>
              </Section>
              <Section id="breakdown" title="Where the risk sits" description="Value at risk by owner and by type of risk, and the portfolio groups.">
              <CardGrid cols="three">
                <Panel title="Value at risk by owner" description="Who has to act, from the series-level actions in view.">
                  <GroupBars rows={kpiRows} by={(r) => r.owner} label="Value at risk by owner" />
                </Panel>
                <Panel title="Value at risk by risk type" description="What kind of risk it is. Group rows are left out so nothing is counted twice.">
                  <GroupBars rows={kpiRows} by={(r) => r.risk_type} label="Value at risk by risk type" />
                </Panel>
                <Panel
                  title="Portfolio groups"
                  description="Each group overlaps the series rows, so never add the two together."
                  flush
                  hint={
                    <>
                      <p>Each group covers many series at once and overlaps the series rows, so never add the two together.</p>
                      <p>{d.summary.actions.rules.value_at_risk}.</p>
                      <p>Confidence rule: {d.summary.actions.rules.confidence}.</p>
                    </>
                  }
                >
                  <InsetList flush label="Portfolio groups">
                    {model.groups.map((g) => (
                      <ListItem
                        key={g.series}
                        title={g.series}
                        subtitle={`${g.risk_type}: ${g.suggested_action}`}
                        trailing={
                          <span className="flex flex-col items-end leading-tight">
                            <span className="font-semibold text-risk">{formatUsd(g.value_at_risk_usd)}</span>
                            <span className="text-footnote text-ink-2">{formatInt(g.units_at_risk)} units, {g.confidence}</span>
                          </span>
                        }
                      />
                    ))}
                  </InsetList>
                </Panel>
              </CardGrid>
              </Section>
              <Section id="exceptions" title="Exceptions" description="Every flagged series, to sort, search and download.">
              <Panel
                variant="primary"
                title="Exception table"
                description="Sortable and filterable. The shared filters apply; the series in the URL is marked."
                hint={
                  <>
                    <p>
                      Rows are numbered 1 to n in priority order for the filters in force; Overall rank is the series' place among all flags in the full file, where portfolio groups and other flags take places too.
                    </p>
                    <p>
                      The whole file is on the{' '}
                      <Link href={ROUTES.download} className="font-medium text-tint hover:underline">
                        Data download
                      </Link>{' '}
                      page.
                    </p>
                  </>
                }
                actions={
                  scoped ? (
                    <label className="flex min-h-10 items-center gap-2 text-callout max-lg:min-h-11">
                      <input type="checkbox" checked={limit} onChange={(e) => setLimit(e.target.checked)} className="size-4 accent-history" />
                      Only rows matching the filters
                    </label>
                  ) : null
                }
              >
                <div className="mb-3 flex flex-wrap items-center gap-2">
                  <Segmented
                    compact
                    label="Exception table"
                    value={active}
                    onChange={(v) => setTab(v)}
                    options={[
                      { value: 'actions', label: `Planner actions (${formatInt(apply ? counts.actions : model.series.length)})` },
                      { value: 'dormant', label: `Dormant (${formatInt(apply ? counts.dormant : parsed.dormant.length)})` },
                      { value: 'flags', label: `All flags (${formatInt(apply ? counts.flags : parsed.flags.length)})` },
                      { value: 'ev', label: `EV drivers (${formatInt(apply ? counts.ev : parsed.drivers.length)})` },
                    ]}
                  />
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
              </Section>
            </>
          )
        }
      </Loadable>
    </PageFrame>
  );
}

function GroupBars({ rows, by, label }: { rows: Action[]; by: (r: Action) => string; label: string }) {
  const names = Array.from(new Set(rows.map(by)));
  // a bar list shows at most eight bars: the largest groups; Portfolio groups and the table list the rest
  const totals = topBars(names.map((n) => ({ n, v: sumAll(rows.filter((r) => by(r) === n).map((r) => r.value_at_risk_usd)) })).sort((a, b) => b.v - a.v));
  if (totals.length === 0) return <EmptyState className="min-h-40" title="No actions in this selection" hint="Broaden the filters: clear the SKU or customer first." />;
  return (
    <BarCompare
      categories={totals.map((t) => t.n)}
      horizontal
      format={(v) => formatUsd(v)}
      label={label}
      worst="max"
      series={[{ name: 'Value at risk', data: totals.map((t) => t.v), color: colors.history }]}
    />
  );
}

function ConfidenceTag({ c }: { c: string }) {
  return <span className={cn('rounded-full px-2 py-0.5 text-footnote font-medium', c === 'low' ? 'bg-[color-mix(in_srgb,var(--risk)_8%,var(--surface))] text-risk' : 'bg-fill-4 text-ink-2')}>{c}</span>;
}

/**
 * The position of each row in priority order (the flag rank) among the rows in view: 1 to n for the current filters, and it stays with the row when
 * the table is sorted another way. Today numbers its top actions the same way, so the first action is 1 in both places; the flag rank is the
 * series' place among all flags (portfolio groups and other flags hold the places before it), shown as "Overall rank".
 */
function positions<T extends { rank: number }>(rows: T[]): Map<T, number> {
  return new Map([...rows].sort((a, b) => a.rank - b.rank).map((r, i) => [r, i + 1]));
}

/** Prose in a table cell: two lines at most, the whole text on hover. */
function Clamp({ text, className }: { text: string; className?: string }) {
  return (
    <span className={cn('block break-words', className)}>
      {text}
    </span>
  );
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
  const pos = useMemo(() => positions(rows), [rows]);
  const cols: ExColumn<Action>[] = [
    { key: 'pos', header: '#', numeric: true, value: (r) => pos.get(r), render: (r) => formatInt(pos.get(r)) },
    { key: 'series', header: 'Series', value: (r) => r.series, render: (r) => <span className="whitespace-nowrap">{r.series}</span> },
    { key: 'customer', header: 'Customer', value: (r) => r.customer },
    { key: 'risk', header: 'Risk type', value: (r) => r.risk_type },
    { key: 'owner', header: 'Owner', value: (r) => r.owner },
    { key: 'units', header: 'Units at risk', numeric: true, value: (r) => r.units_at_risk, render: (r) => formatInt(r.units_at_risk) },
    { key: 'val', header: 'Value at risk', numeric: true, value: (r) => r.value_at_risk_usd, render: (r) => formatUsd(r.value_at_risk_usd) },
    { key: 'act', header: 'Suggested action', value: (r) => r.suggested_action, render: (r) => <Clamp text={r.suggested_action} className="min-w-56 max-w-sm" /> },
    { key: 'conf', header: 'Confidence', value: (r) => r.confidence, render: (r) => <ConfidenceTag c={r.confidence} /> },
    { key: 'basis', header: 'Confidence basis', value: (r) => r.confidence_basis, render: (r) => <Clamp text={r.confidence_basis} className="min-w-32 max-w-44" /> },
    { key: 'rank', header: 'Overall rank', numeric: true, value: (r) => r.rank, render: (r) => <span className="text-ink-2">{formatInt(r.rank)}</span> },
  ];
  return (
    <ExceptionTable
      caption="Series-level planner actions"
      columns={cols}
      rows={rows}
      csvName="exceptions_actions_view"
      rowKey={(r) => `${r.series}-${r.rank}`}
      initialSort={{ key: 'pos', dir: 'asc' }}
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
  const pos = useMemo(() => positions(rows), [rows]);
  const cols: ExColumn<Flag>[] = [
    { key: 'pos', header: '#', numeric: true, value: (r) => pos.get(r), render: (r) => formatInt(pos.get(r)) },
    { key: 'sku', header: 'SKU', value: (r) => r.SKU_ID, render: (r) => <span className="whitespace-nowrap">{r.SKU_ID}</span> },
    { key: 'region', header: 'Region', value: (r) => r.Region },
    { key: 'cust', header: 'Customer', value: (r) => r.Customer_Name },
    { key: 'reason', header: 'Reason', value: (r) => r.reason },
    { key: 'f19', header: 'Forecast P50, window', numeric: true, value: (r) => r.forecast_19m_units, render: (r) => formatInt(r.forecast_19m_units) },
    { key: 'gap', header: 'P90 minus P50', numeric: true, value: (r) => r.p90_minus_p50_units, render: (r) => formatInt(r.p90_minus_p50_units) },
    { key: 'risk', header: 'Units at risk', numeric: true, value: (r) => r.units_at_risk, render: (r) => formatInt(r.units_at_risk) },
    { key: 'detail', header: 'Detail', value: (r) => r.detail, render: (r) => <Clamp text={r.detail} className="min-w-56 max-w-md" /> },
    { key: 'rank', header: 'Overall rank', numeric: true, value: (r) => r.rank, render: (r) => <span className="text-ink-2">{formatInt(r.rank)}</span> },
  ];
  return (
    <ExceptionTable
      caption="Every exception flag"
      columns={cols}
      rows={rows}
      csvName="exceptions_flags_view"
      rowKey={(r, i) => `${r.SKU_ID}-${r.Region}-${r.reason}-${i}`}
      initialSort={{ key: 'pos', dir: 'asc' }}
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
