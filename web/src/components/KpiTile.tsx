import { cn } from '@/lib/utils';

interface KpiTileProps {
  label: string;
  /** Already formatted (see lib/format.ts). */
  value: string;
  /** Comparison or range line under the value, already formatted. */
  detail?: string;
  tone?: 'neutral' | 'good' | 'risk';
  /** Name of the file the figure comes from. */
  source?: string;
  /** Small muted note under the tile: says which basis the figure uses, or that a filter does not apply. */
  footnote?: string;
  /** Visible tag under the label, for example "Portfolio, filter not applied". */
  tag?: string;
  className?: string;
}

const toneClass = { neutral: 'text-ink', good: 'text-good', risk: 'text-risk' } as const;

/** One headline figure. Rendered as a definition so a reader gets "label: value". */
export function KpiTile({ label, value, detail, tone = 'neutral', source, footnote, tag, className }: KpiTileProps) {
  return (
    <div className={cn('min-w-0 rounded-panel border border-rule bg-surface p-3', className)}>
      <dl>
        <dt className="text-label text-ink-2">{label}</dt>
        <dd className={cn('mt-1 font-display text-kpi font-semibold leading-none tabular-nums', toneClass[tone])}>{value}</dd>
      </dl>
      {tag ? <p className="mt-2 inline-block rounded-control border border-rule bg-paper px-1.5 py-0.5 text-caption font-semibold text-ink-2">{tag}</p> : null}
      {detail ? <p className="mt-2 text-label tabular-nums text-ink-2">{detail}</p> : null}
      {source ? <p className="mt-1 text-caption text-ink-2">Source: {source}</p> : null}
      {footnote ? <p className="mt-1 text-caption text-ink-2">{footnote}</p> : null}
    </div>
  );
}

/** Grid for a row of KpiTiles: tiles keep their own height, and a lone last tile on two columns spans the row. */
export const kpiGrid = 'grid grid-cols-2 items-start gap-3 max-md:[&>*:last-child:nth-child(odd)]:col-span-2';
