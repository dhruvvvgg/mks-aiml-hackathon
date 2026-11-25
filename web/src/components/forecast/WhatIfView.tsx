'use client';

import { Note } from '@/components/Note';
import { useMemo, useState } from 'react';
import Link from 'next/link';
import { PageFrame, Section } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { colors, familyColors } from '@/lib/chartTheme';
import { useJson } from '@/lib/data';
import { useFilters, type FilterState } from '@/lib/filters';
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
    color: familyColors.PTC,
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
    color: colors.history,
    dash: 'dashed',
    assumption: (s) => `EV level grows at ${formatSignedPct(s.growth.recovery_6m)} a year, the recent 6-month rate.`,
  },
  {
    key: 'p50_3m',
    name: 'EV 3-month path',
    kind: 'scenario',
    color: familyColors.CSS,
    dash: 'dashDot',
    assumption: (s) => `EV level grows at ${formatSignedPct(s.growth.path_3m)} a year, the latest 3-month rate.`,
  },
];

const ORION_BASE_LABEL = 'base P50 factor';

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
    >
      <Loadable state={sc} what="scenarios">
        {(s) => (
          <>
            <Note tone="neutral" title="The base forecast is unchanged by every scenario on this page.">
              {s.base_forecast_note} Nothing is recomputed in the browser: each line is a stored curve, and a slider only moves between stored points.
            </Note>
            <EvPanel s={s} filters={filters} />
            <UpswingPanel s={s} filtered={Object.keys(filters).length > 0} />
            <PricePanel s={s} channel={filters.channel} />
            <OrionPanel s={s} filters={filters} />
            <MacroPanel s={s} />
          </>
        )}
      </Loadable>
    </PageFrame>
  );
}

