'use client';

import { Note } from '@/components/Note';
import { FilterNote } from '@/components/FilterNote';
import { ChartLegend } from '@/components/ChartLegend';
import { TablesPanel } from '@/components/TablesPanel';
import { useMemo, useState } from 'react';
import Link from 'next/link';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { config } from '@/config';
import { colors, type LegendItem } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { activeFilterCount, allows, isSet, useFilters, valuesOf, type FilterState } from '@/lib/filters';
import { formatInt, formatMonthLabel, formatPct, formatSignedPct } from '@/lib/format';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { BarCompare } from './BarCompare';
import { TimelineLines, type LineSpec } from './TimelineLines';
import { Caption } from './cells';
import { records, sumAll, sumOrNull, type Table } from './data';
import { useSelection } from './selection';
import { cn } from '@/lib/utils';

interface EvSeries {
  customer: string[];
  family: string[];
  region: string[];
  sku: string[];
  months: string[];
  scenario_applies: boolean[];
  p50_base: Array<Array<number | null>>;
  p50_hold: Array<Array<number | null>>;
  p50_decline: Array<Array<number | null>>;
  p50_recovery: Array<Array<number | null>>;
  p50_3m: Array<Array<number | null>>;
}
interface StablePair {
  Family_Code: string;
  indicator: string;
  lag_months: number;
  lag_first_half: number;
  lag_second_half: number;
  corr_first_half: number;
  corr_second_half: number;
  second_half_out_of_sample_r2: number;
  validated: boolean;
}
interface ScenariosJson {
  base_forecast_note: string;
  ev: {
    by_month: Table;
    note: string;
    series: EvSeries;
    summary: {
      ev_series: number;
      ev_series_scenario_applies: number;
      growth: { decline_12m: number; recovery_6m: number; path_3m: number };
      method: string;
      diff_vs_base: Record<string, number>;
    };
  };
  upswing: {
    by_month: Table;
    summary: {
      g3: number;
      half_life_months: number;
      max_horizon: number;
      months_with_uplift: number;
      origin: string;
      method: string;
      units: { base: number; scenario: number; delta: number; delta_pct: number };
      backtest_record: { verdict: string; note: string };
      note_on_later_months: string;
    };
  };
  price: {
    by_channel_month: Table;
    summary: {
      base_assumption: string;
      method: string;
      inclusion_rule: string;
      rises_assumed_pct: Record<string, number>;
      channels_included: string[];
      channels_excluded_as_noise: string[];
    };
  };
  orion: {
    summary: { customer: string; region: string; label: string; how_applied: string; series: number; months: string[] };
    table: Table;
  };
  base_no_macro: {
    by_month: Table;
    decision: string;
    note: string;
    summary: {
      p50_units: number;
      p50_base_no_macro_units: number;
      delta_units: number;
      delta_pct: number;
      published_vs_base_pct: number;
      peak_month: string;
      peak_delta_units: number;
      peak_delta_pct: number;
      months: number;
    };
  };
  macro: { n_pairs: number; n_stable: number; statement: string; slope_unit: string; stable_pairs: StablePair[] };
  macro_interval_test: {
    design: string;
    kept_any: boolean;
    results: Record<string, { k_fitted_on_early: number; keep: boolean; late_pinball_sum_current: number; late_pinball_sum_widened: number }>;
  };
}

