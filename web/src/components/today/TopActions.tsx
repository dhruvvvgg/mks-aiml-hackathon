'use client';

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { Panel } from '@/components/Panel';
import { formatInt, formatUsd } from '@/lib/format';
import type { Decision } from '@/lib/dataTypes';
import { exceptionHref } from '@/lib/links';
import { config } from '@/config';
import { cn } from '@/lib/utils';

/** Today: the top planner actions (landing.json top5_decisions_for_tomorrow, from plan_actions), each linking to the exception list. */

const firstStep = (action: string) => action.split('; also:')[0] ?? action;

export function TopActions({ decisions, totalSeries }: { decisions: Decision[]; totalSeries: number }) {
  const shown = decisions.slice(0, config.windows.topActions);
  return (
    <Panel variant="default"
      title="Top planner actions"
      description="Ranked by value at risk (units at risk times the assumed price). Select one to open it in the exception list."
      className="flex flex-col"
    >
      <ol className="flex flex-col divide-y divide-rule">
        {shown.map((d) => (
          <li key={d.series} className="first:pt-0 last:pb-0">
            <Link
              href={exceptionHref(d.series)}
              className={cn(
                'group -mx-2 grid min-h-11 grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-1 rounded-control px-2 py-2 transition-colors duration-150 hover:bg-accent',
              )}
            >
              <span className="mt-0.5 grid size-6 place-items-center rounded-control bg-paper text-label font-semibold tabular-nums text-ink-2">{d.rank}</span>
              <span className="min-w-0">
                <span className="block font-semibold text-ink">{d.series}</span>
                <span className="block text-label text-ink-2">
                  {d.risk_type} · {d.owner} · {d.confidence} confidence · {formatInt(d.units_at_risk)} units
                </span>
                <span className="mt-1 line-clamp-2 block text-label text-ink">{firstStep(d.suggested_action)}</span>
              </span>
              <span className="text-right">
                <span className="block font-semibold tabular-nums text-risk">{formatUsd(d.value_at_risk_usd)}</span>
                <span className="block text-caption text-ink-2">at risk</span>
              </span>
            </Link>
          </li>
        ))}
      </ol>
      <Link
        href={exceptionHref()}
        className="mt-3 inline-flex min-h-10 items-center gap-1 self-start rounded-control text-label font-semibold text-history underline-offset-2 hover:underline max-lg:min-h-11"
      >
        Open the exception list ({formatInt(totalSeries)} flagged series)
        <ArrowRight className="size-4" aria-hidden />
      </Link>
    </Panel>
  );
}
