'use client';

import { Hint } from '@/components/Hint';
import { InsightSentence, InsightSources } from '@/components/InsightSentence';
import { useJson } from '@/lib/data';
import type { InsightRow, InsightsFile } from '@/lib/dataTypes';
import { useSelection } from '@/lib/useSelection';
import { cn } from '@/lib/utils';

/**
 * <Insight view="today" /> shows the computed sentences of one view from insights.json
 * (text, numbers and source are written at export time; nothing is composed here).
 *
 *   view   the view id in insights.json: today, executive, data_health, demand_explorer, anomaly_monitor,
 *          forecast_accuracy, lifecycle, stockouts, p90_exposure, whatif, macro, exceptions, download
 *   ids    optional list of insight ids to show, in that order (default: every sentence of the view)
 *   scope  "portfolio" (default): the sentences describe all data, so they are hidden as soon as a filter is set;
 *          "always": show them regardless of filters (still hidden when the selection is thin)
 *
 * Hidden when the selection is thin (reliable === false). While data loads it renders nothing.
 */

export function pickInsights(file: InsightsFile | null | undefined, view: string, ids?: string[]): InsightRow[] {
  const rows = (file?.insights ?? []).filter((i) => i.view === view);
  if (!ids) return rows;
  return ids.map((id) => rows.find((r) => r.id === id)).filter((r): r is InsightRow => Boolean(r));
}

interface InsightProps {
  view: string;
  ids?: string[];
  scope?: 'portfolio' | 'always';
  className?: string;
}

export function Insight({ view, ids, scope = 'portfolio', className }: InsightProps) {
  const { data } = useJson<InsightsFile>('insights');
  const sel = useSelection();
  if (sel.reliable === false) return null;
  if (scope === 'portfolio' && sel.active) return null;
  // reserve the lede and the Sources row while insights.json loads, so the page below does not jump
  if (!data) return <div aria-hidden className="min-h-[3.75rem]" />;
  const rows = pickInsights(data, view, ids);
  if (rows.length === 0) return null;
  const [lede, ...more] = rows;
  return (
    <div className={cn('flex flex-col', className)} data-insight-view={view}>
      <div className="flex items-start gap-1">
        <InsightSentence text={lede.text} reliable={sel.reliable} />
        {more.length > 0 ? (
          <span className="-my-2.5 shrink-0">
            <Hint label="this page" ariaLabel="More about this page">
              <div className="flex flex-col gap-2">
                {more.map((r) => (
                  <p key={r.id}>{r.text}</p>
                ))}
              </div>
            </Hint>
          </span>
        ) : null}
      </div>
      <InsightSources sources={rows.map((r) => r.source ?? '')} />
    </div>
  );
}
