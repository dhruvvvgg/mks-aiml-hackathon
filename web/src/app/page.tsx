'use client';

import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Insight } from '@/components/Insight';
import { PageFrame, PageGrid } from '@/components/PageFrame';
import { Reveal } from '@/components/Reveal';
import { ExecutiveOverview } from '@/components/today/ExecutiveOverview';
import { Headline } from '@/components/today/Headline';
import { TopActions } from '@/components/today/TopActions';
import { UpcomingEvents } from '@/components/today/UpcomingEvents';
import { useJson, useMonths } from '@/lib/data';
import { tableObjects, type AccuracyFile, type ActionsFile, type FiltersFile, type LandingFile } from '@/lib/dataTypes';
import { useSelection } from '@/lib/useSelection';
import { useMemo } from 'react';

/**
 * Today: what a planner reads in two minutes. Headline, top actions, upcoming events, then the executive overview.
 * Headline tiles follow the filters where the export has that slice (otherwise they say portfolio); actions and events are portfolio-level (landing.json); the timeline follows the filters.
 */
export default function TodayPage() {
  const landing = useJson<LandingFile>('landing');
  const accuracy = useJson<AccuracyFile>('accuracy');
  const actions = useJson<ActionsFile>('actions');
  const filters = useJson<FiltersFile>('filters');
  const months = useMonths();
  const sel = useSelection();

  const skuNames = useMemo(() => {
    const out: Record<string, string> = {};
    tableObjects<{ SKU_ID: string; SKU_Description: string }>(filters.data?.skus).forEach((r) => (out[r.SKU_ID] = r.SKU_Description));
    return out;
  }, [filters.data]);

  const l = landing.data;
  return (
    <PageFrame
      title="Today"
      insight={<Insight view="today" />}
      note={
        sel.active ? (
          <p className="mt-1 max-w-[72ch] text-label text-ink-2">
            The headline tiles follow the filters where the export has that slice; a tile tagged as portfolio shows all data. The top actions and events cover all data. The executive overview below follows the filters.
          </p>
        ) : null
      }
    >
      {landing.error ? (
        <EmptyState title="Could not load the headline numbers" hint={`${landing.error.message}. Run the export step so the data files exist, then reload.`} kind="error" />
      ) : (
        <Reveal ready={Boolean(l)} placeholder={<LoadingState what="the headline numbers" className="min-h-[34rem]" />}>
          {l ? (
            <div className="flex min-w-0 flex-col gap-4">
              <Headline landing={l} accuracy={accuracy.data} actions={actions.data} forecastMonths={months.data?.forecastMonths.length ?? null} />
              <PageGrid>
                <TopActions className="xl:col-span-7" decisions={l.top5_decisions_for_tomorrow} totalSeries={l.actions.series_rows} />
                <UpcomingEvents className="xl:col-span-5" upcoming={l.landing.upcoming} skuNames={skuNames} forecastStart={months.data?.forecastStart ?? null} />
              </PageGrid>
            </div>
          ) : null}
        </Reveal>
      )}
      <ExecutiveOverview />
    </PageFrame>
  );
}
