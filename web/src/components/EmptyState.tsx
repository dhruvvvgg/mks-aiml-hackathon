'use client';

import { Inbox, RotateCcw, TriangleAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { activeFilterCount, useFilters } from '@/lib/filters';
import { cn } from '@/lib/utils';
import { config } from '@/config';

interface EmptyStateProps {
  /** One plain sentence: what is missing. */
  title: string;
  /** What to broaden or do next, in plain words; read on after the sentence. */
  hint?: string;
  /** Replaces the default action. */
  action?: React.ReactNode;
  /** "error": the data did not load, so resetting filters would not help. */
  kind?: 'empty' | 'error';
  /** A single quiet row (for example under a table); the default is centred in its card at a sensible height. */
  inline?: boolean;
  className?: string;
}

/**
 * Never a blank chart: say what is missing and what to broaden. Centred in the card it fills, on a systemFill tint (`inline` for a single row). When filters are set and nothing else is offered,
 * the action is "Reset filters". An error keeps the sentence in the risk colour and offers no reset.
 */
export function EmptyState({ title, hint, action, kind = 'empty', inline = false, className }: EmptyStateProps) {
  const { filters, reset } = useFilters();
  const offerReset = kind === 'empty' && action === undefined && activeFilterCount(filters) > 0;
  return (
    <div
      role="status"
      data-empty={kind}
      className={cn(
        'rounded-group bg-fill-4 p-4',
        inline ? 'flex flex-wrap items-center justify-between gap-x-4 gap-y-2' : 'flex min-h-40 flex-col items-center justify-center gap-3 p-6 text-center',
        className,
      )}
    >
      {inline ? null : kind === 'error' ? <TriangleAlert className="size-6 text-risk" strokeWidth={config.icon.light} aria-hidden /> : <Inbox className="size-6 text-ink-3" strokeWidth={config.icon.light} aria-hidden />}
      <p className="min-w-0 max-w-prose text-callout text-ink">
        <span className={cn('font-semibold', kind === 'error' && 'text-risk')}>{title}</span>
        {hint ? <span className="text-ink-2">{`. ${hint}`}</span> : null}
      </p>
      {action ?? (offerReset ? (
        <Button variant="bordered" onClick={reset}>
          <RotateCcw aria-hidden />
          Reset filters
        </Button>
      ) : null)}
    </div>
  );
}
