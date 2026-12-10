'use client';

import dynamic from 'next/dynamic';
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import type { EChartsOption } from 'echarts';
import { adaptOption, chartFillStyle, chartMin, chartThemeId, echartsThemeFor, chartVars, legendItemsOf, resolveTokens, type ChartSize } from '@/lib/chartTheme';
import { useActiveTheme } from '@/lib/theme';
import { cn } from '@/lib/utils';
import { ChartLegend } from '@/components/ChartLegend';
import { EmptyState } from '@/components/EmptyState';
import { ChartSkeleton } from '@/components/ui/skeleton';

const REDUCED = '(prefers-reduced-motion: reduce)';
const subscribeReduced = (cb: () => void) => {
  const m = window.matchMedia(REDUCED);
  m.addEventListener('change', cb);
  return () => m.removeEventListener('change', cb);
};
/** ECharts animates in canvas, so the CSS reduced-motion rule cannot reach it. */
const useReducedMotion = () => useSyncExternalStore(subscribeReduced, () => window.matchMedia(REDUCED).matches, () => false);

const ReactECharts = dynamic(() => import('echarts-for-react'), {
  ssr: false,
  loading: () => (
    <div className="absolute inset-0">
      <ChartSkeleton />
    </div>
  ),
});

interface EChartProps {
  option: EChartsOption;
  /** Text alternative: what the chart shows, in one sentence. */
  label: string;
  /**
   * The chart standard (config.chart): "hero" (the one timeline of a page, 320), "secondary" (240, the default), "multiple" (one small
   * multiple) or { bars: n } for a horizontal bar list (n x 32 + 40, 160 to 360, at most 8 bars). The size is the plot's and is a minimum:
   * the plot grows into spare height (see `fill`). A legend sits above it.
   */
  size?: ChartSize;
  /**
   * Fill mode (default): the plot is at least the height of its size and grows to the height the card gives it, so a chart in a card
   * that a taller neighbour stretched uses the whole body instead of leaving it empty. The canvas is measured from its container
   * (ResizeObserver), never from a fixed height. Pass false for a plot that must keep exactly its size.
   */
  fill?: boolean;
  /** The HTML legend above the plot (two or more series only), derived from the option. Pass false when the page draws <ChartLegend> itself. */
  legend?: boolean;
  /** Extra classes for the wrapper (never a height: the size sets it). */
  className?: string;
}

/**
 * ECharts with the Celeris themes registered once; the chart follows the active theme. An option with no series shows an empty
 * state. The wrapper is a column: the HTML legend (when the option has two or more series), then the plot at the height of its size.
 * While ECharts loads the plot is a skeleton of the same height, so nothing jumps.
 */
export function EChart({ option, label, size = 'secondary', fill = true, legend = true, className }: EChartProps) {
  const [ready, setReady] = useState(false);
  /** Counts completed renders; tests and the filter-timing script read it from data-render-seq. */
  const [seq, setSeq] = useState(0);
  const series = (option as { series?: unknown }).series;
  const empty = Array.isArray(series) ? series.length === 0 : !series;
  const box = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => {
      const w = Math.round(el.getBoundingClientRect().width);
      setWidth((p) => (p === w ? p : w));
    };
    read();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [empty]);
  const theme = useActiveTheme();
  const items = useMemo(() => (legend ? legendItemsOf(option) : []), [option, legend]);
  const adapted = useMemo(() => adaptOption(option, width), [option, width]);
  const reduced = useReducedMotion();
  const themed = useMemo(() => {
    const o = resolveTokens(adapted, theme);
    return reduced ? { ...o, animation: false } : o;
  }, [adapted, theme, reduced]);
  const instance = useRef<{ getZr: () => { storage: { getDisplayList: (update?: boolean) => unknown[] } } } | null>(null);
  /** The text the plot drew (axis labels that were not hidden, value labels): tests read it from data-drawn-text to check that no category label was dropped. */
  const [drawn, setDrawn] = useState('');
  const events = useMemo(
    () => ({
      rendered: () => {
        setSeq((n) => n + 1);
        try {
          const list = instance.current?.getZr().storage.getDisplayList(true) ?? [];
          const texts = (list as { ignore?: boolean; invisible?: boolean; style?: { text?: unknown }; type?: string }[])
            .filter((e) => !e.ignore && !e.invisible && typeof e.style?.text === 'string')
            .map((e) => String(e.style?.text).replace(/\s+/g, ' ').trim());
          setDrawn(texts.join('|'));
        } catch {
          setDrawn('');
        }
      },
    }),
    [],
  );
  useEffect(() => {
    let live = true;
    import('echarts').then((echarts) => {
      echarts.registerTheme(chartThemeId('light'), echartsThemeFor('light'));
      echarts.registerTheme(chartThemeId('dark'), echartsThemeFor('dark'));
      if (live) setReady(true);
    });
    return () => {
      live = false;
    };
  }, []);

  const heights = chartVars(size);
  if (empty) {
    return (
      <div style={heights} className={cn('flex w-full min-w-0 flex-col', fill && 'grow')} data-fill={fill ? '' : undefined}>
        <EmptyState title="Nothing to chart for this selection" hint="Clear the SKU or customer filter to see more" className={cn(chartMin, fill && 'grow', 'h-auto')} />
      </div>
    );
  }
  return (
    <div className={cn('flex w-full min-w-0 flex-col gap-2', fill && 'grow', className)} style={heights} data-fill={fill ? '' : undefined}>
      {items.length >= 2 ? <ChartLegend items={items} /> : null}
      <div ref={box} role="img" aria-label={label} data-render-seq={seq} data-drawn-text={drawn} data-chart-box="" className={cn('relative w-full', chartMin, fill && 'grow')}>
        {ready ? (
          <ReactECharts option={themed} theme={chartThemeId(theme)} style={chartFillStyle} notMerge onEvents={events} onChartReady={(c: unknown) => { instance.current = c as typeof instance.current; }} />
        ) : (
          <div className="absolute inset-0">
            <ChartSkeleton />
          </div>
        )}
      </div>
    </div>
  );
}
