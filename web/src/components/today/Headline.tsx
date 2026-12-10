'use client';

import { config } from '@/config';
import { KpiTile, kpiGrid } from '@/components/KpiTile';
import { formatInt, formatMonthLabel, formatMonths, formatPct, formatSignedPct, formatUsd } from '@/lib/format';
import { tableObjects, type AccuracyFile, type ActionsFile, type LandingFile } from '@/lib/dataTypes';
import { useSelection } from '@/lib/useSelection';
import { changeFigure, forecastFigure, riskFigure, wapeFigure } from './figures';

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

const PORTFOLIO_TAG = 'Portfolio, filter not applied';

/** The first letter capital and one full stop: the export writes the range note as a lower-case clause. */
const sentence = (t: string) => {
  const s = t.trim();
  const up = s.charAt(0).toUpperCase() + s.slice(1);
  return /[.!?]$/.test(up) ? up : `${up}.`;
};

export function Headline({
  landing,
  accuracy,
  actions,
  forecastMonths,
}: {
  landing: LandingFile;
  accuracy: AccuracyFile | null;
  actions: ActionsFile | null;
  forecastMonths: number | null;
}) {
  const sel = useSelection();
  const l = landing.landing;
  const filtered = sel.active;
  // With filters the first two tiles follow the selection (monthly grain or summed series); until it loads they wait.
  const slice = filtered && sel.data && sel.plan && !sel.empty ? { f: forecastFigure(sel.data, sel.plan), c: changeFigure(sel.data, sel.plan) } : null;
  const waiting = filtered && !slice;
  const wape = wapeFigure(sel.filters, landing, accuracy);
  const risk = riskFigure(sel.filters, landing, actions);
  const naive = wape.naive;
  const [lo, hi] = slice ? (slice.f.band ?? [null, null]) : l.range_19m_sum_of_monthly_p10_p90;
  const [from, to] = l.forecast_window;
  const better = naive != null && wape.wape < naive;
  const p50 = slice ? slice.f.p50 : l.forecast_p50_19m_units;
  const next12 = slice ? slice.c.next : l.forecast_p50_first12m_units;
  const last12 = slice ? slice.c.last : l.history_last12_demand_units;
  const change = slice ? slice.c.change : l.change_vs_last12_demand;
  // a scope line only on a tile that differs from the page's filters: the portfolio figure shown while a filter is set
  const scopeTag = (portfolio: boolean) => (portfolio ? PORTFOLIO_TAG : undefined);
  const waitText = sel.empty ? 'No series' : 'Loading';
  const bandText = lo != null && hi != null ? `P10 to P90: ${formatInt(lo)} to ${formatInt(hi)}` : 'No P10 to P90 for this combination: ranges do not add up across series';
  return (
    <section aria-label="Headline numbers">
      <div className={`${kpiGrid} lg:grid-cols-4`}>
        <KpiTile
          compact
          className="max-lg:col-span-2"
          label={forecastMonths ? `Forecast demand, ${formatMonths(forecastMonths)} (P50)` : 'Forecast demand (P50)'}
          value={waiting ? waitText : formatInt(p50)}
          unit={waiting ? undefined : 'units'}
          detail={waiting ? undefined : `units, ${formatMonthLabel(from)} to ${formatMonthLabel(to)}. ${bandText}`}
          tag={scopeTag(false)}
          source={slice ? slice.f.source : 'landing.json'}
          extra={
            <>
              <p>{sentence(l.range_note)}</p>
              <dl className="flex flex-col gap-2">
                {(['P50', 'P10', 'P90'] as const).map((k) => (
                  <div key={k}>
                    <dt className="font-semibold text-ink">{k}</dt>
                    <dd className="text-ink-2">{landing.definitions[k]}</dd>
                  </div>
                ))}
              </dl>
            </>
          }
          footnote={
            slice
              ? 'Sum of the selection monthly P50 (unrounded). Today with no filter sums rounded point forecasts (landing.json), so the two differ slightly: rounding each series month adds up across thousands of series.'
              : 'Sum of rounded point forecasts (landing.json). The demand explorer sums the series files to one decimal and the accuracy page sums unrounded P50, so the totals differ slightly: rounding each series month adds up across thousands of series. Next month differs the same way.'
          }
        />
        <KpiTile
          compact
          label={`Next ${config.windows.mixMonths} months against the last ${config.windows.mixMonths}`}
          value={waiting ? waitText : formatSignedPct(change)}
          detail={waiting ? undefined : `${formatInt(next12)} forecast against ${formatInt(last12)} units of demand`}
          tag={scopeTag(false)}
          source={slice ? slice.c.source : 'landing.json'}
        />
        <KpiTile
          compact
          label="Backtest error (WAPE)"
          value={formatPct(wape.wape)}
          tone={better ? 'good' : 'neutral'}
          tag={scopeTag(wape.portfolio)}
          detail={naive != null ? `Seasonal naive: ${formatPct(naive)}. Lower is better.` : 'Seasonal naive figure not loaded.'}
          source={wape.source}
        />
        <KpiTile
          compact
          className="max-lg:col-span-2"
          label="Value at risk"
          value={risk.applicable ? formatUsd(risk.usd) : 'Not applicable'}
          tone={risk.applicable ? 'risk' : 'neutral'}
          tag={risk.applicable ? scopeTag(risk.portfolio) : 'No flagged series here'}
          detail={
            risk.applicable
              ? `${formatInt(risk.units)} units across ${formatInt(risk.series)} flagged series`
              : 'Value at risk is only defined for flagged series. None of the flagged series in the exception list match this selection, so there is no figure to show.'
          }
          source={risk.source}
        />
      </div>
    </section>
  );
}