type EvKey = 'p50_base' | 'p50_hold' | 'p50_decline' | 'p50_recovery' | 'p50_3m';
const EV_SCENARIOS: Array<{ key: EvKey; name: string; kind: LineSpec['kind']; color?: string; dash?: LineSpec['dash']; assumption: (s: ScenariosJson['ev']['summary']) => string }> = [
  { key: 'p50_base', name: 'Base forecast', kind: 'forecast', assumption: () => 'No change: the forecast P50 as published.' },
  {
    key: 'p50_hold',
    name: 'EV switch on (hold)',
    kind: 'scenario',
    color: colors.scenario,
    dash: 'dotted',
    assumption: () => 'The EV switch is turned on: EV series follow the stored EV-switch forecast instead of the base.',
  },
  {
    key: 'p50_decline',
    name: 'EV decline',
    kind: 'scenario',
    color: colors.risk,
    dash: 'solid',
    assumption: (s) => `EV level grows at ${formatSignedPct(s.growth.decline_12m)} a year, the 12-month same-store rate.`,
  },
  {
    key: 'p50_recovery',
    name: 'EV recovery',
    kind: 'scenario',
    color: colors.scenario,
    dash: 'dashed',
    assumption: (s) => `EV level grows at ${formatSignedPct(s.growth.recovery_6m)} a year, the recent 6-month rate.`,
  },
  {
    key: 'p50_3m',
    name: 'EV 3-month path',
    kind: 'scenario',
    color: colors.scenario,
    dash: 'dashDot',
    assumption: (s) => `EV level grows at ${formatSignedPct(s.growth.path_3m)} a year, the latest 3-month rate.`,
  },
];

/** The lines drawn to start with: the base and three scenarios. The EV switch (hold) is one click away. */
const EV_START: EvKey[] = ['p50_base', 'p50_decline', 'p50_recovery', 'p50_3m'];
/** The legend of the EV chart, which is also its only control: one entry per line, in the line's own colour and stroke. */
const EV_LEGEND: LegendItem[] = EV_SCENARIOS.map((d) => ({
  name: d.name,
  color: d.color ?? colors.forecast,
  kind: d.dash === 'dotted' ? 'dotted' : d.dash === 'solid' ? 'line' : 'dashed',
}));

const ORION_BASE_LABEL = 'base P50 factor';

const SECTIONS = [
  { id: 'ev', label: 'EV parts' },
  { id: 'others', label: 'Other scenarios' },
  { id: 'tables', label: 'Tables' },
] as const;

export function WhatIfView() {
  const sel = useSelection();
  const { filters } = useFilters();
  const sc = useJson<ScenariosJson>('scenarios');
  return (
    <PageFrame
      title="What-if and scenarios"
      context={{
        monthsCovered: sel.manifest ? `${sel.manifest.forecast_start} to ${sel.manifest.forecast_end}` : null,
        seriesCount: sel.seriesCount,
        rows: sel.rows,
        reliable: sel.reliable,
      }}
      insight={<Insights view="whatif" reliable={sel.reliable} />}
      sections={SECTIONS}
    >
      <Loadable state={sc} what="scenarios">
        {(s) => (
          <>
            <Note
              tone="amber"
              title="The base forecast is unchanged by every scenario on this page."
              hint={<p>Each line is a stored curve and nothing is recomputed in the browser: a slider only moves between stored points. Scenarios are overlays on the published base forecast.</p>}
            >
              Scenarios are overlays.
            </Note>
            <Section id="ev" title="EV parts" description="Four growth assumptions for EV series, against the base forecast.">
              <EvPanel part="chart" s={s} filters={filters} />
            </Section>
            <Section id="others" title="Other scenarios" description="Each one changes a single assumption and leaves the base forecast as published.">
              <CardGrid>
                <UpswingPanel s={s} filtered={activeFilterCount(filters) > 0} />
                <PricePanel part="chart" s={s} channel={valuesOf(filters, 'channel')} />
                <OrionPanel part="chart" s={s} filters={filters} />
                <MacroPanel part="chart" s={s} />
                <BaseNoMacroPanel s={s} filtered={activeFilterCount(filters) > 0} />
              </CardGrid>
            </Section>
            <Section id="tables" title="Tables" description="The tables behind the scenarios, to sort, search and download.">
              <TablesPanel
                tables={[
                  { id: 'ev', label: 'EV', title: 'EV scenarios: assumption and unit effect', render: () => <EvPanel part="table" s={s} filters={filters} /> },
                  { id: 'price', label: 'Price rise', title: 'Price pull-forward by rise and month', render: () => <PricePanel part="table" s={s} channel={valuesOf(filters, 'channel')} /> },
                  { id: 'orion', label: 'Orion depth', title: 'Orion shutdown depth points', render: () => <OrionPanel part="table" s={s} filters={filters} /> },
                  { id: 'macro', label: 'Macro pairs', title: 'Macro pairs allowed in a what-if', render: () => <MacroPanel part="table" s={s} /> },
                ]}
              />
            </Section>
          </>
        )}
      </Loadable>
    </PageFrame>
  );
}

