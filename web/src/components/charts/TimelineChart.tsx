'use client';

import { useMemo, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { EmptyState } from '@/components/EmptyState';
import { colors, chartSizes, forecastSeam, seriesStyle, timelineGrid, timelineGridWithAxis } from '@/lib/chartTheme';
import type { Nums } from '@/lib/dataTypes';
import { formatInt, formatMonthLabel } from '@/lib/format';
import { cn } from '@/lib/utils';
import { seamOf } from '@/lib/timelineSeam';

/**
 * <TimelineChart> is the one combined history + forecast chart of the app.
 *
 *   months          every month on the axis, history then forecast ("YYYY-MM")
 *   historyEnd      last history month from manifest.json     } the chart asserts that the data's last history
 *   forecastStart   first forecast month from manifest.json   } month and first forecast month are exactly these
 *   modes           one or more value modes. Two or more shows a toggle (for example Units / Revenue).
 *     mode.series   arrays aligned with `months` (null where nothing is recorded):
 *                     history     solid steel-blue line (reconstructed demand)
 *                     shipments   optional lighter line (recorded shipments)
 *                     forecast    dashed teal line (P50)
 *                     p10, p90    P10 to P90 band (draw only when both exist)
 *                     scenarios   dotted amber lines [{ name, data }]
 *     mode.secondary  optional second axis line { name, data, unit, format } (right-hand axis)
 *     mode.unit       "units" or "USD": named in the tooltip next to every figure
 *     mode.note       one line under the chart (price assumption, missing history, no range)
 *   label           text alternative for the chart
 *   className       height classes for the chart area
 *
 * Pure seam logic lives in lib/timelineSeam.ts. It draws the seam (a "Forecast starts" line and a hatched forecast field) and renders data attributes so
 * tests can check it:  data-history-end, data-forecast-start (what the data holds), data-expected-history-end,
 * data-expected-forecast-start (from the manifest) and data-seam-ok ("true" or "false").
 * When the seam is wrong it draws nothing and says so.
 */

export interface TimelineMode {
  id: string;
  label: string;
  unit: string;
  format?: (value: number) => string;
  series: {
    history?: Nums;
    shipments?: Nums;
    forecast?: Nums;
    p10?: Nums;
    p90?: Nums;
    scenarios?: { name: string; data: Nums }[];
  };
  secondary?: { name: string; data: Nums; unit: string; format?: (value: number) => string };
  note?: string;
  historyName?: string;
  forecastName?: string;
}

export interface TimelineChartProps {
  months: string[];
  historyEnd: string;
  forecastStart: string;
  modes: TimelineMode[];
  defaultMode?: string;
  label: string;
  className?: string;
  /** Shown instead of the chart when no mode has any value. */
  emptyHint?: string;
}

const hasValue = (data: Nums | undefined) => (data ?? []).some((v) => v != null);

const axisYear = (value: string) => (/-01$/.test(value) ? (value.split('-')[0] ?? '') : '');

export function TimelineChart({ months, historyEnd, forecastStart, modes, defaultMode, label, className, emptyHint }: TimelineChartProps) {
  const [modeId, setModeId] = useState(defaultMode ?? modes[0]?.id);
  const mode = modes.find((m) => m.id === modeId) ?? modes[0];

  const seam = useMemo(() => seamOf(months, modes), [months, modes]);
  const anyHistory = seam.lastHistory != null;
  const anyForecast = seam.firstForecast != null;
  // A chart with history must end it on history_end; one with a forecast must start it on forecast_start.
  const seamOk = (!anyHistory || seam.lastHistory === historyEnd) && (!anyForecast || seam.firstForecast === forecastStart);

  const option = useMemo<EChartsOption | null>(() => {
    if (!mode || !seamOk) return null;
    const s = mode.series;
    const fmt = mode.format ?? formatInt;
    const unit = mode.unit;
    const endMonth = months[months.length - 1];
    const bandOn = hasValue(s.p10) && hasValue(s.p90);
    const first: 'history' | 'forecast' = hasValue(s.history) || hasValue(s.shipments) ? 'history' : 'forecast';

    const lines: Record<string, unknown>[] = [];
    const legendNames: string[] = [];
    const seamOn = (kind: 'history' | 'forecast') => (kind === first ? forecastSeam(forecastStart, endMonth) : {});
    const bandName = 'P10 to P90 range';

    if (bandOn) {
      const base = s.p10 as Nums;
      const top = s.p90 as Nums;
      const common = { type: 'line', stack: 'band', symbol: 'none', silent: true, tooltip: { show: false }, lineStyle: { opacity: 0 }, emphasis: { disabled: true } };
      lines.push({ ...common, name: `${bandName} base`, data: base, areaStyle: { opacity: 0 } });
      lines.push({
        ...common,
        name: bandName,
        data: top.map((v, i) => (v != null && base[i] != null ? v - (base[i] as number) : null)),
        areaStyle: { color: colors.band },
        itemStyle: { color: colors.bandSwatch },
      });
      legendNames.push(bandName);
    }
    if (hasValue(s.history)) {
      const name = mode.historyName ?? 'Demand (reconstructed)';
      lines.push({ ...seriesStyle.history, name, data: s.history, ...seamOn('history') });
      legendNames.push(name);
    }
    if (hasValue(s.shipments)) {
      const name = 'Recorded shipments';
      lines.push({ ...seriesStyle.shipments, name, data: s.shipments, ...(first === 'history' && !hasValue(s.history) ? seamOn('history') : {}) });
      legendNames.push(name);
    }
    if (hasValue(s.forecast)) {
      const name = mode.forecastName ?? 'Forecast (P50)';
      lines.push({ ...seriesStyle.forecast, name, data: s.forecast, ...seamOn('forecast') });
      legendNames.push(name);
    }
    (s.scenarios ?? []).forEach((sc) => {
      lines.push({ ...seriesStyle.scenario, name: sc.name, data: sc.data });
      legendNames.push(sc.name);
    });
    const secondary = mode.secondary && hasValue(mode.secondary.data) ? mode.secondary : null;
    if (secondary) {
      lines.push({ ...seriesStyle.shipments, name: secondary.name, yAxisIndex: 1, data: secondary.data, lineStyle: { ...seriesStyle.shipments.lineStyle, type: 'solid' } });
      legendNames.push(secondary.name);
    }

    const tooltipRows = lines.filter((l) => !String(l.name).startsWith(bandName)).map((l) => ({ name: String(l.name), data: l.data as Nums, color: ((l.itemStyle ?? {}) as { color?: string }).color ?? colors.ink2, secondary: l.yAxisIndex === 1 }));

    return {
      grid: secondary ? timelineGridWithAxis : timelineGrid,
      legend: { data: legendNames, left: 0, top: 0 },
      tooltip: {
        trigger: 'axis',
        confine: true,
        axisPointer: { type: 'line', lineStyle: { color: colors.ink3 } },
        formatter: (raw: unknown) => {
          const params = Array.isArray(raw) ? (raw as { dataIndex: number }[]) : [];
          const i = params[0]?.dataIndex;
          if (i == null) return '';
          const rows = tooltipRows
            .filter((r) => r.data[i] != null)
            .map((r) => {
              const f = r.secondary && secondary?.format ? secondary.format : fmt;
              const u = r.secondary && secondary ? secondary.unit : unit;
              return `<div style="display:flex;justify-content:space-between;gap:16px"><span><span style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${r.color};margin-right:6px"></span>${r.name}</span><span style="font-variant-numeric:tabular-nums"><b>${f(r.data[i] as number)}</b> ${u}</span></div>`;
            });
          const lo = s.p10?.[i];
          const hi = s.p90?.[i];
          if (bandOn && lo != null && hi != null) {
            rows.push(`<div style="display:flex;justify-content:space-between;gap:16px;color:${colors.ink2}"><span>${bandName}</span><span style="font-variant-numeric:tabular-nums">${fmt(lo)} to ${fmt(hi)} ${unit}</span></div>`);
          }
          return `<div style="font-size:${chartSizes.tooltip}px"><div style="margin-bottom:4px;font-weight:600">${formatMonthLabel(months[i])}</div>${rows.join('')}</div>`;
        },
      },
      xAxis: {
        type: 'category',
        data: months,
        boundaryGap: false,
        axisLabel: { interval: 0, formatter: axisYear, hideOverlap: true },
      },
      yAxis: [
        { type: 'value', min: 0, axisLabel: { formatter: (v: number) => fmt(v) } },
        ...(secondary ? [{ type: 'value' as const, min: 0, position: 'right' as const, splitLine: { show: false }, axisLabel: { formatter: (v: number) => (secondary.format ?? fmt)(v) } }] : []),
      ],
      series: lines,
    } as EChartsOption;
  }, [mode, months, forecastStart, seamOk]);

  const anyData = modes.some((m) => hasValue(m.series.history) || hasValue(m.series.forecast) || hasValue(m.series.shipments));
  const attrs = {
    'data-testid': 'timeline-chart',
    'data-history-end': seam.lastHistory ?? '',
    'data-forecast-start': seam.firstForecast ?? '',
    'data-expected-history-end': historyEnd,
    'data-expected-forecast-start': forecastStart,
    'data-seam-ok': String(seamOk),
    'data-mode': mode?.id ?? '',
  };

  if (!mode || !anyData) {
    return (
      <div {...attrs}>
        <EmptyState title="Nothing to chart for this selection" hint={emptyHint ?? 'Broaden the filters: clear the SKU or customer first.'} />
      </div>
    );
  }

  return (
    <div {...attrs} className="flex min-w-0 flex-col gap-2">
      {modes.length > 1 ? (
        <div role="group" aria-label="Chart values" className="flex w-fit gap-1 rounded-control border border-rule bg-paper p-1">
          {modes.map((m) => (
            <button
              key={m.id}
              type="button"
              aria-pressed={m.id === mode.id}
              onClick={() => setModeId(m.id)}
              className={cn(
                'min-h-10 rounded-control px-3 text-label transition-colors duration-150 max-lg:min-h-11',
                m.id === mode.id ? 'bg-surface font-semibold text-ink shadow-none ring-1 ring-rule' : 'text-ink-2 hover:bg-accent',
              )}
            >
              {m.label}
            </button>
          ))}
        </div>
      ) : null}
      {!seamOk ? (
        <div role="alert" className="rounded-control border border-risk bg-surface p-3 text-label text-risk">
          Chart not drawn: the data runs from {seam.lastHistory ?? 'no month'} (last history month) to {seam.firstForecast ?? 'no month'} (first forecast month), but the manifest says history ends {historyEnd} and the forecast starts {forecastStart}.
        </div>
      ) : option ? (
        <EChart option={option} label={label} className={cn('w-full', className ?? 'h-[300px] lg:h-[340px]')} />
      ) : null}
      {mode.note ? <p className="text-label text-ink-2">{mode.note}</p> : null}
    </div>
  );
}
