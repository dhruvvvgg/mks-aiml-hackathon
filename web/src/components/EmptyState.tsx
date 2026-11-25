'use client';

import { RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { activeFilterCount, useFilters } from '@/lib/filters';
import { cn } from '@/lib/utils';

interface EmptyStateProps {
  /** One plain sentence: what is missing. */
  title: string;
  /** What to broaden or do next, in plain words; read on after the sentence. */
  hint?: string;
  /** Replaces the default action. */
  action?: React.ReactNode;
  /** "error": the data did not load, so resetting filters would not help. */
  kind?: 'empty' | 'error';
  className?: string;
}

/**
 * Never a blank chart: say what is missing and what to broaden. When filters are set and nothing else is offered,
 * the action is "Reset filters". An error keeps the sentence in the risk colour and offers no reset.
 */
export function EmptyState({ title, hint, action, kind = 'empty', className }: EmptyStateProps) {
  const { filters, reset } = useFilters();
  const offerReset = kind === 'empty' && action === undefined && activeFilterCount(filters) > 0;
  return (
    <div role="status" data-empty={kind} className={cn('flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-panel border border-rule/70 p-4', className)}>
      <p className="min-w-0 max-w-prose text-body text-ink">
        <span className={cn('font-semibold', kind === 'error' && 'text-risk')}>{title}</span>
        {hint ? <span className="text-ink-2">{`. ${hint}`}</span> : null}
      </p>
      {action ?? (offerReset ? (
        <Button variant="outline" onClick={reset}>
          <RotateCcw aria-hidden />
          Reset filters
        </Button>
      ) : null)}
    </div>
  );
}
