'use client';

import { legendItemsOf, type LegendItem } from '@/lib/chartTheme';
import { cn } from '@/lib/utils';

interface ChartLegendProps {
  /** The entries, or an ECharts option to derive them from (see legendItemsOf in lib/chartTheme.ts). */
  items?: LegendItem[];
  option?: object;
  /** Names of the entries that are switched off; they are drawn struck through. */
  hidden?: readonly string[];
  /** Given, each entry is a toggle button (aria-pressed) that calls this with its name. Without it the legend is a plain list. */
  onToggle?: (name: string) => void;
  className?: string;
}

/** The mark that carries an entry's colour and stroke: a line, a dashed line, a dotted line, a square (bars), a swatch (a band). A marker entry carries its glyph in its name. */
function Swatch({ item }: { item: LegendItem }) {
  if (item.kind === 'marker') return null;
  if (item.kind === 'bar') return <span aria-hidden className="size-3 shrink-0 rounded-[3px]" style={{ background: item.color, opacity: item.opacity }} />;
  if (item.kind === 'band') return <span aria-hidden className="h-3 w-4 shrink-0 rounded-[3px]" style={{ background: item.color }} />;
  if (item.kind === 'line') return <span aria-hidden className="h-0.5 w-4 shrink-0 rounded-full" style={{ background: item.color }} />;
  return <span aria-hidden className={cn('w-4 shrink-0 border-t-2', item.kind === 'dashed' ? 'border-dashed' : 'border-dotted')} style={{ borderColor: item.color }} />;
}

/**
 * The one legend of the app: an HTML row, 24 px high, left aligned, above the plot, in the footnote size and the label colour (text
 * wears text tokens; the mark beside it carries the series colour). It shows only with two or more entries: a chart with one series has
 * no legend, its title names it. EChart draws it for every chart from the option's legend names and series styles; a page that wants it
 * somewhere else (in a card's `legend` slot, or as toggles) renders <ChartLegend> itself and passes `legend={false}` to <EChart>.
 */
export function ChartLegend({ items, option, hidden = [], onToggle, className }: ChartLegendProps) {
  const list = items ?? (option ? legendItemsOf(option) : []);
  if (list.length < 2) return null;
  return (
    <ul data-chart-legend="" aria-label="Legend" className={cn('m-0 flex min-h-6 list-none flex-wrap items-center gap-x-4 gap-y-1 p-0 text-footnote text-ink-2', className)}>
      {list.map((item) => {
        const off = hidden.includes(item.name);
        const body = (
          <>
            <span className={cn('flex items-center', off && 'opacity-50')}>
              <Swatch item={item} />
            </span>
            <span className={cn(off && 'line-through')}>{item.name}</span>
          </>
        );
        return (
          <li key={item.name} className="flex items-center gap-2">
            {onToggle ? (
              <button
                type="button"
                aria-pressed={!off}
                onClick={() => onToggle(item.name)}
                className="interactive relative -mx-1 flex min-h-6 items-center gap-2 rounded-control px-1 hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus after:absolute after:-inset-y-2 after:inset-x-0 max-lg:after:-inset-y-3"
              >
                {body}
              </button>
            ) : (
              body
            )}
          </li>
        );
      })}
    </ul>
  );
}
