'use client';

import type { EChartsOption } from 'echarts';
import { EChart } from '@/components/EChart';
import { config } from '@/config';
import { cn } from '@/lib/utils';

interface SmallMultiplesProps<T> {
  /** One panel per item. */
  items: readonly T[];
  /** The panel's title, and a stable key. */
  name: (item: T) => string;
  /** The chart option of one panel: one series (plus its band or seam), with no legend of its own. Share the y-axis max across panels when the scale matters. */
  option: (item: T) => EChartsOption;
  /** Text alternative of one panel's chart. */
  label: (item: T) => string;
  /** A colour swatch before the title, for panels that are an entity with a colour elsewhere on the page. */
  color?: (item: T) => string;
  className?: string;
}

/** True when a chart has more line series than config.chart.linesMax (4): draw them as <SmallMultiples> (or select one and grey the rest, see focusSeries in lib/chartTheme.ts), never as one tangle. */
export const needsMultiples = (lineSeries: number) => lineSeries > config.chart.linesMax;

/**
 * More than four line series do not read on one plot, so each gets its own small chart (the "multiple" size in config.chart) in a grid of two
 * columns, three from lg: the same axes, the same colours, one title per panel, and no legend (the title is the legend).
 */
export function SmallMultiples<T>({ items, name, option, label, color, className }: SmallMultiplesProps<T>) {
  return (
    <ul data-small-multiples="" className={cn('m-0 grid list-none grid-cols-2 gap-x-6 gap-y-4 p-0 lg:grid-cols-3 max-sm:grid-cols-1', className)}>
      {items.map((item) => (
        <li key={name(item)} className="flex min-w-0 flex-col gap-1">
          <p className="flex items-center gap-2 truncate text-footnote font-semibold text-ink" title={name(item)}>
            {color ? <span aria-hidden className="h-0.5 w-4 shrink-0 rounded-full" style={{ background: color(item) }} /> : null}
            <span className="truncate">{name(item)}</span>
          </p>
          <EChart option={option(item)} label={label(item)} size="multiple" legend={false} />
        </li>
      ))}
    </ul>
  );
}
