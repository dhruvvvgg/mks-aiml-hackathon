'use client';

import { PageAside, PageSources } from '@/components/PageHeader';
import { InsightSentence } from '@/components/InsightSentence';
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
  // reserve the lede while insights.json loads, so the page below does not jump
  if (!data) return <div aria-hidden className="min-h-[3.75rem]" />;
  const rows = pickInsights(data, view, ids);
  if (rows.length === 0) return null;
  const [lede, ...more] = rows;
  const sources = [...new Set(rows.map((r) => r.source ?? '').filter(Boolean))];
  return (
    <div className={cn('flex flex-col', className)} data-insight-view={view}>
      <InsightSentence text={lede.text} reliable={sel.reliable} />
      {/* The sources of every sentence open from one (i) beside the page title. */}
      <PageSources id={view} sources={sources} />
      {/* The other sentences of the view fill the header's right-hand column, their first line level with the lede's. */}
      {more.length > 0 ? (
        <PageAside>
          <div data-insight-aside="" className="flex flex-1 flex-col gap-2 border-l border-rule-strong pl-4 text-callout text-ink-2">
            {more.map((r) => (
              <p key={r.id}>{r.text}</p>
            ))}
          </div>
        </PageAside>
      ) : null}
    </div>
  );
}