function EvPanel({ s, filters }: { s: ScenariosJson; filters: FilterState }) {
  const [on, setOn] = useState<Record<string, boolean>>({});
  const ev = s.ev;
  const months = ev.series.months;
  const scoped = Boolean(filters.family || filters.sku || filters.region || filters.customer);
  const picked = useMemo(
    () =>
      ev.series.sku
        .map((_, i) => i)
        .filter(
          (i) =>
            (!filters.family || ev.series.family[i] === filters.family) &&
            (!filters.sku || ev.series.sku[i] === filters.sku) &&
            (!filters.region || ev.series.region[i] === filters.region) &&
            (!filters.customer || ev.series.customer[i] === filters.customer),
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
  const visible = (k: string) => k === 'p50_base' || on[k] !== false;
  const channelNote = Boolean(filters.channel);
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
  return (
    <Panel variant="primary"
      title="EV parts: decline, hold, recovery and the 3-month path"
      description="Scenario lines for EV series only. Each changes one assumption: the growth rate of the EV level. Future forecast months."
    >
      {picked.length === 0 ? (
        <EmptyState title="No EV series match these filters" hint="Scenarios cover EV parts only. Clear the family, SKU, region or customer filter to see them." />
      ) : (
        <>
          <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1" role="group" aria-label="Scenario lines to show">
            {EV_SCENARIOS.filter((d) => d.key !== 'p50_base').map((d) => (
              <label key={d.key} className="flex min-h-10 items-center gap-2 text-label max-lg:min-h-11">
                <input type="checkbox" checked={visible(d.key)} onChange={(e) => setOn((o) => ({ ...o, [d.key]: e.target.checked }))} className="size-4 accent-history" />
                {d.name}
              </label>
            ))}
          </div>
          <TimelineLines
            months={months}
            label="EV base forecast with decline, hold, recovery and 3-month path scenarios"
            lines={EV_SCENARIOS.filter((d) => visible(d.key)).map((d) => ({ name: d.name, data: curves[d.key], kind: d.kind, color: d.color, dash: d.dash }))}
          />
          <div className="mt-3 flex flex-col gap-2">
            <DataTable caption="EV scenarios: assumption and unit effect" columns={cols} rows={rows} csvName="ev_scenarios" rowKey={(r) => r.key} />
            <Caption>
              {scoped
                ? `Showing ${formatInt(picked.length)} of ${formatInt(ev.summary.ev_series)} EV series that match your filters.`
                : `All ${formatInt(ev.summary.ev_series)} EV series; the scenario applies to ${formatInt(ev.summary.ev_series_scenario_applies)} of them (dormant, new and lifecycle-flagged series keep the base).`}
              {channelNote ? ' The channel filter does not apply: EV scenarios are stored by family, SKU, region and customer.' : ''} {ev.note}.
            </Caption>
          </div>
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
  return (
    <Section
      title={`Upswing persists, months 1 to ${q.max_horizon}`}
      description="The assumption that changed: recent year-on-year growth carries on and fades by half every few months, applied to the company total for the first months only."
    >
      <div className={`${kpiGrid} lg:grid-cols-4`}>
        <KpiTile label={`Extra units, months 1 to ${q.max_horizon}`} value={formatInt(q.units.delta)} detail={`${formatPct(q.units.delta_pct)} of the window total`} tone="good" source="scenarios.json" />
        <KpiTile label="Starting growth" value={formatSignedPct(q.g3)} detail="Latest quarter against the same quarter a year earlier" source="scenarios.json" />
        <KpiTile label="Fades by half every" value={`${formatInt(q.half_life_months)} months`} detail={`Limited to months 1 to ${formatInt(q.max_horizon)}`} source="scenarios.json" />
        <KpiTile label="Backtest of this rule" value={q.backtest_record.verdict} detail="Shown as a scenario only" tone="risk" source="scenarios.json" />
      </div>
      <Panel title="Company total: base forecast against the upswing">
        <TimelineLines
          months={months}
          label="Company total base forecast against the upswing scenario"
          lines={[
            { name: 'Base forecast', data: rows.map((r) => r.base), kind: 'forecast', dash: 'dashed' },
            { name: 'Upswing scenario', data: rows.map((r) => r.scenario), kind: 'scenario', dash: 'dashDot' },
            { name: 'Same month a year earlier', data: rows.map((r) => r.target), kind: 'plain', color: colors.shipments, dash: 'solid' },
          ]}
        />
        <div className="mt-2 flex flex-col gap-1">
          <Caption>{q.method}</Caption>
          {filtered ? <Caption>This scenario is stored for the company total only; your filters do not change it.</Caption> : null}
        </div>
      </Panel>
    </Section>
  );
}

function PricePanel({ s, channel }: { s: ScenariosJson; channel?: string }) {
  const all = records<{ Date: string; channel: string; month_role: string; rise_month: string; rise_pct: number; included_in_scenario: boolean; inclusion_reason: string; base: number; scenario: number; delta: number }>(
    s.price.by_channel_month,
  );
  const shown = all.filter((r) => !channel || r.channel === channel);
  const groups = Array.from(new Set(shown.map((r) => `${r.rise_month}|${r.month_role}`)));
  const channels = Array.from(new Set(all.map((r) => r.channel)));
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
  const palette = [colors.good, colors.risk, colors.history, colors.scenario];
  const roleSeries = roles.map((name, i) => ({
    name,
    color: palette[i % palette.length],
    data: channels.map((c) => {
      const row = shown.find((r) => r.channel === c && `${formatMonthLabel(r.Date)} (${r.month_role})` === name);
      return row ? row.delta : null;
    }),
  }));
  return (
    <Panel
      title="Price rise: pull-forward into December"
      description="The assumption that changed: customers buy ahead of an announced January price rise, then buy less in January. Applied only to channels where the last big rise showed a real effect."
    >
      {shown.length === 0 ? (
        <EmptyState title="No price scenario rows for this channel" hint="Clear the channel filter to see every channel." />
      ) : (
        <>
          <div className="grid items-start gap-4 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="mb-1 text-label font-semibold">Unit effect by channel and month</h3>
              <BarCompare
                categories={channels}
                highlight={channel ? [channel] : []}
                format={(v) => formatInt(v)}
                label="Price pull-forward unit effect by channel"
                className="h-64 w-full"
                series={roleSeries}
              />
            </div>
            <div className="min-w-0">
              <DataTable caption="Price pull-forward by rise and month" columns={cols} rows={byGroup} csvName="price_pull_forward" rowKey={(r) => r.group} />
            </div>
          </div>
          <div className="mt-2 flex flex-col gap-1">
            <Caption>{s.price.summary.base_assumption}</Caption>
            <Caption>
              Applied to: {s.price.summary.channels_included.join(', ')}. Left at base as noise: {s.price.summary.channels_excluded_as_noise.join(', ')}.
            </Caption>
          </div>
        </>
      )}
    </Panel>
  );
}

function OrionPanel({ s, filters }: { s: ScenariosJson; filters: FilterState }) {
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
  const inScope = (!filters.customer || filters.customer === sum.customer) && (!filters.region || filters.region === sum.region);
  const monthRows = pt ? all.filter((r) => r.what_if === pt.what && sum.months.includes(r.Date)) : [];
  const total = pt ? all.find((r) => r.what_if === pt.what && !sum.months.includes(r.Date)) : undefined;
  const cols: Column<(typeof points)[number]>[] = [
    { key: 'w', header: 'Depth point', value: (r) => r.what },
    { key: 'sh', header: 'Orders kept', numeric: true, value: (r) => r.share, render: (r) => formatPct(r.share) },
    { key: 'u', header: 'Units, both months', numeric: true, value: (r) => all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.orion_na_units_p50, render: (r) => formatInt(all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.orion_na_units_p50) },
    { key: 'c', header: 'Effect against base P50', numeric: true, value: (r) => all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.change_vs_base_p50, render: (r) => { const v = all.find((x) => x.what_if === r.what && !sum.months.includes(x.Date))?.change_vs_base_p50 ?? 0; return <span className={v < 0 ? 'font-medium text-risk' : v > 0 ? 'font-medium text-good' : undefined}>{v > 0 ? '+' : ''}{formatInt(v)}</span>; } },
  ];
  return (
    <Panel
      title={`Orion shutdown depth: ${sum.customer}, ${sum.region}`}
      description={`The assumption that changed: how much of normal ordering ${sum.customer} keeps during the planned shutdown (${sum.months.map(formatMonthLabel).join(' and ')}). ${sum.label}.`}
    >
      {!inScope ? (
        <Note tone="neutral" className="mb-3">
          Your filters leave out {sum.customer} in {sum.region}. The scenario below is shown for reference and does not change with them.
        </Note>
      ) : null}
      {pt ? (
        <div className="grid items-start gap-4 lg:grid-cols-12">
          <div className="flex min-w-0 flex-col gap-3 lg:col-span-5">
            <label className="flex flex-col gap-2 text-label">
              <span className="font-semibold">Depth point: {pt.what}</span>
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
              <span className="flex justify-between text-caption text-ink-2">
                <span>{points[0].what}</span>
                <span>{points[points.length - 1].what}</span>
              </span>
            </label>
            <dl className="grid grid-cols-2 gap-x-4 border-t border-rule/70 pt-3">
              <div className="min-w-0">
                <dt className="text-label text-ink-2">Orders kept</dt>
                <dd className="mt-1 font-display text-section font-semibold tabular-nums">{formatPct(pt.share)}</dd>
                <dd className="text-caption text-ink-2">Shutdown depth {formatPct(pt.depth)}</dd>
              </div>
              <div className="min-w-0">
                <dt className="text-label text-ink-2">Effect against base P50</dt>
                <dd className={cn('mt-1 font-display text-section font-semibold tabular-nums', total && total.change_vs_base_p50 < 0 ? 'text-risk' : total && total.change_vs_base_p50 > 0 ? 'text-good' : undefined)}>
                  {total ? `${total.change_vs_base_p50 > 0 ? '+' : ''}${formatInt(total.change_vs_base_p50)}` : '-'}
                </dd>
                {total ? <dd className="text-caption text-ink-2">{formatInt(total.orion_na_units_p50)} units in both months</dd> : null}
              </div>
            </dl>
          </div>
          <div className="min-w-0 lg:col-span-7">
            <BarCompare
              categories={monthRows.map((r) => formatMonthLabel(r.Date))}
              format={(v) => formatInt(v)}
              label="Orion North America units in the shutdown months: no effect, stored base and selected depth"
              className="h-64 w-full"
              series={[
                { name: 'No shutdown effect', data: monthRows.map((r) => r.unadjusted_units), color: colors.shipments },
                { name: 'Base forecast P50', data: monthRows.map((r) => r.stored_base_p50_units), color: colors.forecast },
                { name: 'Selected depth', data: monthRows.map((r) => r.orion_na_units_p50), color: colors.scenario },
              ]}
            />
          </div>
        </div>
      ) : (
        <EmptyState title="No stored Orion scenario" hint="The export has no depth points." />
      )}
      <div className="mt-3 flex flex-col gap-2">
        <DataTable caption="Orion shutdown depth points" columns={cols} rows={points} csvName="orion_depth_points" rowKey={(r) => r.what} />
        <Caption>{sum.how_applied}. {formatInt(sum.series)} series are affected.</Caption>
      </div>
    </Panel>
  );
}

function MacroPanel({ s }: { s: ScenariosJson }) {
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
  return (
    <Panel
      title="Macro support: what the indicators can and cannot change"
      description="Macro indicators support monitoring and what-if overlays on the few pairs whose lead holds in both halves of history. They do not move the base forecast."
      actions={<Link href="/forecast/macro/" className="inline-flex min-h-10 items-center text-label font-medium text-history underline max-lg:min-h-11">Open the lead and lag heatmap</Link>}
    >
      <div className="flex flex-col gap-3">
        <p className="text-body">
          {formatInt(s.macro.n_stable)} of {formatInt(s.macro.n_pairs)} family and indicator pairs are stable enough for a what-if. {s.macro.statement}
        </p>
        <DataTable caption="Macro pairs allowed in a what-if" columns={cols} rows={pairs} csvName="macro_stable_pairs" rowKey={(r) => `${r.Family_Code}-${r.indicator}`} />
        <div>
          <h3 className="mb-1 text-label font-semibold">Did macro-widened intervals help? {s.macro_interval_test.kept_any ? 'Some were kept.' : 'None was kept.'}</h3>
          <ul className="grid gap-x-6 text-label sm:grid-cols-2">
            {tests.map(([name, r]) => (
              <li key={name} className="border-t border-rule/70 py-2 first:border-t-0 sm:[&:nth-child(2)]:border-t-0">
                <span className="font-semibold">{name.replace(/_/g, ' ')}</span>: late pinball loss {r.late_pinball_sum_current.toFixed(4)} now, {r.late_pinball_sum_widened.toFixed(4)} widened. {r.keep ? 'Kept.' : 'Not kept.'}
              </li>
            ))}
          </ul>
          <div className="mt-1"><Caption>{s.macro_interval_test.design}</Caption></div>
        </div>
      </div>
    </Panel>
  );
}
