'use client';

import { Note } from '@/components/Note';
import { useMemo, useRef, useState } from 'react';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { TablesPanel } from '@/components/TablesPanel';
import { config } from '@/config';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { colors, heatStyle } from '@/lib/chartTheme';
import { useActiveTheme } from '@/lib/theme';
import { useJson } from '@/lib/data';
import { isSet, single, useFilters, valueLabel } from '@/lib/filters';
import { formatInt } from '@/lib/format';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { Segmented } from '@/components/ui/segmented';
import { Caption } from './cells';
import { records } from './data';
import { ALL_FAMILIES } from './series';
import type { Table } from './data';
import { useSelection } from './selection';
import { cn, popSurface } from '@/lib/utils';

interface MacroJson {
  note: string;
  heatmap: Table;
  stable: { n_pairs: number; n_stable: number; statement: string; slope_unit: string };
}
interface Cell {
  Family_Code: string;
  indicator: string;
  lag: number;
  period: string;
  corr: number;
  n: number;
  is_best_lag: boolean;
  stable: boolean;
}

const PERIOD_LABEL: Record<string, string> = {
  full: 'Full history',
  first_half: 'First half of history',
  second_half: 'Second half of history',
  ex_covid: 'Full history without the Covid months',
};
const MINUS = '−';

const signed = (v: number) => (v < 0 ? `${MINUS}${Math.abs(v).toFixed(2)}` : v.toFixed(2));
const indicatorName = (s: string) => s.replace(/_/g, ' ');

const SECTIONS = [
  { id: 'heatmap', label: 'Heatmap' },
  { id: 'stability', label: 'Stability' },
  { id: 'tables', label: 'Tables' },
] as const;

type Period = 'full' | 'first_half' | 'second_half';
const PERIODS: ReadonlyArray<{ value: Period; label: string }> = [
  { value: 'full', label: 'Full history' },
  { value: 'first_half', label: 'First half' },
  { value: 'second_half', label: 'Second half' },
];

