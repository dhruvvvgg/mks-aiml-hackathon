'use client';

import { Panel } from '@/components/Panel';
import { LoadingState } from '@/components/LoadingState';
import { Reveal } from '@/components/Reveal';
import { colors, familyColors } from '@/lib/chartTheme';
import type { MonthlyFile } from '@/lib/dataTypes';
import { formatInt, formatSignedPct } from '@/lib/format';
import { mixFromMonthly, type MixRow } from '@/lib/mix';
import { useJson } from '@/lib/data';
import { config } from '@/config';

/**
 * Today, executive overview: mix by family, region and channel. For each key, demand in the last 12 history
 * months against the P50 forecast of the first 12 forecast months. Bars are shares of the grain total; the
 * figure is units. Portfolio-level (the filters shape the timeline above, not this table).
 */

const GRAINS = [
  { file: 'monthly/family', title: 'By family' },
  { file: 'monthly/region', title: 'By region' },
  { file: 'monthly/channel', title: 'By channel' },
] as const;

function Bar({ share, max, color }: { share: number; max: number; color: string }) {
  const width = max > 0 ? (share / max) * config.format.percentScale : 0;
  return (
    <span className="block h-1.5 w-full rounded-control bg-paper" aria-hidden>
      <span className="block h-full rounded-control" style={{ width: `${width}%`, background: color }} />
    </span>
  );
}

function MixTable({ title, rows, windowMonths, family }: { title: string; rows: MixRow[]; windowMonths: number; family?: boolean }) {
  const max = Math.max(0, ...rows.map((r) => Math.max(r.shareLast, r.shareNext)));
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-callout font-semibold text-ink">{title}</h3>
      <table className="w-full border-collapse text-callout tabular-nums">
        <caption className="sr-only">
          {title}: demand in the last {windowMonths} months against the forecast for the next {windowMonths} months
        </caption>
        <thead>
          <tr className="text-ink-2">
            <th scope="col" className="pb-1 text-left font-normal">
              <span className="sr-only">Name</span>
            </th>
            <th scope="col" className="pb-1 pl-2 text-right font-normal">
              Last {windowMonths}
            </th>
            <th scope="col" className="pb-1 pl-2 text-right font-normal">
              Next {windowMonths}
            </th>
            <th scope="col" className="pb-1 pl-2 text-right font-normal">
              Change
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.key} className="border-t border-rule align-top">
              <th scope="row" className="min-w-0 py-1.5 pr-2 text-left font-normal text-ink">
                <span className="flex items-center gap-1">
                  {family ? <span aria-hidden className="size-2 shrink-0 rounded-control" style={{ background: familyColors[r.key] ?? colors.ink3 }} /> : null}
                  <span className="truncate">{r.key}</span>
                </span>
                <span className="mt-1 flex flex-col gap-0.5">
                  <Bar share={r.shareLast} max={max} color={colors.history} />
                  <Bar share={r.shareNext} max={max} color={colors.forecast} />
                </span>
              </th>
              <td className="py-1.5 pl-2 text-right text-ink-2">{formatInt(r.last)}</td>
              <td className="py-1.5 pl-2 text-right text-ink">{formatInt(r.next)}</td>
              <td className="py-1.5 pl-2 text-right text-ink">{r.change == null ? '-' : formatSignedPct(r.change)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function MixGrain({ file, title }: { file: string; title: string }) {
  const { data, error, loading } = useJson<MonthlyFile>(file);
  const w = config.windows.mixMonths;
  if (error || (!loading && !data)) return <p className="text-callout text-risk">Could not load {file}.json</p>;
  return (
    <Reveal ready={!loading && Boolean(data)} placeholder={<LoadingState what={title.toLowerCase()} shape="table" />}>
      {data ? <MixTable title={title} rows={mixFromMonthly(data, w)} windowMonths={w} family={file === 'monthly/family'} /> : null}
    </Reveal>
  );
}

export function MixPanel() {
  const w = config.windows.mixMonths;
  return (
    <Panel
      collapsible
      keepMounted={false}
      title="Mix by family, region and channel"
      description={`Units in the last ${w} months of history against the P50 forecast for the next ${w} months.`}
      hint="In each row the upper bar is history and the lower bar is forecast; bar length is share of the total. These tables cover all series: the filters do not narrow them."
    >
      <div className="grid items-start gap-6 md:grid-cols-3 md:gap-6">
        {GRAINS.map((g) => (
          <MixGrain key={g.file} file={g.file} title={g.title} />
        ))}
      </div>
    </Panel>
  );
}