function EvPanel({ part, s, filters }: { part: 'chart' | 'table'; s: ScenariosJson; filters: FilterState }) {
  // at most four lines are drawn: the base and three scenarios to start with; switching a fifth on switches the oldest off
  const [shown, setShown] = useState<EvKey[]>(EV_START);
  const ev = s.ev;
  const months = ev.series.months;
  const scoped = (['family', 'sku', 'region', 'customer'] as const).some((k) => isSet(filters, k));
  const picked = useMemo(
    () =>
      ev.series.sku
        .map((_, i) => i)
        .filter(
          (i) =>
            allows(filters, 'family', ev.series.family[i]) &&
            allows(filters, 'sku', ev.series.sku[i]) &&
            allows(filters, 'region', ev.series.region[i]) &&
            allows(filters, 'customer', ev.series.customer[i]),
        ),
    [ev, filters],
  );
  const curves = useMemo(() => {
    const byMonth = records<Record<string, number>>(ev.by_month);
    const out: Record<EvKey, Array<number | null>> = { p50_base: [], p50_hold: [], p50_decline: [], p50_recovery: [], p50_3m: [] };
    (Object.keys(out) as EvKey[]).forEach((k) => {
      out[k] = scoped
        ? months.map((_, m) => sumOrNull(picked.map((i) => ev.series[k][i]?.[m])))
        : byMonth.map((r) => r[k] ?? null);
    });
    return out;
  }, [ev, months, picked, scoped]);
  const baseTotal = sumAll(curves.p50_base);
  const visible = (k: string) => shown.includes(k as EvKey);
  const toggle = (name: string) => {
    const key = EV_SCENARIOS.find((d) => d.name === name)?.key;
    if (!key) return;
    setShown((cur) => (cur.includes(key) ? cur.filter((k) => k !== key) : [...cur, key].slice(-config.chart.linesMax)));
  };
  const channelNote = isSet(filters, 'channel');
  const rows = EV_SCENARIOS.map((d) => {
    const total = sumAll(curves[d.key]);
    return { key: d.key, name: d.name, assumption: d.assumption(ev.summary), total, effect: d.key === 'p50_base' ? null : total - baseTotal };
  });
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'name', header: 'Scenario', value: (r) => r.name },
    { key: 'a', header: 'Assumption that changed', value: (r) => r.assumption },
    { key: 't', header: 'EV units over the window', numeric: true, value: (r) => r.total, render: (r) => formatInt(r.total) },
    {
      key: 'e',
      header: 'Unit effect against base',
      numeric: true,
      value: (r) => r.effect,
      render: (r) => (r.effect === null ? '-' : <span className={r.effect < 0 ? 'font-medium text-risk' : 'font-medium text-good'}>{r.effect > 0 ? '+' : ''}{formatInt(r.effect)}</span>),
    },
  ];
  if (part === 'table') {
    return <DataTable caption="EV scenarios: assumption and unit effect" columns={cols} rows={rows} csvName="ev_scenarios" rowKey={(r) => r.key} />;
  }
  return (
    <Panel
      variant="primary"
      title="EV parts: decline, hold, recovery and the 3-month path"
      description="Scenario lines for EV series only; each changes the growth rate of the EV level."
      legend={picked.length === 0 ? undefined : <ChartLegend items={EV_LEGEND} hidden={EV_SCENARIOS.filter((d) => !visible(d.key)).map((d) => d.name)} onToggle={toggle} />}
      footer={picked.length === 0 ? undefined : `Click a name in the legend to show or hide a line. At most ${config.chart.linesMax} lines are drawn at once; switching a fifth on switches the oldest off.`}
      hint={
        <p>
          {scoped
            ? `Showing ${formatInt(picked.length)} of ${formatInt(ev.summary.ev_series)} EV series that match your filters.`
            : `All ${formatInt(ev.summary.ev_series)} EV series; the scenario applies to ${formatInt(ev.summary.ev_series_scenario_applies)} of them (dormant, new and lifecycle-flagged series keep the base).`}
          {channelNote ? ' The channel filter does not apply: EV scenarios are stored by family, SKU, region and customer.' : ''} {ev.note}.
        </p>
      }
    >
      {picked.length === 0 ? (
        <EmptyState title="No EV series match these filters" hint="Scenarios cover EV parts only. Clear the family, SKU, region or customer filter to see them." />
      ) : (
        <>
          <TimelineLines
            months={months}
            label="EV base forecast with decline, hold, recovery and 3-month path scenarios"
            size="hero"
            legend={false}
            lines={EV_SCENARIOS.filter((d) => visible(d.key)).map((d) => ({ name: d.name, data: curves[d.key], kind: d.kind, color: d.color, dash: d.dash }))}
          />
        </>
      )}
    </Panel>
  );
}

