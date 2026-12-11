'use client';

import { RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { pickInsights } from '@/components/Insight';
import { Panel } from '@/components/Panel';
import { Reveal } from '@/components/Reveal';
import { TimelineChart, type TimelineMode } from '@/components/charts/TimelineChart';
import { chartBox, chartVars } from '@/lib/chartTheme';
import { formatInt, formatUsd } from '@/lib/format';
import { useFilters } from '@/lib/filters';
import { useSelection } from '@/lib/useSelection';
import { useMemo, useState } from 'react';
import { Segmented } from '@/components/ui/segmented';
import { useJson } from '@/lib/data';
import type { InsightsFile, LandingFile } from '@/lib/dataTypes';

/**
 * Today, executive overview: one timeline of demand and the forecast from the first history month into the forecast,
 * with a units/revenue toggle, following the filters (selection from useSelection). It is the page's one full-width chart.
 * Revenue: recorded revenue in history (stored grains), P50 at the assumed prices in the forecast.
 */

const sum = (values: (number | null)[]) => values.reduce<number>((a, v) => a + (v ?? 0), 0);

export function ExecutiveOverview() {
  const sel = useSelection();
  const { reset } = useFilters();
  const { data, axis } = sel;
  const insights = useJson<InsightsFile>('insights');
  const landing = useJson<LandingFile>('landing');
  const [modeId, setModeId] = useState('units');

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

  const note = landing.data?.landing.range_note;
  const defs = landing.data?.definitions;
  const readMore = (
    <>
      <div className="flex flex-col gap-2">
        {sel.active ? null : (insights.data ? pickInsights(insights.data, 'executive') : []).map((r) => <p key={r.id}>{r.text}</p>)}
        {landing.data ? (
          <dl className="flex flex-col gap-2">
            {(['P50', 'P10', 'P90'] as const).map((k) => (
              <div key={k}>
                <dt className="font-semibold text-ink">{k}</dt>
                <dd className="text-ink-2">{defs?.[k]}</dd>
              </div>
            ))}
          </dl>
        ) : null}
        {note ? <p className="text-footnote text-ink-2">{note.charAt(0).toUpperCase() + note.slice(1)}.</p> : null}
      </div>
    </>
  );

  return (
    <Panel
      variant="primary"
      title={modeId === 'revenue' ? 'Revenue and forecast timeline (USD)' : 'Demand and forecast timeline (units)'}
      description={sel.active ? 'Follows the filters. History is reconstructed demand; the forecast is P50 with its P10 to P90 band.' : 'All products, regions and customers. History is reconstructed demand; the forecast is P50 with its P10 to P90 band.'}
      hint={readMore}
      actions={modes.length > 1 ? <Segmented label="Chart values" value={modeId} options={modes.map((m) => ({ value: m.id, label: m.label }))} onChange={setModeId} /> : undefined}
    >
      <Reveal ready={sel.status !== 'loading' && Boolean(axis)} placeholder={<div style={chartVars('hero')}><LoadingState what="the selection" shape="chart" className={chartBox} /></div>}>
        {sel.empty || !data || !axis ? (
          <EmptyState
            className="justify-center"
            title="No series match these filters"
            hint="Broaden the selection: clear the SKU or customer first, or pick a different region."
            action={
              <Button variant="bordered" onClick={reset}>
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
            modeId={modeId}
            label="Timeline of monthly demand from the first history month into the forecast, with the forecast start marked"
          />
        )}
      </Reveal>
    </Panel>
  );
}
