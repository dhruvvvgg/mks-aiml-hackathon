'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { config } from '@/config';
import { colors, type ChartSize } from '@/lib/chartTheme';

export interface BarSeries {
  name: string;
  data: Array<number | null>;
  color: string;
  /** A tint (0 to 1) for a second year of the same measure: same hue, lighter. */
  opacity?: number;
}

interface BarCompareProps {
  categories: string[];
  series: BarSeries[];
  /** Formats axis labels and tooltip values. */
  format: (v: number) => string;
  /** Draws a labelled reference line (for example the nominal coverage). */
  reference?: { value: number; label: string } | null;
  horizontal?: boolean;
  label: string;
  /** The chart standard (config.chart). Defaults to a bar list sized to its categories when horizontal, otherwise "secondary" (240). A horizontal list shows at most eight categories: pass the top ones. */
  size?: ChartSize;
  /** Category names to emphasise (the active filters). */
  highlight?: string[];
  /**
   * Single-series charts: one hue for every bar (the series colour) and the status red for the one bar the card's description
   * calls the worst. "max" picks the largest value; a number picks that category index.
   */
  worst?: 'max' | number;
  /** Single-series charts: one colour per category, only where the colour must match the same entity elsewhere on the page (a measure on a labelled axis is one hue). Wins over `worst`. */
  categoryColors?: string[];
}

/** Index of the bar that keeps the series colour. */
function worstIndex(data: Array<number | null>, worst: 'max' | number): number {
  if (typeof worst === 'number') return worst;
  let at = -1;
  data.forEach((v, i) => {
    if (v != null && (at < 0 || v > (data[at] as number))) at = i;
  });
  return at;
}

/** Grouped bars: one group per category, one bar per series. */
export function BarCompare({ categories, series, format, reference, horizontal, label, size, highlight = [], worst, categoryColors }: BarCompareProps) {
  const option = useMemo<EChartsOption>(() => {
    const value = { type: 'value', axisLabel: { formatter: (v: number) => format(v) } };
    const cat = {
      type: 'category',
      data: categories,
      axisLabel: {
        interval: 0,
        // every category keeps its label: a horizontal list wraps long names (the plot is as tall as its rows need), a column chart may only hide a label that would overlap
        hideOverlap: !horizontal,
        color: colors.ink2,
        ...(horizontal ? { width: config.chart.barLabelWidth, overflow: 'break' as const, lineHeight: config.chart.barLabelLineHeight } : {}),
      },
    };
    return {
      legend: { data: series.map((s) => s.name) },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        confine: true,
        valueFormatter: (v: unknown) => (typeof v === 'number' ? format(v) : '-'),
      },
      xAxis: horizontal ? value : cat,
      yAxis: horizontal ? { ...cat, inverse: true } : value,
      series: series.map((s, idx) => ({
        type: 'bar',
        name: s.name,
        data: s.data.map((v, i) => ({
          value: v,
          itemStyle: { color: categoryColors?.[i] ?? (worst !== undefined && series.length === 1 && i === worstIndex(s.data, worst) ? colors.risk : s.color), opacity: (highlight.length && !highlight.includes(categories[i]) ? 0.45 : 1) * (s.opacity ?? 1) }, // check-numbers: allow dimmed opacity
        })),
        itemStyle: { color: s.color, ...(s.opacity !== undefined ? { opacity: s.opacity } : {}) },
        ...(reference && idx === 0
          ? {
              markLine: {
                silent: true,
                symbol: 'none',
                lineStyle: { color: colors.ink2, type: 'dashed', width: 1 },
                label: { formatter: reference.label, position: 'insideEndTop', align: 'right', color: colors.ink2, fontSize: 12, padding: [0, 4, 0, 0] }, // check-numbers: allow font size in px
                data: [horizontal ? { xAxis: reference.value } : { yAxis: reference.value }],
              },
            }
          : {}),
      })),
    } as EChartsOption;
  }, [categories, series, format, reference, horizontal, highlight, worst, categoryColors]);

  return <EChart option={option} label={label} size={size ?? (horizontal ? { bars: categories.length } : 'secondary')} />;
}