function UpswingPanel({ s, filtered }: { s: ScenariosJson; filtered: boolean }) {
  const u = s.upswing;
  const rows = records<{ Date: string; base: number; scenario: number; delta: number; target: number }>(u.by_month);
  const months = rows.map((r) => r.Date);
  const q = u.summary;
  const fig = (label: string, value: string, detail: string, tone?: string) => (
    <div className="min-w-0">
      <dt className="text-footnote text-ink-2">{label}</dt>
      <dd className={cn('mt-0.5 text-title-2 font-bold tabular-nums', tone)}>{value}</dd>
      <dd className="text-footnote text-ink-2">{detail}</dd>
    </div>
  );
  return (
    <Panel
      title={`Upswing persists, months 1 to ${q.max_horizon}`}
      description="Recent year-on-year growth carries on and fades by half every few months."
      hint={
        <>
          <p>Applied to the company total for the first months only. {q.method}</p>
          {filtered ? <p>This scenario is stored for the company total only; your filters do not change it.</p> : null}
        </>
      }
    >
      <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-3">
        {fig(`Extra units, months 1 to ${q.max_horizon}`, formatInt(q.units.delta), `${formatPct(q.units.delta_pct)} of the window total`, 'text-good')}
        {fig('Starting growth', formatSignedPct(q.g3), 'Latest quarter against a year earlier')}
        {fig('Fades by half every', `${formatInt(q.half_life_months)} months`, `Limited to months 1 to ${formatInt(q.max_horizon)}`)}
        {fig('Backtest of this rule', q.backtest_record.verdict, 'Shown as a scenario only', 'text-risk')}
      </dl>
      {q.months_with_uplift === 0 ? (
        <p className="mb-3 text-footnote text-ink-2" data-testid="upswing-zero-note">
          The published forecast is already above the upswing target in every month the scenario covers (months 1 to {formatInt(q.max_horizon)}), so the
          scenario adds no units.
        </p>
      ) : null}
      <TimelineLines
        months={months}
        label="Company total base forecast against the upswing scenario"
        lines={[
          { name: 'Base forecast', data: rows.map((r) => r.base), kind: 'forecast', dash: 'dashed' },
          { name: 'Upswing scenario', data: rows.map((r) => r.scenario), kind: 'scenario', dash: 'dashDot' },
          { name: 'Same month a year earlier', data: rows.map((r) => r.target), kind: 'plain', color: colors.shipments, dash: 'solid' },
        ]}
      />
    </Panel>
  );
}

const DECISIONS_URL = 'https://github.com/dhruvvvgg/mks-aiml-hackathon/blob/main/docs/DECISIONS.md';

