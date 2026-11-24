'use client';

import { config } from '@/config';
import { Hint } from '@/components/Hint';
import { KpiTile } from '@/components/KpiTile';
import { formatInt, formatMonthLabel, formatMonths, formatPct, formatSignedPct, formatUsd } from '@/lib/format';
import { tableObjects, type AccuracyFile, type LandingFile } from '@/lib/dataTypes';

/**
 * Today: the four headline figures. Everything here is portfolio-level and comes from landing.json
 * (P10 to P90 is the sum of the monthly total-level ranges from the hierarchy, never summed rows) and the
 * seasonal naive error from accuracy.json.
 */

export function seasonalNaiveWape(accuracy: AccuracyFile | null | undefined): number | null {
  const all = tableObjects<{ dimension: string; subset: string; wape_snaive: number }>(accuracy?.segments).find(
    (r) => r.dimension === 'all' && r.subset === 'all origins',
  );
  return all?.wape_snaive ?? null;
}

export function Headline({
  landing,
  accuracy,
  forecastMonths,
}: {
  landing: LandingFile;
  accuracy: AccuracyFile | null;
  forecastMonths: number | null;
}) {
  const l = landing.landing;
  const naive = seasonalNaiveWape(accuracy);
  const [lo, hi] = l.range_19m_sum_of_monthly_p10_p90;
  const [from, to] = l.forecast_window;
  const better = naive != null && l.backtest_reliability.row_wape < naive;
  return (
    <section aria-label="Headline numbers" className="flex flex-col gap-2">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <KpiTile
          className="col-span-2 lg:col-span-1"
          label={forecastMonths ? `Forecast demand, ${formatMonths(forecastMonths)} (P50)` : 'Forecast demand (P50)'}
          value={formatInt(l.forecast_p50_19m_units)}
          detail={`units, ${formatMonthLabel(from)} to ${formatMonthLabel(to)}. P10 to P90: ${formatInt(lo)} to ${formatInt(hi)}`}
          source="landing.json"
        />
        <KpiTile
          label={`Next ${config.windows.mixMonths} months against the last ${config.windows.mixMonths}`}
          value={formatSignedPct(l.change_vs_last12_demand)}
          detail={`${formatInt(l.forecast_p50_first12m_units)} forecast against ${formatInt(l.history_last12_demand_units)} units of demand`}
          source="landing.json"
        />
        <KpiTile
          label="Backtest error (WAPE)"
          value={formatPct(l.backtest_reliability.row_wape)}
          tone={better ? 'good' : 'neutral'}
          detail={naive != null ? `Seasonal naive: ${formatPct(naive)}. Lower is better.` : 'Seasonal naive figure not loaded.'}
          source="landing.json, accuracy.json"
        />
        <KpiTile
          className="col-span-2 lg:col-span-1"
          label="Value at risk"
          value={formatUsd(landing.actions.value_at_risk_exception_headline_usd)}
          tone="risk"
          detail={`${formatInt(landing.actions.units_at_risk_exception_headline)} units across ${formatInt(landing.actions.series_rows)} flagged series`}
          source="landing.json"
        />
      </div>
      <p className="flex flex-wrap items-center gap-x-1 text-label text-ink-2">
        <span>{l.range_note}</span>
        <Hint label="P10, P50 and P90">
          <dl className="flex flex-col gap-2">
            {(['P50', 'P10', 'P90'] as const).map((k) => (
              <div key={k}>
                <dt className="font-semibold text-ink">{k}</dt>
                <dd className="text-ink-2">{landing.definitions[k]}</dd>
              </div>
            ))}
          </dl>
        </Hint>
      </p>
    </section>
  );
}
