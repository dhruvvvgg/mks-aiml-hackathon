'use client';

import { RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Insight } from '@/components/Insight';
import { Panel } from '@/components/Panel';
import { Reveal } from '@/components/Reveal';
import { TimelineChart, type TimelineMode } from '@/components/charts/TimelineChart';
import { MixPanel } from '@/components/today/MixPanel';
import { formatInt, formatUsd } from '@/lib/format';
import { useFilters } from '@/lib/filters';
import { useSelection } from '@/lib/useSelection';
import { useMemo } from 'react';

/**
 * Today, executive overview: one timeline of demand and the forecast from the first history month into the forecast,
 * with a units/revenue toggle, following the filters (selection from useSelection), then the mix table.
 * Revenue: recorded revenue in history (stored grains), P50 at the assumed prices in the forecast.
 */

const sum = (values: (number | null)[]) => values.reduce<number>((a, v) => a + (v ?? 0), 0);

export function ExecutiveOverview() {
  const sel = useSelection();
  const { reset } = useFilters();
  const { data, axis } = sel;

  const modes = useMemo<TimelineMode[]>(() => {
    if (!data) return [];
    const nH = data.nHistory;
    const fcRevenue = data.revenue.slice(nH);
    const avgPrice = sum(data.p50) > 0 ? sum(fcRevenue) / sum(data.p50) : null;
    const histRevenue = data.historyRevenue ? data.revenue.map((v, i) => (i < nH ? v : null)) : undefined;
    const fcOnly = data.revenue.map((v, i) => (i >= nH ? v : null));
    return [
      {
        id: 'units',
        label: 'Units',
        unit: 'units',
        format: formatInt,
        series: { history: data.demand, forecast: data.p50, p10: data.p10, p90: data.p90 },
        note: data.bandAvailable
          ? 'Band: P10 to P90 range for this selection, from the forecast hierarchy.'
          : 'No P10 to P90 range for this combination: ranges do not add up across series, so none is drawn.',
      },
      {
        id: 'revenue',
        label: 'Revenue',
        unit: 'USD',
        format: formatUsd,
        series: { history: histRevenue, forecast: fcOnly },
        historyName: 'Recorded revenue',
        forecastName: 'Forecast revenue (P50)',
        note: `Price assumption: the latest list prices carried forward${avgPrice != null ? `, about ${formatUsd(avgPrice)} per unit on average for this selection` : ''}. It is not a price forecast. ${data.historyRevenue ? 'History is the recorded revenue of the cleaned sales rows.' : 'History revenue is not available for this combination (summed series), so only forecast months are drawn.'}`,
      },
    ];
  }, [data]);

  if (sel.status === 'error') {
    return <EmptyState title="Could not load the selection" hint={`${sel.error?.message ?? 'Unknown error'}. Run the export step so the data files exist, then reload.`} kind="error" />;
  }

  return (
    <section aria-labelledby="exec-title" className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="exec-title" className="text-heading font-semibold">
          Executive overview
        </h2>
        <Insight view="executive" />
      </div>
      <Panel variant="primary"
        title="Demand and forecast timeline"
        description={
          sel.active
            ? 'Follows the filters above. History is reconstructed demand; the forecast is P50 with its P10 to P90 band where one exists.'
            : 'All products, regions and customers. History is reconstructed demand; the forecast is P50 with its P10 to P90 band.'
        }
      >
        <Reveal ready={sel.status !== 'loading' && Boolean(axis)} placeholder={<LoadingState what="the selection" shape="chart" className="h-[300px] lg:h-[340px]" />}>
          {sel.empty || !data || !axis ? (
            <EmptyState
              className="min-h-[300px] justify-center lg:min-h-[340px]"
              title="No series match these filters"
              hint="Broaden the selection: clear the SKU or customer first, or pick a different region."
              action={
                <Button variant="outline" onClick={reset}>
                  <RotateCcw aria-hidden />
                  Reset filters
                </Button>
              }
            />
          ) : (
            <TimelineChart
              months={axis.months}
              historyEnd={axis.historyEnd}
              forecastStart={axis.forecastStart}
              modes={modes}
              label="Timeline of monthly demand from the first history month into the forecast, with the forecast start marked"
            />
          )}
        </Reveal>
      </Panel>
      <MixPanel />
    </section>
  );
}