export function MacroView() {
  const sel = useSelection();
  const { filters } = useFilters();
  // the heatmap shows one family: with several selected it falls back to the unset behaviour (own picker)
  const filterFamily = single(filters, 'family');
  const macro = useJson<MacroJson>('macro');
  const [picked, setPicked] = useState<string | null>(null);
  const [period, setPeriod] = useState<Period>('full');
  const [covid, setCovid] = useState<'in' | 'out'>('in');

  return (
    <PageFrame
      title="Macro lead and lag"
      context={{
        monthsCovered: sel.monthsCovered,
        seriesCount: sel.seriesCount,
        rows: sel.rows,
        reliable: sel.reliable,
      }}
      insight={<Insights view="macro" reliable={sel.reliable} />}
      sections={SECTIONS}
    >
      <Loadable state={macro} what="the macro heatmap">
        {(m) => {
          const cells = records<Cell>(m.heatmap);
          const families = ALL_FAMILIES.filter((f) => cells.some((c) => c.Family_Code === f));
          const family = filterFamily && families.includes(filterFamily) ? filterFamily : (picked ?? families[0]);
          const mine = cells.filter((c) => c.Family_Code === family);
          const indicators = Array.from(new Set(mine.map((c) => c.indicator)));
          const lags = Array.from(new Set(mine.map((c) => c.lag))).sort((a, b) => a - b);
          // the full history can leave out the Covid months: that is its own stored period
          const shownPeriod = period === 'full' && covid === 'out' ? 'ex_covid' : period;
          return (
            <>
              <Note tone="amber" title="Correlational, not causal." hint={<p>{m.note}</p>}>
                Watched for early warning, not part of the forecast level.
              </Note>
              <Section id="heatmap" title="Heatmap" description="How strongly each indicator moves with the family's growth, by months of lead.">
                <div className={`${kpiGrid} lg:grid-cols-3`}>
                  <KpiTile label="Family and indicator pairs tested" value={formatInt(m.stable.n_pairs)} detail="each family against each indicator" />
                  <KpiTile label="Pairs whose lag holds in both halves" value={formatInt(m.stable.n_stable)} detail="pass the stability check" />
                  <KpiTile label="Pairs where the best lag shifts" value={formatInt(m.stable.n_pairs - m.stable.n_stable)} detail="The lag found in one half is not the lag in the other" />
                </div>
                {filterFamily && !families.includes(filterFamily) ? (
                  <EmptyState title="No macro data for this family" hint="Clear the family filter or pick another family." />
                ) : (
                  <>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                      {filterFamily ? (
                        <span className="text-callout text-ink-2">Family: {family} (from the filter)</span>
                      ) : (
                        <>
                          <Segmented label="Family" value={family} options={families.map((f) => ({ value: f, label: f }))} onChange={setPicked} compact />
                          {isSet(filters, 'family') ? (
                            <span className="text-callout text-ink-2">Shows one family at a time; the filter holds {valueLabel(filters, 'family')}.</span>
                          ) : null}
                        </>
                      )}
                      {period === 'full' ? (
                        <Segmented
                          label="Covid months"
                          value={covid}
                          options={[
                            { value: 'in', label: 'With Covid months' },
                            { value: 'out', label: 'Without Covid' },
                          ]}
                          onChange={setCovid}
                        />
                      ) : null}
                    </div>
                    <Panel
                      variant="primary"
                      title={`Correlation by lag, ${family}`}
                      description="Months of lead between the indicator and the family's growth."
                      hint="Darker means a stronger link; the sign is printed in the cell. The lag is the months of lead between the indicator and the family's year-on-year growth. The outlined cell is the best lag in that period."
                      actions={<Segmented label="Period of history" value={period} options={PERIODS} onChange={setPeriod} compact />}
                    >
                      <Heatmap title={PERIOD_LABEL[shownPeriod]} cells={mine} indicators={indicators} lags={lags} period={shownPeriod} />
                      <Scale />
                    </Panel>
                  </>
                )}
              </Section>
              {filterFamily && !families.includes(filterFamily) ? null : (
                <>
                  <Section id="stability" title="Stability" description="Whether the best lag found in the first half of the history is still the best in the second.">
                    <Panel title="Does the best lag hold in both halves?" description={m.stable.statement} hint={m.stable.statement}>
                      <StabilityTable cells={mine} indicators={indicators} family={family} />
                    </Panel>
                  </Section>
                  <Section id="tables" title="Tables" description="The full comparison of the best lag in each half.">
                    <TablesPanel
                      tables={[
                        {
                          id: 'best-lag',
                          label: 'Best lag',
                          title: `Best lag in each half, ${family}`,
                          description: 'A lag is only usable if it is the same in both halves. Most are not.',
                          hint: 'A lag is only usable if it is the same in both halves and the slope keeps its sign.',
                          render: () => <BestLagTable cells={mine} indicators={indicators} family={family} />,
                        },
                      ]}
                    />
                  </Section>
                </>
              )}
            </>
          );
        }}
      </Loadable>
    </PageFrame>
  );
}

/**
 * One heatmap: an indicator in each row (a 200 px label that never wraps, 28 px rows), a column per lag sharing the rest of the width, the strength as the
 * cell's colour and the signed correlation as its number, the best lag outlined, and a tooltip with the indicator, the lag and r.
 */
