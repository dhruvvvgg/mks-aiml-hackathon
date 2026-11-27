import { cn } from '@/lib/utils';

export interface ShareSegment {
  name: string;
  value: number;
  /** A colour or a variable reference. */
  color: string;
}

/**
 * The segmented share bar: one 24 px bar of parts that add up to a whole, 2 px apart, with a 4 px rounded end. It replaces a one-bar chart:
 * a single stacked bar is not a plot, so it is drawn as HTML. It carries no legend and no numbers of its own; the list or table under it
 * names every part with its colour swatch and its figure, so the bar is decorative (aria-hidden) and the table is the text alternative.
 */
export function ShareBar({ parts, className }: { parts: readonly ShareSegment[]; className?: string }) {
  const total = parts.reduce((t, p) => t + p.value, 0);
  if (total <= 0) return null;
  return (
    <div aria-hidden data-share-bar="" className={cn('flex h-6 w-full gap-0.5 overflow-hidden rounded-[4px]', className)}>
      {parts
        .filter((p) => p.value > 0)
        .map((p) => (
          <span key={p.name} title={p.name} className="h-full min-w-0.5 first:rounded-l-[4px] last:rounded-r-[4px]" style={{ flexGrow: p.value, flexBasis: 0, background: p.color }} />
        ))}
    </div>
  );
}
