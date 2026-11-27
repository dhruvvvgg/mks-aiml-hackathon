'use client';

import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Insight } from '@/components/Insight';
import { CardGrid } from '@/components/CardGrid';
import { Note } from '@/components/Note';
import { PageFrame } from '@/components/PageFrame';
import { Reveal } from '@/components/Reveal';
import { ExecutiveOverview } from '@/components/today/ExecutiveOverview';
import { Headline } from '@/components/today/Headline';
import { MixPanel } from '@/components/today/MixPanel';
import { TopActions } from '@/components/today/TopActions';
import { UpcomingEvents } from '@/components/today/UpcomingEvents';
import { useJson, useMonths } from '@/lib/data';
import { tableObjects, type AccuracyFile, type ActionsFile, type FiltersFile, type LandingFile } from '@/lib/dataTypes';
import { useSelection } from '@/lib/useSelection';
import { useMemo } from 'react';

/**
 * Today: what a planner reads in two minutes. The four headline figures, the one full-width timeline, then the top actions and upcoming events side by side (a CardGrid: tops and bottoms flush, five rows each), and the mix tables folded away at the bottom.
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
          <Note tone="neutral" className="mt-2 max-w-[80ch]">
            The headline tiles follow the filters where the export has that slice; a tile tagged as portfolio shows all data. The actions and events cover all data.
          </Note>
        ) : null
      }
    >
      {landing.error ? (
        <EmptyState title="Could not load the headline numbers" hint={`${landing.error.message}. Run the export step so the data files exist, then reload.`} kind="error" />
      ) : (
        <Reveal ready={Boolean(l)} placeholder={<LoadingState what="the headline numbers" shape="kpis" />}>
          {l ? <Headline landing={l} accuracy={accuracy.data} actions={actions.data} forecastMonths={months.data?.forecastMonths.length ?? null} /> : null}
        </Reveal>
      )}
      <ExecutiveOverview />
      {landing.error ? null : (
        <Reveal ready={Boolean(l)} placeholder={<LoadingState what="the top actions and upcoming events" shape="cards" />}>
          {l ? (
            <CardGrid>
              <TopActions decisions={l.top5_decisions_for_tomorrow} totalSeries={l.actions.series_rows} />
              <UpcomingEvents upcoming={l.landing.upcoming} skuNames={skuNames} forecastStart={months.data?.forecastStart ?? null} />
            </CardGrid>
          ) : null}
        </Reveal>
      )}
      <MixPanel />
    </PageFrame>
  );
}
