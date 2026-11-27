'use client';

import Link from 'next/link';
import { Panel } from '@/components/Panel';
import { InsetList, ListItem } from '@/components/ui/list';
import { formatInt, formatUsd } from '@/lib/format';
import type { Decision } from '@/lib/dataTypes';
import { exceptionHref } from '@/lib/links';
import { config } from '@/config';

/** Today: the top planner actions (landing.json top5_decisions_for_tomorrow, from plan_actions) as an Apple inset list, each row linking to the exception list. */

const firstStep = (action: string) => action.split('; also:')[0] ?? action;

export function TopActions({ decisions, totalSeries, className }: { decisions: Decision[]; totalSeries: number; className?: string }) {
  const shown = decisions.slice(0, config.windows.topActions);
  return (
    <Panel title="Top planner actions" description="Ranked by value at risk. Select one to open it in the exception list." className={className} bodyClassName="px-0 pb-0">
      <InsetList ordered flush label="Top planner actions">
        {shown.map((d) => (
          <ListItem
            key={d.series}
            as={Link}
            href={exceptionHref(d.series)}
            leading={<span className="w-5 text-center text-callout font-semibold tabular-nums text-ink-2">{d.rank}</span>}
            title={d.series}
            subtitle={`${d.risk_type}: ${firstStep(d.suggested_action)}`}
            trailing={
              <span className="flex flex-col items-end leading-tight">
                <span className="font-semibold text-risk">{formatUsd(d.value_at_risk_usd)}</span>
                <span className="text-caption-1 text-ink-2">{formatInt(d.units_at_risk)} units</span>
              </span>
            }
          />
        ))}
      </InsetList>
      <Link
        href={exceptionHref()}
        className="interactive flex min-h-11 items-center justify-between gap-2 border-t border-rule px-4 text-callout font-medium text-tint hover:bg-fill-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus"
      >
        Open the exception list
        <span className="tabular-nums text-ink-2">{formatInt(totalSeries)} flagged series</span>
      </Link>
    </Panel>
  );
}
