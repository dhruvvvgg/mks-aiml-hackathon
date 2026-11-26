'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { bandSeries, colors, forecastSeam, seriesStyle } from '@/lib/chartTheme';
import { formatInt, formatMonthLabel } from '@/lib/format';
import { SIZE } from './consts';
import { seamOf } from '@/lib/timelineSeam';
import { monthNumber, yearOf, type Aggregate } from './seriesData';

export interface Marker {
  name: string;
  color: string;
  symbol: string;
  /**
   * Legend group. Markers that share a group are drawn as one series with one legend entry (the symbol shows the group;
   * each point keeps its own colour, and the hover names the type). Without it, every marker has its own legend entry.
   */
  group?: string;
  /** One point per month; y sits on the recorded line so the flag reads against the series. */
  points: { month: string; y: number }[];
}

interface SeriesChartProps {
  agg: Aggregate;
  forecastStart: string;
  label: string;
  markers?: Marker[];
  /** HTML added to the hover for one month (flagged points, lifecycle events). */
  extraHover?: (month: string) => string;
  className?: string;
}

export const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export const NAMES = {
  shipped: 'Recorded shipments',
  demand: 'Reconstructed demand',
  forecast: 'Forecast P50',
  band: 'P10 to P90 range',
} as const;

/** Year label on January only, so 113 months stay readable down to phone width. */
export const yearAxisLabel = (value: string) => (monthNumber(value) === 1 ? yearOf(value) : '');

/**
 * The three distinct series on one timeline: recorded shipments (pale, wide, underneath), reconstructed
 * demand (solid), forecast (dashed, forecast green) with the "Forecast starts" line and hatched field.
 */
export function SeriesChart({ agg, forecastStart, label, markers = [], extraHover, className }: SeriesChartProps) {
  const option = useMemo<EChartsOption>(() => {
    const last = agg.months[agg.months.length - 1];
    const hasForecast = agg.p50.some((v) => v != null);
    const series: unknown[] = [
      {
        ...seriesStyle.shipments,
        name: NAMES.shipped,
        data: agg.shipped,
        lineStyle: { ...seriesStyle.shipments.lineStyle, width: SIZE.shipmentsLine },
        z: 1,
      },
      { ...seriesStyle.history, name: NAMES.demand, data: agg.demand, z: 2, ...forecastSeam(forecastStart, last) },
    ];
    const legend: string[] = [NAMES.shipped, NAMES.demand];
    if (hasForecast) {
      series.push({ ...seriesStyle.forecast, name: NAMES.forecast, data: agg.p50, z: SIZE.zForecast });
      legend.push(NAMES.forecast);
      if (agg.bandValid && agg.p10.some((v) => v != null)) {
        const p10 = agg.p10.map((v) => v ?? 0);
        const p90 = agg.p90.map((v) => v ?? 0);
        const band = bandSeries(NAMES.band, p10, p90).map((s) => ({
          ...s,
          data: s.data.map((v, i) => (agg.p10[i] == null ? null : v)),
        }));
        series.push(...band);
        legend.push(NAMES.band);
      }
    }
    const glyph: Record<string, string> = { circle: '\u25CF', diamond: '\u25C6', triangle: '\u25B2', rect: '\u25A0' };
    const groupName = (m: Marker) => `${glyph[m.symbol] ?? ''} ${m.group}`.trim();
    const grouped = new Map<string, Marker[]>();
    for (const m of markers) {
      if (!m.points.length) continue;
      if (m.group) {
        grouped.set(groupName(m), [...(grouped.get(groupName(m)) ?? []), m]);
        continue;
      }
      series.push({
        type: 'scatter',
        name: m.name,
        data: m.points.map((p) => [p.month, p.y]),
        symbol: m.symbol,
        symbolSize: SIZE.markerLarge,
        itemStyle: { color: m.color, borderColor: colors.surface, borderWidth: 1 },
        z: SIZE.zMarker,
      });
      legend.push(m.name);
    }
    for (const [group, list] of grouped) {
      series.push({
        type: 'scatter',
        name: group,
        data: list.flatMap((m) => m.points.map((p) => ({ value: [p.month, p.y], itemStyle: { color: m.color, borderColor: colors.surface, borderWidth: 1 } }))),
        symbol: list[0].symbol,
        symbolSize: SIZE.markerLarge,
        itemStyle: { color: colors.ink2 },
        z: SIZE.zMarker,
      });
      legend.push(group);
    }
    return {
      legend: { type: 'scroll', data: legend.map((n) => (grouped.has(n) ? { name: n, icon: 'none' } : n)), top: 0, left: 0, right: 0, itemGap: SIZE.legendGap },
      grid: { top: markers.length > SIZE.manyMarkers ? SIZE.gridTopTall : SIZE.gridTop },
      tooltip: {
        trigger: 'axis',
        confine: true,
        extraCssText: `max-width:${SIZE.tooltipWidth}px;white-space:normal;`,
        formatter: (raw: unknown) => {
          const params = raw as { axisValue: string; dataIndex: number; seriesName: string; seriesType: string; value: unknown; marker: string }[];
          if (!params.length) return '';
          const month = params[0].axisValue;
          const idx = params[0].dataIndex;
          const lines = params
            .filter((p) => p.seriesType === 'line' && typeof p.value === 'number' && !p.seriesName.endsWith('base') && p.seriesName !== NAMES.band)
            .map((p) => `<div>${p.marker} ${esc(p.seriesName)}: <b>${formatInt(p.value as number)}</b> units</div>`);
          if (agg.bandValid && agg.p10[idx] != null && agg.p90[idx] != null) {
            lines.push(`<div>${esc(NAMES.band)}: <b>${formatInt(agg.p10[idx])}</b> to <b>${formatInt(agg.p90[idx])}</b></div>`);
          }
          const extra = extraHover ? extraHover(month) : '';
          return `<div><b>${esc(formatMonthLabel(month))}</b>${lines.join('')}${extra}</div>`;
        },
      },
      xAxis: {
        type: 'category',
        data: agg.months,
        boundaryGap: false,
        axisLabel: { interval: 0, formatter: yearAxisLabel, hideOverlap: true },
      },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
      series,
    } as EChartsOption;
  }, [agg, forecastStart, markers, extraHover]);

  const seam = useMemo(() => seamOf(agg.months, [{ series: { history: agg.demand, shipments: agg.shipped, forecast: agg.p50 } }]), [agg]);
  return (
    <div
      data-testid="series-chart"
      data-history-end={seam.lastHistory ?? ''}
      data-forecast-start={seam.firstForecast ?? ''}
      data-expected-forecast-start={forecastStart}
    >
      <EChart option={option} label={label} className={className ?? 'h-80 w-full max-sm:h-72'} />
    </div>
  );
}
