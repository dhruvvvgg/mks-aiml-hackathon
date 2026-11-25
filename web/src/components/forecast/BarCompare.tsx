'use client';

import { useMemo } from 'react';
import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { colors } from '@/lib/chartTheme';

export interface BarSeries {
  name: string;
  data: Array<number | null>;
  color: string;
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
  className?: string;
  /** Category names to emphasise (the active filters). */
  highlight?: string[];
  /**
   * Single-series charts: the series colour (for example risk red) goes only to the bar the text calls the worst, and
   * every other bar takes a quiet tint. "max" picks the largest value; a number picks that category index.
   */
  worst?: 'max' | number;
  /** Single-series charts: one colour per category (for example the family colours a legend beside the chart shows). Wins over `worst`. */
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
export function BarCompare({ categories, series, format, reference, horizontal, label, className, highlight = [], worst, categoryColors }: BarCompareProps) {
  const option = useMemo<EChartsOption>(() => {
    const value = { type: 'value', axisLabel: { formatter: (v: number) => format(v) } };
    const cat = {
      type: 'category',
      data: categories,
      axisLabel: {
        interval: 0,
        hideOverlap: true,
        formatter: (name: string) => name,
        color: colors.ink2,
        rich: {},
      },
    };
    return {
      legend: { data: series.map((s) => s.name) },
      grid: { right: 24 }, // check-numbers: allow room right of the plot for the last axis label, px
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
          itemStyle: { color: categoryColors?.[i] ?? (worst !== undefined && series.length === 1 && i !== worstIndex(s.data, worst) ? colors.shipments : s.color), opacity: highlight.length && !highlight.includes(categories[i]) ? 0.45 : 1 }, // check-numbers: allow dimmed opacity
        })),
        itemStyle: { color: s.color },
        barMaxWidth: horizontal ? 14 : 28, // check-numbers: allow bar thickness in px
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

  return <EChart option={option} label={label} className={className ?? 'h-72 w-full max-sm:h-64'} />;
}
