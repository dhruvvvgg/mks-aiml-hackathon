import { Hint } from '@/components/Hint';
import { cardSurface, cn } from '@/lib/utils';

interface KpiTileProps {
  label: string;
  /** Already formatted (see lib/format.ts). */
  value: string;
  /** A short unit word beside the figure ("units"), only where the figure is ambiguous without it. */
  unit?: string;
  /** Comparison or range line, already formatted. Not drawn on the tile: it opens first in the info popover. */
  detail?: string;
  tone?: 'neutral' | 'good' | 'risk';
  /** Name of the file the figure comes from. Not drawn on the tile: it opens with the info button, so the page shows no repeated source lines. */
  source?: string;
  /** Longer note on which basis the figure uses. Opens from the info button, so tiles stay short. */
  footnote?: string;
  /** The scope line at the foot of the tile ("Portfolio, filter not applied"): it stays on the tile because it says the figure ignores the filters. */
  tag?: string;
  /** More for the info popover (for example the definitions of P10, P50 and P90): the page prints no footnote under the row. */
  extra?: React.ReactNode;
  /** A tighter tile for a page that must show its first chart on a laptop: 12 px padding, 80 px high. */
  compact?: boolean;
  className?: string;
}

const toneClass = { neutral: 'text-ink', good: 'text-good', risk: 'text-risk' } as const;

/**
 * One headline figure, read as "label: value" (a definition list): the label (footnote, secondaryLabel), then the figure (26/28 bold,
 * tabular numerals; it shrinks with the tile's width, so 11,723,504 fits a phone tile), with an optional short `unit` word beside it
 * where the figure would be ambiguous without it, and nothing below except the scope line where this tile differs from the page's
 * filters ("Portfolio, filter not applied"). The detail line, the footnote and the source all live in the info button's popover.
 * Tiles of a row share a height (the grid stretches them) and are short: 16 px padded and 72 px high at least (12 px and 64 px compact).
 */
export function KpiTile({ label, value, unit, detail, tone = 'neutral', source, footnote, tag, extra, compact = false, className }: KpiTileProps) {
  const info = detail || source || footnote || extra;
  return (
    <div className={cn('kpi-tile relative grid min-w-0 grid-rows-[auto_1fr_auto]', compact ? 'min-h-16 p-3' : 'min-h-[76px] p-4', cardSurface, className)}>
      <dl className="row-span-2 row-start-1 grid grid-rows-subgrid">
        <dt className={cn('row-start-1 text-footnote font-medium text-ink-2', info && 'pr-8')}>{label}</dt>
        <dd className={cn('row-start-2 flex min-w-0 items-baseline gap-1.5 self-end pt-1', toneClass[tone])}>
          <span className="kpi-figure min-w-0 truncate font-bold tracking-[-0.02em] tabular-nums" title={value}>
            {value}
          </span>
          {unit ? <span className="shrink-0 text-footnote font-medium text-ink-2">{unit}</span> : null}
        </dd>
      </dl>
      {tag ? <p className="row-start-3 mt-2 w-fit rounded-full bg-fill-4 px-2 py-0.5 text-footnote font-medium text-ink-2">{tag}</p> : null}
      {info ? (
        <span className={cn('absolute', compact ? 'right-1 top-1' : 'right-2 top-2')}>
          <Hint label={label}>
            {detail ? <p className="tabular-nums">{detail}</p> : null}
            {footnote ? <p>{footnote}</p> : null}
            {extra}
            {source ? <p className="text-footnote text-ink-2">Source: {source}</p> : null}
          </Hint>
        </span>
      ) : null}
    </div>
  );
}

/** Grid for a row of KpiTiles (four at most): the tiles share a height and each tile centres its figure block under its label (see <KpiTile>); a lone last tile on two columns spans the row. Use `lg:grid-cols-N` for N tiles. */
export const kpiGrid = 'kpi-grid grid grid-cols-2 items-stretch gap-4 max-lg:[&>*:last-child:nth-child(odd)]:col-span-2';