function Heatmap({ title, cells, indicators, lags, period }: { title: string; cells: Cell[]; indicators: string[]; lags: number[]; period: string }) {
  const grid = useMemo(() => cells.filter((c) => c.period === period), [cells, period]);
  const theme = useActiveTheme();
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ x: number; y: number; text: string[] } | null>(null);
  const show = (e: React.MouseEvent) => {
    const td = (e.target as HTMLElement).closest<HTMLElement>('td[data-tip]');
    const box = wrap.current?.getBoundingClientRect();
    if (!td || !box) return setTip(null);
    const r = td.getBoundingClientRect();
    setTip({ x: r.left - box.left + r.width / 2, y: r.top - box.top, text: (td.dataset.tip ?? '').split('|') });
  };
  return (
    <div ref={wrap} className="relative min-w-0" onMouseMove={show} onMouseLeave={() => setTip(null)}>
      <div tabIndex={0} role="region" aria-label={title} className="overflow-x-auto rounded-control focus-visible:outline-2 focus-visible:outline-focus">
        <table className="w-full min-w-[var(--heat-min)] table-fixed border-collapse text-footnote tabular-nums" style={{ '--heat-min': `${config.heat.labelPx + config.heat.bestPx + lags.length * config.heat.cellMinPx}px` } as React.CSSProperties}>
          <caption className="sr-only">{`Correlation of each indicator with the family's growth by lag in months, ${title}`}</caption>
          <colgroup>
            <col style={{ width: config.heat.labelPx }} />
            {lags.map((l) => (
              <col key={l} />
            ))}
            <col style={{ width: config.heat.bestPx }} />
          </colgroup>
          <thead>
            <tr className="h-7">
              <th scope="col" className="sticky left-0 z-10 bg-surface px-2 text-left text-footnote font-medium text-ink-2">Indicator</th>
              {lags.map((l) => (
                <th key={l} scope="col" className="px-1 text-center font-medium text-ink-2">{l}</th>
              ))}
              <th scope="col" className="px-2 text-right text-footnote font-medium text-ink-2">Best lag</th>
            </tr>
          </thead>
          <tbody>
            {indicators.map((ind) => {
              const row = grid.filter((c) => c.indicator === ind);
              const best = row.find((c) => c.is_best_lag);
              return (
                <tr key={ind} className="h-7 border-t border-rule">
                  <th scope="row" className="sticky left-0 z-10 bg-surface px-2 text-left text-callout font-normal">
                    <span className="flex items-center gap-1.5 whitespace-nowrap">
                      <span className="truncate" title={indicatorName(ind)}>{indicatorName(ind)}</span>
                      {row.some((c) => c.stable) ? <span className="shrink-0 rounded-full bg-[color-mix(in_srgb,var(--good)_var(--chip-mix),var(--surface))] px-1.5 text-footnote font-medium text-good">holds</span> : null}
                    </span>
                  </th>
                  {lags.map((l) => {
                    const c = row.find((x) => x.lag === l);
                    if (!c) return <td key={l} className="px-1 text-center text-ink-2">-</td>;
                    const strength = Math.abs(c.corr);
                    return (
                      <td
                        key={l}
                        data-tip={`${indicatorName(ind)}|Lag ${l} months|r = ${signed(c.corr)}${c.is_best_lag ? '|Best lag' : ''}`}
                        className={cn('px-1 text-center', c.is_best_lag && 'font-bold outline-2 -outline-offset-2 outline-ink')}
                        style={heatStyle(colors.history, strength, theme)}
                      >
                        {signed(c.corr)}
                      </td>
                    );
                  })}
                  <td className="px-2 text-right text-callout font-semibold">{best ? formatInt(best.lag) : '-'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {tip ? (
        <div role="tooltip" data-heat-tooltip="" style={{ left: tip.x, top: tip.y }} className={cn(popSurface, 'pointer-events-none absolute -translate-x-1/2 -translate-y-full whitespace-nowrap px-3 py-2 text-footnote')}>
          {tip.text.map((t, i) => (
            <p key={t} className={i === 0 ? 'font-semibold' : 'tabular-nums text-ink-2'}>{t}</p>
          ))}
        </div>
      ) : null}
    </div>
  );
}

function Scale() {
  const theme = useActiveTheme();
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-footnote text-ink-2" aria-label="Colour scale: empty is no link, solid blue is a strong link">
      <span>No link</span>
      <span className="flex overflow-hidden rounded-control border border-rule" aria-hidden>
        {config.heat.steps.map((v) => (
          <span key={v} className="h-3 w-8" style={heatStyle(colors.history, v, theme)} />
        ))}
      </span>
      <span>Strong link (absolute correlation)</span>
      <span className="ml-2 inline-flex items-center gap-1">
        <span className="inline-block size-4 rounded-control outline-2 -outline-offset-2 outline-ink" aria-hidden />
        Best lag in that half
      </span>
    </div>
  );
}

function bestLagRows(cells: Cell[], indicators: string[]) {
  return indicators.map((ind) => {
    const pick = (period: string) => cells.find((c) => c.indicator === ind && c.period === period && c.is_best_lag);
    const a = pick('first_half');
    const b = pick('second_half');
    const full = pick('full');
    return {
      ind,
      first: a?.lag ?? null,
      second: b?.lag ?? null,
      full: full?.lag ?? null,
      same: a && b ? a.lag === b.lag : null,
      stable: cells.some((c) => c.indicator === ind && c.stable),
      corrA: a?.corr ?? null,
      corrB: b?.corr ?? null,
    };
  });
}

/** The best lag of every indicator in each half, and whether it holds: eight short rows. */
function StabilityTable({ cells, indicators, family }: { cells: Cell[]; indicators: string[]; family: string }) {
  const rows = bestLagRows(cells, indicators);
  const head = 'px-3 text-footnote font-medium text-ink-2';
  return (
    <table className="w-full border-collapse text-callout tabular-nums">
        <caption className="sr-only">{`Best lag per indicator in each half of the history, and whether it holds, for ${family}`}</caption>
        <thead>
          <tr className="h-8 border-b border-rule-strong">
            <th scope="col" className={cn(head, 'text-left')}>Indicator</th>
            <th scope="col" className={cn(head, 'text-right')}>First half best lag</th>
            <th scope="col" className={cn(head, 'text-right')}>Second half best lag</th>
            <th scope="col" className={cn(head, 'text-right')}>Verdict</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.ind} className="h-8 border-b border-rule last:border-b-0">
              <th scope="row" className="px-3 py-1 text-left font-normal">{indicatorName(r.ind)}</th>
              <td className="px-3 text-right">{r.first === null ? 'none' : formatInt(r.first)}</td>
              <td className="px-3 text-right">{r.second === null ? 'none' : formatInt(r.second)}</td>
              <td className={cn('px-3 text-right font-medium', r.stable ? 'text-good' : 'text-ink-2')}>{r.stable ? 'Holds' : 'Shifts'}</td>
            </tr>
          ))}
        </tbody>
      </table>
  );
}

