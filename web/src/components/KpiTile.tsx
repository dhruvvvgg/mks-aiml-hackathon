import { Hint } from '@/components/Hint';
import { cardSurface, cn } from '@/lib/utils';

interface KpiTileProps {
  label: string;
  /** Already formatted (see lib/format.ts). */
  value: string;
  /** Comparison or range line under the value, already formatted. */
  detail?: string;
  tone?: 'neutral' | 'good' | 'risk';
  /** Name of the file the figure comes from. Not drawn on the tile: it opens with the info button, so the page shows no repeated source lines. */
  source?: string;
  /** Longer note on which basis the figure uses. Opens from the info button, so tiles stay short. */
  footnote?: string;
  /** The scope line at the foot of the tile, for example "Follows the filters". Give it to every tile of a row or to none, so the row stays uniform. */
  tag?: string;
  className?: string;
}

const toneClass = { neutral: 'text-ink', good: 'text-good', risk: 'text-risk' } as const;

/**
 * One headline figure, read as "label: value" (a definition list), always in this order: the label (footnote, secondaryLabel),
 * the figure (large title, tabular numerals), one detail line (caption) and an optional scope line. The info button sits in the
 * corner and holds the source and the long footnote; nothing else is drawn, so a row of tiles has the same structure.
 * In a `kpiGrid` row each tile is a subgrid of three rows (label, figure, detail): the labels, the figures and the detail lines
 * line up across the row, and a tile with a shorter detail line is centred in its slot rather than left with a gap at the foot.
 */
export function KpiTile({ label, value, detail, tone = 'neutral', source, footnote, tag, className }: KpiTileProps) {
  const info = source || footnote;
  return (
    <div className={cn('relative grid min-w-0 grid-rows-[auto_auto_1fr] p-4', cardSurface, className)}>
      <dl className="row-span-2 grid grid-rows-subgrid">
        <dt className={cn('text-footnote font-medium text-ink-2', info && 'pr-7')}>{label}</dt>
        <dd className={cn('mt-1 text-large-title font-bold leading-none tracking-[-0.02em] tabular-nums', toneClass[tone])}>{value}</dd>
      </dl>
      {detail || tag ? (
        <div className="flex flex-col items-start justify-center gap-2 pt-2">
          {detail ? <p className="text-caption-1 tabular-nums text-ink-2">{detail}</p> : null}
          {tag ? <p className="rounded-full bg-fill-4 px-2 py-0.5 text-caption-1 font-medium text-ink-2">{tag}</p> : null}
        </div>
      ) : (
        <div aria-hidden />
      )}
      {info ? (
        <span className="absolute right-1 top-1">
          <Hint label={label}>
            {footnote ? <p>{footnote}</p> : null}
            {source ? <p className={cn('text-caption-1 text-ink-2', footnote && 'mt-2')}>Source: {source}</p> : null}
          </Hint>
        </span>
      ) : null}
    </div>
  );
}

/** Grid for a row of KpiTiles (four at most): the tiles share a height and their label, figure and detail lines line up (see .kpi-grid in globals.css); a lone last tile on two columns spans the row. Use `lg:grid-cols-N` for N tiles. */
export const kpiGrid = 'kpi-grid grid grid-cols-2 items-stretch gap-4 max-lg:[&>*:last-child:nth-child(odd)]:col-span-2';
