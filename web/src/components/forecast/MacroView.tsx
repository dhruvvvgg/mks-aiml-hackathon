'use client';

import { Note } from '@/components/Note';
import { useMemo, useState } from 'react';
import { CardGrid } from '@/components/CardGrid';
import { PageFrame, Section } from '@/components/PageFrame';
import { InsetList, ListItem } from '@/components/ui/list';
import { config } from '@/config';
import { Panel } from '@/components/Panel';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { DataTable, type Column } from '@/components/DataTable';
import { EmptyState } from '@/components/EmptyState';
import { colors, heatStyle } from '@/lib/chartTheme';
import { useActiveTheme } from '@/lib/theme';
import { useJson } from '@/lib/data';
import { useFilters } from '@/lib/filters';
import { formatInt } from '@/lib/format';
import { Insights } from './insights';
import { Loadable } from './Loadable';
import { Segmented } from '@/components/ui/segmented';
import { Caption } from './cells';
import { records } from './data';
import { ALL_FAMILIES } from './series';
import type { Table } from './data';
import { useSelection } from './selection';
import { cn } from '@/lib/utils';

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

export function MacroView() {
  const sel = useSelection();
  const { filters } = useFilters();
  const macro = useJson<MacroJson>('macro');
  const [picked, setPicked] = useState<string | null>(null);
  const [wide, setWide] = useState('full');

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
    >
      <Loadable state={macro} what="the macro heatmap">
        {(m) => {
          const cells = records<Cell>(m.heatmap);
          const families = ALL_FAMILIES.filter((f) => cells.some((c) => c.Family_Code === f));
          const family = filters.family && families.includes(filters.family) ? filters.family : (picked ?? families[0]);
          const mine = cells.filter((c) => c.Family_Code === family);
          const indicators = Array.from(new Set(mine.map((c) => c.indicator)));
          const lags = Array.from(new Set(mine.map((c) => c.lag))).sort((a, b) => a - b);
          return (
            <>
              <Note tone="amber">
                {m.note}
              </Note>
              <div className={`${kpiGrid} lg:grid-cols-3`}>
                <KpiTile label="Family and indicator pairs tested" value={formatInt(m.stable.n_pairs)} detail="each family against each indicator" />
                <KpiTile label="Pairs whose lag holds in both halves" value={formatInt(m.stable.n_stable)} detail="pass the stability check" tone="risk" />
                <KpiTile label="Pairs where the best lag shifts" value={formatInt(m.stable.n_pairs - m.stable.n_stable)} detail="The lag found in one half is not the lag in the other" />
              </div>
              {filters.family && !families.includes(filters.family) ? (
                <EmptyState title="No macro data for this family" hint="Clear the family filter or pick another family." />
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
                    {filters.family ? (
                      <span className="text-callout text-ink-2">Family: {family} (from the filter)</span>
                    ) : (
                      <>
                        <span className="text-callout font-medium text-ink-2">Family</span>
                        <Segmented label="Family" value={family} options={families.map((f) => ({ value: f, label: f }))} onChange={setPicked} compact />
                      </>
                    )}
                  </div>
                  <Panel
                    variant="primary"
                    title={`Correlation by lag, ${family}`}
                    description="Months of lead between the indicator and the family's growth."
                    hint="Darker means a stronger link; the sign is printed in the cell. The lag is the months of lead between the indicator and the family's year-on-year growth."
                    actions={<Segmented label="Period" value={wide} options={[{ value: 'full', label: 'Full' }, { value: 'ex_covid', label: 'Without Covid' }]} onChange={setWide} />}
                  >
                    <Heatmap title={PERIOD_LABEL[wide]} cells={mine} indicators={indicators} lags={lags} period={wide} />
                    <Scale />
                  </Panel>
                  <CardGrid>
                    <Panel title="Stability finding: the best lag does not hold in the second half" description={m.stable.statement}>
                      <div className="grid gap-6">
                        <Heatmap title={PERIOD_LABEL.first_half} cells={mine} indicators={indicators} lags={lags} period="first_half" />
                        <Heatmap title={PERIOD_LABEL.second_half} cells={mine} indicators={indicators} lags={lags} period="second_half" />
                      </div>
                    </Panel>
                    <BestLagList cells={mine} indicators={indicators} family={family} />
                  </CardGrid>
                  <Section title="All lags" description="The full comparison of the best lag in each half.">
                    <Panel collapsible defaultOpen={false} keepMounted={false} title={`Best lag in each half, ${family}`} description="A lag is only usable if it is the same in both halves. Most are not." hint="A lag is only usable if it is the same in both halves and the slope keeps its sign.">
                      <BestLagTable cells={mine} indicators={indicators} family={family} />
                    </Panel>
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

function Heatmap({ title, cells, indicators, lags, period }: { title: string; cells: Cell[]; indicators: string[]; lags: number[]; period: string }) {
  const grid = useMemo(() => cells.filter((c) => c.period === period), [cells, period]);
  const theme = useActiveTheme();
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-callout font-semibold">{title}</h3>
      <div tabIndex={0} role="region" aria-label={title} className="overflow-x-auto rounded-control focus-visible:outline-2 focus-visible:outline-focus">
        <table className="w-full border-collapse text-footnote tabular-nums">
          <caption className="sr-only">{`Correlation of each indicator with the family's growth by lag in months, ${title}`}</caption>
          <thead className="bg-paper">
            <tr>
              <th scope="col" className="sticky left-0 z-10 min-w-36 bg-paper px-2 py-1 text-left text-callout font-semibold">Indicator</th>
              {lags.map((l) => (
                <th key={l} scope="col" className="px-1 py-1 text-center font-medium text-ink-2">{l}</th>
              ))}
              <th scope="col" className="px-2 py-1 text-right text-callout font-semibold">Best lag</th>
            </tr>
          </thead>
          <tbody>
            {indicators.map((ind) => {
              const row = grid.filter((c) => c.indicator === ind);
              const best = row.find((c) => c.is_best_lag);
              return (
                <tr key={ind} className="border-t border-rule">
                  <th scope="row" className="sticky left-0 z-10 bg-surface px-2 py-1 text-left text-callout font-normal">
                    {indicatorName(ind)}
                    {row.some((c) => c.stable) ? <span className="ml-1 rounded-full bg-[color-mix(in_srgb,var(--good)_8%,var(--surface))] px-1.5 text-footnote font-medium text-good">holds</span> : null}
                  </th>
                  {lags.map((l) => {
                    const c = row.find((x) => x.lag === l);
                    if (!c) return <td key={l} className="px-1 py-1 text-center text-ink-2">-</td>;
                    const strength = Math.abs(c.corr);
                    return (
                      <td
                        key={l}
                        title={`${indicatorName(ind)}, lag ${l}: correlation ${signed(c.corr)}, ${formatInt(c.n)} months${c.is_best_lag ? ', best lag' : ''}`}
                        className={cn('min-w-9 px-1 py-1.5 text-center', c.is_best_lag && 'font-bold outline-2 -outline-offset-2 outline-ink')}
                        style={heatStyle(colors.history, strength, theme)}
                      >
                        {signed(c.corr)}
                      </td>
                    );
                  })}
                  <td className="px-2 py-1 text-right text-callout font-semibold">{best ? formatInt(best.lag) : '-'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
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

/** The best lag of every indicator as an inset list: the indicator, the lag in each half, and whether it holds. */
function BestLagList({ cells, indicators, family }: { cells: Cell[]; indicators: string[]; family: string }) {
  const rows = bestLagRows(cells, indicators);
  return (
    <Panel title={`Best lag per indicator, ${family}`} description="Months of lead found in each half of the history. Most do not repeat." bodyClassName="px-0 pb-0">
      <InsetList flush label={`Best lag per indicator for ${family}`}>
        {rows.map((r) => (
          <ListItem
            key={r.ind}
            title={indicatorName(r.ind)}
            subtitle={`First half ${r.first === null ? 'none' : formatInt(r.first)}, second half ${r.second === null ? 'none' : formatInt(r.second)}, full history ${r.full === null ? 'none' : formatInt(r.full)}`}
            trailing={<span className={cn('text-callout font-medium', r.stable ? 'text-good' : 'text-ink-2')}>{r.stable ? 'Holds' : 'Shifts'}</span>}
          />
        ))}
      </InsetList>
    </Panel>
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
