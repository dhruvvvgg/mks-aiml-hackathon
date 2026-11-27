import { Hint } from '@/components/Hint';
import { cardSurface, cn } from '@/lib/utils';

interface KpiTileProps {
  label: string;
  /** Already formatted (see lib/format.ts). */
  value: string;
  /** Comparison or range line under the value, already formatted. */
  detail?: string;
  tone?: 'neutral' | 'good' | 'risk';
  /** Name of the file the figure comes from. Shown in the footer line. */
  source?: string;
  /** Longer note on which basis the figure uses. Opens from the info button in the footer, so tiles stay short. */
  footnote?: string;
  /** Visible tag under the label, for example "Portfolio, filter not applied". */
  tag?: string;
  className?: string;
}

const toneClass = { neutral: 'text-ink', good: 'text-good', risk: 'text-risk' } as const;

/**
 * One headline figure, read as "label: value" (a definition list), always in this order: the label (footnote, secondaryLabel),
 * the figure (large title, tabular numerals), one detail line (caption), then a footer with the source and an info button.
 * The tile hugs its content; in a grid row the tiles share the tallest one's height and the footers line up at the bottom.
 */
export function KpiTile({ label, value, detail, tone = 'neutral', source, footnote, tag, className }: KpiTileProps) {
  return (
    <div className={cn('flex min-w-0 flex-col p-4', cardSurface, className)}>
      <dl>
        <dt className="text-footnote font-medium text-ink-2">{label}</dt>
        <dd className={cn('mt-1 text-large-title font-bold leading-none tracking-[-0.02em] tabular-nums', toneClass[tone])}>{value}</dd>
      </dl>
      {tag ? <p className="mt-2 w-fit rounded-full bg-fill-3 px-2 py-0.5 text-caption-1 font-medium text-ink-2">{tag}</p> : null}
      {detail ? <p className="mt-2 text-caption-1 tabular-nums text-ink-2">{detail}</p> : null}
      {source || footnote ? (
        <div className="mt-auto flex items-center justify-between gap-2 pt-3 text-caption-1 text-ink-2">
          <span className="min-w-0 break-words">{source ? `Source: ${source}` : ''}</span>
          {footnote ? (
            <span className="-my-2.5 -mr-2.5">
              <Hint label={label}>{footnote}</Hint>
            </span>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Grid for a row of KpiTiles: tiles share the row height and push their footers to the bottom; a lone last tile on two columns spans the row. Use `lg:grid-cols-N` for N tiles. */
export const kpiGrid = 'grid grid-cols-2 items-stretch gap-4 max-lg:[&>*:last-child:nth-child(odd)]:col-span-2';
