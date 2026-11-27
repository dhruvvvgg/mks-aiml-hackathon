'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { chartSizes, colors, dashStyles, forecastSeam, seriesStyle } from '@/lib/chartTheme';
import { formatInt, formatMonthLabel } from '@/lib/format';
import { seamOf } from '@/lib/timelineSeam';

type Nums = Array<number | null>;

export interface LineSpec {
  name: string;
  data: Nums;
  kind: 'history' | 'shipments' | 'forecast' | 'scenario' | 'plain';
  /** Overrides the colour of a plain or scenario line. */
  color?: string;
  /** Dash override, for any kind: lines that share a hue family get different patterns. */
  dash?: 'solid' | 'dashed' | 'dotted' | 'dashDot';
}

export interface TimelineLinesProps {
  months: string[];
  lines: LineSpec[];
  /** Aggregate P10 to P90 band, drawn only where both ends exist. */
  band?: { name: string; p10: Nums; p90: Nums } | null;
  /** First forecast month: draws the "Forecast starts" line and the hatched field. */
  forecastStart?: string | null;
  /** Text alternative for the chart. */
  label: string;
  unit?: string;
  /** The chart standard (config.chart): "hero" for a page's timeline, "secondary" (default) for the rest, "multiple" for one of a set of small charts. */
  size?: 'hero' | 'secondary' | 'multiple';
  /** The HTML legend above the plot (two or more lines). False on small multiples. */
  legend?: boolean;
  /** False on small multiples: keep the seam line, drop its text, which would sit over the lines. */
  seamLabel?: boolean;
}

const dashType = (d?: LineSpec['dash']) => (d === 'dashDot' ? [...dashStyles.dashDot] : d);

const escape = (s: string) => s.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c] ?? c);

/** Line chart on a month axis in the Celeris style: solid history, dashed forecast, dotted scenarios, a band and the seam. */
export function TimelineLines({ months, lines, band, forecastStart, label, unit = 'units', size = 'secondary', legend = true, seamLabel = true }: TimelineLinesProps) {
  const option = useMemo<EChartsOption>(() => {
    const series: Array<Record<string, unknown>> = [];
    const hasBand = band && band.p10.some((v) => v !== null) && band.p90.some((v) => v !== null);
    if (hasBand && band) {
      const both = (i: number) => band.p10[i] !== null && band.p90[i] !== null;
      const stack = `band-${band.name}`;
      const base = { type: 'line', stack, symbol: 'none', silent: true, tooltip: { show: false }, lineStyle: { opacity: 0 }, emphasis: { disabled: true } };
      series.push({ ...base, name: `${band.name} base`, data: band.p10.map((v, i) => (both(i) ? v : null)), areaStyle: { opacity: 0 } });
      series.push({
        ...base,
        name: band.name,
        data: band.p90.map((v, i) => (both(i) && v !== null && band.p10[i] !== null ? v - (band.p10[i] as number) : null)),
        areaStyle: { color: colors.band },
      });
    }
    lines.forEach((line, idx) => {
      const preset =
        line.kind === 'history'
          ? seriesStyle.history
          : line.kind === 'shipments'
            ? seriesStyle.shipments
            : line.kind === 'forecast'
              ? seriesStyle.forecast
              : line.kind === 'scenario'
                ? seriesStyle.scenario
                : { type: 'line' as const, symbol: 'none', lineStyle: { color: line.color ?? colors.ink2, width: chartSizes.lineWidth, type: dashType(line.dash) ?? 'solid' }, itemStyle: { color: line.color ?? colors.ink2 } };
      const style =
        line.color && line.kind !== 'plain'
          ? { ...preset, lineStyle: { ...preset.lineStyle, color: line.color }, itemStyle: { color: line.color } }
          : preset;
      const dashed = line.dash && line.kind !== 'plain' ? { ...style, lineStyle: { ...style.lineStyle, type: dashType(line.dash) } } : style;
      const seam = forecastStart && idx === 0 ? forecastSeam(forecastStart, months[months.length - 1], seamLabel ? 'Forecast starts' : false) : {};
      series.push({ ...dashed, name: line.name, data: line.data, connectNulls: false, ...seam });
    });

    return {
      legend: { data: [...lines.map((l) => l.name), ...(hasBand && band ? [band.name] : [])] },
      tooltip: {
        trigger: 'axis',
        confine: true,
        formatter: (raw: unknown) => {
          const params = (Array.isArray(raw) ? raw : [raw]) as Array<{ axisValueLabel?: string; seriesName: string; value: number | null; marker: string; dataIndex: number }>;
          const first = params[0];
          if (!first) return '';
          const rows = params
            .filter((p) => p.value !== null && p.value !== undefined && lines.some((l) => l.name === p.seriesName))
            .map((p) => `<div>${p.marker}${escape(p.seriesName)}: <b>${formatInt(p.value)}</b> ${unit}</div>`);
          const lo = band?.p10[first.dataIndex];
          const hi = band?.p90[first.dataIndex];
          const range = hasBand && band && lo !== null && lo !== undefined && hi !== null && hi !== undefined
            ? `<div>${escape(band.name)}: <b>${formatInt(lo)}</b> to <b>${formatInt(hi)}</b> ${unit}</div>`
            : '';
          return `<div><b>${escape(formatMonthLabel(first.axisValueLabel ?? ''))}</b></div>${rows.join('')}${range}`;
        },
      },
      xAxis: { type: 'category', data: months, boundaryGap: false, axisLabel: { hideOverlap: true } },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => formatInt(v) } },
      series,
    } as EChartsOption;
  }, [months, lines, band, forecastStart, unit, seamLabel]);

  const seam = useMemo(() => seamOf(months, [{ series: { history: lines.filter((l) => l.kind === 'history' || l.kind === 'shipments').flatMap((l) => [l.data]).reduce<Nums>((a, d) => a.map((v, i) => v ?? d[i] ?? null), months.map(() => null)), forecast: lines.filter((l) => l.kind === 'forecast' || l.kind === 'scenario').reduce<Nums>((a, l) => a.map((v, i) => v ?? l.data[i] ?? null), months.map(() => null)) } }]), [months, lines]);
  return (
    <div
      data-testid="timeline-lines"
      data-history-end={seam.lastHistory ?? ''}
      data-forecast-start={seam.firstForecast ?? ''}
      data-expected-forecast-start={forecastStart ?? ''}
    >
      <EChart option={option} label={label} size={size} legend={legend} />
    </div>
  );
}