function BaseNoMacroPanel({ s, filtered }: { s: ScenariosJson; filtered: boolean }) {
  const m = s.base_no_macro;
  const rows = records<{ Date: string; p50: number; p50_base_no_macro: number; delta: number }>(m.by_month);
  const q = m.summary;
  const fig = (label: string, value: string, detail: string) => (
    <div className="min-w-0">
      <dt className="text-footnote text-ink-2">{label}</dt>
      <dd className="mt-0.5 text-title-2 font-bold tabular-nums">{value}</dd>
      <dd className="text-footnote text-ink-2">{detail}</dd>
    </div>
  );
  return (
    <Panel
      title="Forecast without the macro adjustment"
      description="The published forecast with the macro level adjustment taken out, shown as a change to P50 only."
      hint={
        <>
          <p>The published P50 includes a per-family multiplier from Industrial_Util_Rate_Pct (12-month change at lag 2). This scenario divides it back out. No intervals are shown for this scenario.</p>
          {filtered ? <p>This scenario is stored for the company total only; your filters do not change it.</p> : null}
        </>
      }
    >
      <div data-testid="macro-path-scenario">
        <dl className="mb-4 grid grid-cols-2 gap-x-4 gap-y-3">
          {fig(`Change over ${formatInt(q.months)} months`, formatInt(q.delta_units), `${formatSignedPct(q.delta_pct)} against the published P50`)}
          {fig('Largest monthly change', formatInt(q.peak_delta_units), `${formatMonthLabel(q.peak_month)}, ${formatSignedPct(q.peak_delta_pct)}`)}
        </dl>
        <p className="mb-3 text-footnote text-ink-2" data-testid="macro-path-note">
          {m.note} The published forecast includes the macro adjustment. Decision record:{' '}
          <a href={DECISIONS_URL} className="underline" target="_blank" rel="noreferrer" data-testid="macro-path-decision">
            {m.decision} in DECISIONS.md
          </a>
          .
        </p>
        <BarCompare
          categories={rows.map((r) => formatMonthLabel(r.Date))}
          series={[{ name: 'Change to P50 (units)', data: rows.map((r) => r.delta), color: colors.forecast }]}
          format={formatInt}
          label="Monthly change to the company total P50 without the macro adjustment"
        />
      </div>
    </Panel>
  );
}

function PricePanel({ part, s, channel }: { part: 'chart' | 'table'; s: ScenariosJson; channel?: string[] }) {
  const all = records<{ Date: string; channel: string; month_role: string; rise_month: string; rise_pct: number; included_in_scenario: boolean; inclusion_reason: string; base: number; scenario: number; delta: number }>(
    s.price.by_channel_month,
  );
  const channelSet = channel ?? [];
  const shown = all.filter((r) => channelSet.length === 0 || channelSet.includes(r.channel));
  const groups = Array.from(new Set(shown.map((r) => `${r.rise_month}|${r.month_role}`)));
  const noEffect = s.price.summary.channels_excluded_as_noise;
  // channels with no effect have no bars: they are named in the footer instead
  const channels = Array.from(new Set(all.map((r) => r.channel))).filter((c) => channelSet.length > 0 || !noEffect.includes(c));
  const byGroup = groups.map((g) => {
    const mine = shown.filter((r) => `${r.rise_month}|${r.month_role}` === g);
    return { group: g, rise: mine[0].rise_month, role: mine[0].month_role, pct: mine[0].rise_pct, month: mine[0].Date, base: sumAll(mine.map((r) => r.base)), scenario: sumAll(mine.map((r) => r.scenario)), delta: sumAll(mine.map((r) => r.delta)) };
  });
  const cols: Column<(typeof byGroup)[number]>[] = [
    { key: 'rise', header: 'Price rise', value: (r) => r.rise, render: (r) => `${formatMonthLabel(r.rise)}, ${r.pct}%` },
    { key: 'role', header: 'Month', value: (r) => r.role, render: (r) => `${formatMonthLabel(r.month)} (${r.role})` },
    { key: 'b', header: 'Base P50', numeric: true, value: (r) => r.base, render: (r) => formatInt(r.base) },
    { key: 's', header: 'Scenario', numeric: true, value: (r) => r.scenario, render: (r) => formatInt(r.scenario) },
    { key: 'd', header: 'Unit effect', numeric: true, value: (r) => r.delta, render: (r) => <span className={r.delta < 0 ? 'font-medium text-risk' : 'font-medium text-good'}>{r.delta > 0 ? '+' : ''}{formatInt(r.delta)}</span> },
  ];
  const roles = Array.from(new Set(shown.map((r) => `${formatMonthLabel(r.Date)} (${r.month_role})`)));
  // December is the recorded blue and January the scenario orange; the second year of each is the same hue, lighter
  const years = Array.from(new Set(shown.map((r) => r.Date.slice(0, config.calendar.yearDigits)))).sort();
  const roleSeries = roles.map((name) => {
    const row = shown.find((r) => `${formatMonthLabel(r.Date)} (${r.month_role})` === name);
    return {
    name,
    color: row && row.Date.endsWith(`-${config.calendar.monthsPerYear}`) ? colors.history : colors.scenario,
    opacity: row && years.indexOf(row.Date.slice(0, config.calendar.yearDigits)) > 0 ? 0.55 : undefined, // check-numbers: allow a lighter tint for the second year
    data: channels.map((c) => {
      const row = shown.find((r) => r.channel === c && `${formatMonthLabel(r.Date)} (${r.month_role})` === name);
      return row ? row.delta : null;
    }),
  };
  });
  if (part === 'table') {
    return <DataTable caption="Price pull-forward by rise and month" columns={cols} rows={byGroup} csvName="price_pull_forward" rowKey={(r) => r.group} emptyTitle="No price scenario rows for this channel" emptyHint="Clear the channel filter." />;
  }
  return (
    <Panel
      title="Price rise: pull-forward into December"
      footer={channelSet.length === 0 && noEffect.length ? `${noEffect.join(' and ')}: no effect, left at base.` : undefined}
      description="Customers buy ahead of an announced January price rise, then buy less in January."
      hint={
        <>
          <p>Applied only to channels where the last big rise showed a real effect. {s.price.summary.base_assumption}</p>
          <p>
            Applied to: {s.price.summary.channels_included.join(', ')}. Left at base as noise: {s.price.summary.channels_excluded_as_noise.join(', ')}.
          </p>
        </>
      }
    >
      {shown.length === 0 ? (
        <EmptyState title="No price scenario rows for this channel" hint="Clear the channel filter to see every channel." />
      ) : (
        <BarCompare
          categories={channels}
          highlight={channelSet}
          format={(v) => formatInt(v)}
          label="Price pull-forward unit effect by channel"
          series={roleSeries}
        />
      )}
    </Panel>
  );
}

