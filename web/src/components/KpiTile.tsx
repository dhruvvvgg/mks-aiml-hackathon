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
  /** More for the info popover (for example the definitions of P10, P50 and P90): the page prints no footnote under the row. */
  extra?: React.ReactNode;
  /** A tighter tile for a page that must show its first chart on a laptop: 12 px padding, 80 px high. */
  compact?: boolean;
  className?: string;
}

const toneClass = { neutral: 'text-ink', good: 'text-good', risk: 'text-risk' } as const;

/**
 * One headline figure, read as "label: value" (a definition list), always in this order: the label (footnote, secondaryLabel,
 * 16 px line), the figure (26/28 bold, tabular numerals; it shrinks with the tile's width, so 11,723,504 fits a phone tile), one
 * detail line (footnote, 16 px, one line: it ends in an ellipsis and keeps its full text in `title`) and, only where this tile
 * differs from the page's filters, a scope line. The tile is 16 px padded and 92 px high. The info button sits in the corner and holds
 * the source, the footnote and the full detail; nothing else is drawn, so a row of tiles has the same structure.
 * The same rule as a card (see <Panel>): the label row, with the info button, is pinned to the top; the figure, the detail line and the scope
 * line are one block, centred vertically in the rest of the tile (two flexible rows, one above the block and one below it, share the spare
 * height equally). Tiles of a row share a height, and tiles with the same structure put their figures on one line.
 */
export function KpiTile({ label, value, detail, tone = 'neutral', source, footnote, tag, extra, compact = false, className }: KpiTileProps) {
  const info = source || footnote || extra;
  return (
    <div className={cn('kpi-tile relative grid min-w-0 grid-rows-[auto_1fr_auto_auto_1fr]', compact ? 'min-h-20 p-3' : 'min-h-[92px] p-4', cardSurface, className)}>
      <dl className="row-span-3 row-start-1 grid grid-rows-subgrid">
        <dt className={cn('row-start-1 text-footnote font-medium text-ink-2', info && 'pr-8')}>{label}</dt>
        <dd className={cn('kpi-figure row-start-3 h-7 truncate font-bold tracking-[-0.02em] tabular-nums', toneClass[tone])} title={value}>
          {value}
        </dd>
      </dl>
      {detail || tag ? (
        <div className="row-start-4 flex min-w-0 flex-col items-start gap-2">
          {detail ? (
            <p title={detail} className="h-4 w-full truncate text-footnote tabular-nums text-ink-2">
              {detail}
            </p>
          ) : null}
          {tag ? <p className="rounded-full bg-fill-4 px-2 py-0.5 text-footnote font-medium text-ink-2">{tag}</p> : null}
        </div>
      ) : (
        <div aria-hidden className="row-start-4" />
      )}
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
