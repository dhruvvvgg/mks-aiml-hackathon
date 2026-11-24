'use client';

import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import type { EChartsOption } from 'echarts';
import { CELERIS_THEME, chartFillStyle, echartsTheme } from '@/lib/chartTheme';
import { EmptyState } from '@/components/EmptyState';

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

/** ECharts with the Celeris theme registered once. An option with no series shows an empty state. */
export function EChart({ option, label, className }: EChartProps) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let live = true;
    import('echarts').then((echarts) => {
      echarts.registerTheme(CELERIS_THEME, echartsTheme);
      if (live) setReady(true);
    });
    return () => {
      live = false;
    };
  }, []);

  const series = (option as { series?: unknown }).series;
  const empty = Array.isArray(series) ? series.length === 0 : !series;
  if (empty) {
    return <EmptyState title="Nothing to chart for this selection" hint="Broaden the filters: clear the SKU or customer first." />;
  }
  return (
    <div role="img" aria-label={label} className={className ?? 'h-72 w-full'}>
      {ready ? <ReactECharts option={option} theme={CELERIS_THEME} style={chartFillStyle} notMerge /> : null}
    </div>
  );
}