function OrionPanel({ part, s, filters }: { part: 'chart' | 'table'; s: ScenariosJson; filters: FilterState }) {
  const all = records<{ what_if: string; retained_share_of_normal: number; depth: number; Date: string; orion_na_units_p50: number; unadjusted_units: number; stored_base_p50_units: number; stored_p10_units: number; stored_p90_units: number; change_vs_base_p50: number }>(s.orion.table);
  const points = useMemo(() => {
    const seen = new Map<string, { what: string; share: number; depth: number }>();
    all.forEach((r) => seen.set(r.what_if, { what: r.what_if, share: r.retained_share_of_normal, depth: r.depth }));
    return Array.from(seen.values()).sort((a, b) => b.share - a.share);
  }, [all]);
  const baseIdx = Math.max(0, points.findIndex((p) => p.what.includes(ORION_BASE_LABEL)));
  const [idx, setIdx] = useState<number | null>(null);
  const i = idx ?? baseIdx;
  const pt = points[i];
  const sum = s.orion.summary;
  const inScope = allows(filters, 'customer', sum.customer) && allows(filters, 'region', sum.region);
  const monthRows = pt ? all.filter((r) => r.what_if === pt.what && sum.months.includes(r.Date)) : [];
  const total = pt ? all.find((r) => r.what_if === pt.what && !sum.months.includes(r.Date)) : undefined;
  const cols: Column<(typeof points)[number]>[] = [
    { key: 'w', header: 'Depth point', value: (r) => r.what },
    { key: 'sh', header: 'Orders kept', numeric: true, value: (r) => r.share, render: (r) => formatPct(r.share) },
    { key: 'u', header: 'Units, both months', numeric: true, value: (r) => all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.orion_na_units_p50, render: (r) => formatInt(all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.orion_na_units_p50) },
    { key: 'c', header: 'Effect against base P50', numeric: true, value: (r) => all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.change_vs_base_p50, render: (r) => { const v = all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.change_vs_base_p50 ?? 0; return <span className={v < 0 ? 'font-medium text-risk' : v > 0 ? 'font-medium text-good' : undefined}>{v > 0 ? '+' : ''}{formatInt(v)}</span>; } },
  ];
  if (part === 'table') {
    return (
      <>
        <DataTable caption="Orion shutdown depth points" columns={cols} rows={points} csvName="orion_depth_points" rowKey={(r) => r.what} />
        <div className="mt-3">
          <Caption>{sum.how_applied}. {formatInt(sum.series)} series are affected.</Caption>
        </div>
      </>
    );
  }
  return (
    <Panel
      title={`Orion shutdown depth: ${sum.customer}, ${sum.region}`}
      description={`How much normal ordering ${sum.customer} keeps in ${sum.months.map(formatMonthLabel).join(' and ')}.`}
      hint={`How much of normal ordering ${sum.customer} keeps during the planned shutdown (${sum.months.map(formatMonthLabel).join(' and ')}). ${sum.label}.`}
    >
      {!inScope ? (
        <div className="mb-3">
          <FilterNote>{`Your filters leave out ${sum.customer} in ${sum.region}: shown for reference.`}</FilterNote>
        </div>
      ) : null}
      {pt ? (
        <div className="flex flex-col gap-4">
          <label className="flex flex-col gap-2 text-callout">
            <span className="font-semibold">Depth point: {pt.what} <span className="font-normal tabular-nums text-ink-2">({formatPct(pt.share)} of normal orders kept)</span></span>
            <input
              type="range"
              min={0}
              max={points.length - 1}
              step={1}
              value={i}
              onChange={(e) => setIdx(Number(e.target.value))}
              aria-valuetext={`${pt.what}, ${formatPct(pt.share)} of normal orders kept`}
              className="min-h-10 w-full accent-history max-lg:min-h-11"
            />
            <span className="flex justify-between text-footnote text-ink-2">
              <span>{points[0].what}</span>
              <span>{points[points.length - 1].what}</span>
            </span>
          </label>
          <dl className="grid grid-cols-2 gap-x-4 border-t border-rule pt-3">
            <div className="min-w-0">
              <dt className="text-footnote text-ink-2">Orders kept</dt>
              <dd className="mt-0.5 text-title-2 font-bold tabular-nums">{formatPct(pt.share)}</dd>
              <dd className="text-footnote text-ink-2">Shutdown depth {formatPct(pt.depth)}</dd>
            </div>
            <div className="min-w-0">
              <dt className="text-footnote text-ink-2">Effect against base P50</dt>
              <dd className={cn('mt-0.5 text-title-2 font-bold tabular-nums', total && total.change_vs_base_p50 < 0 ? 'text-risk' : total && total.change_vs_base_p50 > 0 ? 'text-good' : undefined)}>
                {total ? `${total.change_vs_base_p50 > 0 ? '+' : ''}${formatInt(total.change_vs_base_p50)}` : '-'}
              </dd>
              {total ? <dd className="text-footnote text-ink-2">{formatInt(total.orion_na_units_p50)} units in both months</dd> : null}
            </div>
          </dl>
          <BarCompare
            categories={monthRows.map((r) => formatMonthLabel(r.Date))}
            format={(v) => formatInt(v)}
            label="Orion North America units in the shutdown months: no effect, stored base and selected depth"
            series={[
              { name: 'No shutdown effect', data: monthRows.map((r) => r.unadjusted_units), color: colors.shipments },
              { name: 'Base forecast P50', data: monthRows.map((r) => r.stored_base_p50_units), color: colors.forecast },
              { name: 'Selected depth', data: monthRows.map((r) => r.orion_na_units_p50), color: colors.scenario },
            ]}
          />
        </div>
      ) : (
        <EmptyState title="No stored Orion scenario" hint="The export has no depth points." />
      )}
    </Panel>
  );
}

