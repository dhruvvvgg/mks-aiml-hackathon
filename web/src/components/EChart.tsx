'use client';

import dynamic from 'next/dynamic';
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import type { EChartsOption } from 'echarts';
import { adaptOption, chartFillStyle, chartThemeId, echartsThemeFor, resolveTokens } from '@/lib/chartTheme';
import { useActiveTheme } from '@/lib/theme';
import { EmptyState } from '@/components/EmptyState';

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
  loading: () => <div className="h-full w-full" aria-hidden />,
});

interface EChartProps {
  option: EChartsOption;
  /** Text alternative: what the chart shows, in one sentence. */
  label: string;
  /** CSS height, e.g. from a Tailwind class on the wrapper; defaults to filling the parent. */
  className?: string;
}

/** ECharts with the Celeris themes registered once; the chart follows the active theme. An option with no series shows an empty state. */
export function EChart({ option, label, className }: EChartProps) {
  const [ready, setReady] = useState(false);
  /** Counts completed renders; tests and the filter-timing script read it from data-render-seq. */
  const [seq, setSeq] = useState(0);
  const series = (option as { series?: unknown }).series;
  const empty = Array.isArray(series) ? series.length === 0 : !series;
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    /** Content-box size: the height the caller asked for, without the extra the chart adds below. */
    const read = () => {
      const cs = getComputedStyle(el);
      const w = Math.round(el.getBoundingClientRect().width);
      const h = Math.round(el.getBoundingClientRect().height - parseFloat(cs.paddingBottom || '0'));
      setSize((p) => (p.width === w && p.height === h ? p : { width: w, height: h }));
    };
    read();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [empty]);
  const theme = useActiveTheme();
  const { option: adapted, extra } = useMemo(() => adaptOption(option, size.width, size.height), [option, size]);
  const reduced = useReducedMotion();
  const themed = useMemo(() => {
    const o = resolveTokens(adapted, theme);
    return reduced ? { ...o, animation: false } : o;
  }, [adapted, theme, reduced]);
  const events = useMemo(() => ({ rendered: () => setSeq((n) => n + 1) }), []);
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

  if (empty) {
    return <EmptyState title="Nothing to chart for this selection" hint="Clear the SKU or customer filter to see more" />;
  }
  return (
    <div ref={box} role="img" aria-label={label} data-render-seq={seq} className={`${className ?? 'h-72 w-full'} box-content`} style={extra ? { paddingBottom: extra } : undefined}>
      {ready ? <ReactECharts option={themed} theme={chartThemeId(theme)} style={extra ? { ...chartFillStyle, height: `calc(100% + ${extra}px)` } : chartFillStyle} notMerge onEvents={events} /> : null}
    </div>
  );
}
