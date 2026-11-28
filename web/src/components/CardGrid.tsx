import { cn } from '@/lib/utils';

interface CardGridProps {
  /**
   * How many columns the cards share on a wide screen. "two" (the default): two from md. "three": a third column from xl
   * (1280 px). "four": a fourth from 2xl (1536 px), for cards with small content. Below md every card has the full width.
   */
  cols?: 'two' | 'three' | 'four';
  className?: string;
  /** Sibling cards: <Panel>s (not collapsible ones: those take a full-width row of their own, outside the grid). */
  children: React.ReactNode;
}

/**
 * Sibling cards in aligned rows. Every card in a row is as tall as the tallest one, so tops and bottoms are flush; each
 * card is a subgrid (header row, body row), so the headers of a row share a height, and a <Panel>
 * centres everything under its header (legend, body, footer) as one block in the space that is left; content that marks itself
 * data-fill (charts, lists) grows to use it. A last row that is not full shares the width between its cards, so the right side is never left empty. Pair cards by
 * content too: the same chart size (config.chart), the same number of list rows. The rules are in globals.css (.card-grid).
 *
 *   <CardGrid>
 *     <Panel title="A">...</Panel>
 *     <Panel title="B">...</Panel>
 *   </CardGrid>
 */
export function CardGrid({ cols = 'two', className, children }: CardGridProps) {
  return (
    <div data-card-grid="" data-cols={cols} className={cn('card-grid min-w-0', className)}>
      {children}
    </div>
  );
}