function MacroPanel({ part, s }: { part: 'chart' | 'table'; s: ScenariosJson }) {
  const pairs = s.macro.stable_pairs;
  const tests = Object.entries(s.macro_interval_test.results);
  const cols: Column<StablePair>[] = [
    { key: 'f', header: 'Family', value: (r) => r.Family_Code },
    { key: 'i', header: 'Indicator', value: (r) => r.indicator.replace(/_/g, ' ') },
    { key: 'l1', header: 'Lag, first half (months)', numeric: true, value: (r) => r.lag_first_half, render: (r) => formatInt(r.lag_first_half) },
    { key: 'l2', header: 'Lag, second half (months)', numeric: true, value: (r) => r.lag_second_half, render: (r) => formatInt(r.lag_second_half) },
    { key: 'c1', header: 'Correlation, first half', numeric: true, value: (r) => r.corr_first_half, render: (r) => r.corr_first_half.toFixed(2) },
    { key: 'c2', header: 'Correlation, second half', numeric: true, value: (r) => r.corr_second_half, render: (r) => r.corr_second_half.toFixed(2) },
    { key: 'r2', header: 'Out-of-sample R2', numeric: true, value: (r) => r.second_half_out_of_sample_r2, render: (r) => r.second_half_out_of_sample_r2.toFixed(2) },
  ];
  if (part === 'table') {
    return <DataTable caption="Macro pairs allowed in a what-if" columns={cols} rows={pairs} csvName="macro_stable_pairs" rowKey={(r) => `${r.Family_Code}-${r.indicator}`} />;
  }
  return (
    <Panel
      title="Macro support: what the indicators can change"
      description="Indicators support monitoring and overlays; they do not move the base forecast."
      hint={
        <>
          <p>Macro indicators support monitoring and what-if overlays on the few pairs whose lead holds in both halves of history.</p>
          <p>{s.macro_interval_test.design.replace(/\s*\[[^\]]*\]/g, '')}</p>
        </>
      }
      actions={<Link href="/forecast/macro/" className="inline-flex min-h-10 items-center text-callout font-medium text-tint hover:underline max-lg:min-h-11">Open the heatmap</Link>}
    >
      <div data-fill="" className="flex grow flex-col justify-between gap-4">
        <p className="text-body">
          {formatInt(s.macro.n_stable)} of {formatInt(s.macro.n_pairs)} family and indicator pairs are stable enough for a what-if. {s.macro.statement}
        </p>
        <div>
          <h3 className="mb-1 text-callout font-semibold">The pairs a what-if may use</h3>
          <table className="w-full border-collapse text-callout tabular-nums">
            <caption className="sr-only">Stable family and indicator pairs: lag and correlation in each half of the history</caption>
            <thead>
              <tr className="text-footnote text-ink-2">
                <th scope="col" className="pb-1 text-left font-medium">Pair</th>
                <th scope="col" className="pb-1 text-right font-medium">Lag, months</th>
                <th scope="col" className="pb-1 text-right font-medium">Correlation</th>
                <th scope="col" className="pb-1 text-right font-medium">R2 out of sample</th>
              </tr>
            </thead>
            <tbody>
              {pairs.map((r) => (
                <tr key={`${r.Family_Code}-${r.indicator}`} className="border-t border-rule">
                  <td className="py-1.5 pr-2">
                    <span className="font-semibold">{r.Family_Code}</span> <span className="text-ink-2">{r.indicator.replace(/_/g, ' ')}</span>
                  </td>
                  <td className="py-1.5 text-right">{formatInt(r.lag_first_half)} and {formatInt(r.lag_second_half)}</td>
                  <td className="py-1.5 text-right">{r.corr_first_half.toFixed(2)} and {r.corr_second_half.toFixed(2)}</td>
                  <td className="py-1.5 text-right">{r.second_half_out_of_sample_r2.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-1 text-footnote text-ink-2">Each pair shows the first half of history, then the second.</p>
        </div>
        <div>
          <h3 className="mb-1 text-callout font-semibold">Did macro-widened intervals help? {s.macro_interval_test.kept_any ? 'Some were kept.' : 'None was kept.'}</h3>
          <ul className="flex flex-col text-callout">
            {tests.map(([name, r]) => (
              <li key={name} className="border-t border-rule py-2 first:border-t-0">
                <span className="font-semibold">{name.replace(/_/g, ' ')}</span>: late pinball loss {r.late_pinball_sum_current.toFixed(4)} now, {r.late_pinball_sum_widened.toFixed(4)} widened. {r.keep ? 'Kept.' : 'Not kept.'}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Panel>
  );
}
