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
 * One headline figure, read as "label: value" (a definition list), always in this order: label 13 px, figure 30 px in Barlow Semi
 * Condensed with tabular numerals, one detail line, then a footer with the source and an info button for the footnote.
 * Content height; in a grid row the tiles share the tallest one's height and the footers line up at the bottom.
 */
export function KpiTile({ label, value, detail, tone = 'neutral', source, footnote, tag, className }: KpiTileProps) {
  return (
    <div className={cn('flex min-w-0 flex-col p-4', cardSurface, className)}>
      <dl>
        <dt className="text-label font-medium text-ink-2">{label}</dt>
        <dd className={cn('mt-1.5 font-display text-kpi font-semibold leading-none tracking-[-0.01em] tabular-nums', toneClass[tone])}>{value}</dd>
      </dl>
      {tag ? <p className="mt-2 w-fit rounded-control border border-rule/70 bg-paper px-1.5 py-0.5 text-caption font-medium text-ink-2">{tag}</p> : null}
      {detail ? <p className="mt-1.5 text-label tabular-nums text-ink-2">{detail}</p> : null}
      {source || footnote ? (
        <div className="mt-auto flex items-center justify-between gap-2 pt-3 text-caption text-ink-2">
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