function BestLagTable({ cells, indicators, family }: { cells: Cell[]; indicators: string[]; family: string }) {
  const rows = bestLagRows(cells, indicators);
  const cols: Column<(typeof rows)[number]>[] = [
    { key: 'i', header: 'Indicator', value: (r) => indicatorName(r.ind) },
    { key: 'a', header: 'Best lag, first half', numeric: true, value: (r) => r.first, render: (r) => formatInt(r.first) },
    { key: 'b', header: 'Best lag, second half', numeric: true, value: (r) => r.second, render: (r) => formatInt(r.second) },
    { key: 'f', header: 'Best lag, full history', numeric: true, value: (r) => r.full, render: (r) => formatInt(r.full) },
    { key: 'ca', header: 'Correlation at best lag, first half', numeric: true, value: (r) => r.corrA, render: (r) => (r.corrA === null ? '-' : signed(r.corrA)) },
    { key: 'cb', header: 'Correlation at best lag, second half', numeric: true, value: (r) => r.corrB, render: (r) => (r.corrB === null ? '-' : signed(r.corrB)) },
    { key: 's', header: 'Same lag in both halves', value: (r) => (r.same === null ? null : r.same ? 'Yes' : 'No') },
    { key: 'st', header: 'Passes the stability check', value: (r) => (r.stable ? 'Yes' : 'No') },
  ];
  return (
    <>
      <DataTable caption={`Best lag by half for ${family}`} columns={cols} rows={rows} csvName={`macro_best_lag_${family}`} rowKey={(r) => r.ind} />
      <div className="mt-3">
        <Caption>Correlation is not causation. These links are watched for early warning and used in what-if overlays only for the pairs that pass the check.</Caption>
      </div>
    </>
  );
}
