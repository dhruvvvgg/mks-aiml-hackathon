'use client';

import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Reveal } from '@/components/Reveal';
import { Button } from '@/components/ui/button';
import { FILTER_KEYS, FILTER_LABELS, type FilterState } from '@/lib/filters';

export function LoadingBlock({ what, shape = 'page' }: { what: string; shape?: 'page' | 'chart' | 'table' }) {
  return <LoadingState what={what} shape={shape} />;
}

/**
 * A page's data gate: the error, or a placeholder in the shape of the page that cross-fades into the content once it is
 * ready. The children are only drawn when ready, but they are built each render, so guard what may still be null.
 */
export function Gate({ loading, error, what, shape = 'page', children }: { loading: boolean; error?: Error | null; what: string; shape?: 'page' | 'chart' | 'table'; children: React.ReactNode }) {
  if (error) return <ErrorBlock what={what} error={error} />;
  return (
    <Reveal ready={!loading} placeholder={<LoadingBlock what={what} shape={shape} />}>
      <div className="flex min-w-0 flex-col gap-4">{children}</div>
    </Reveal>
  );
}

export function ErrorBlock({ what, error }: { what: string; error: Error }) {
  return <EmptyState title={`Could not load ${what}`} hint={`${error.message}. Reload the page; if it persists, rerun the export step.`} kind="error" />;
}

/** The standard empty state for a filter combination with no rows. */
export function NoMatch({ filters, reset }: { filters: FilterState; reset: () => void }) {
  const active = FILTER_KEYS.filter((k) => filters[k]).map((k) => `${FILTER_LABELS[k]} ${filters[k]}`);
  return (
    <EmptyState
      title="No series match these filters"
      hint={`${active.join(', ')} has no data in this view. Clear the last filter you set, or reset them all.`}
      action={
        <Button variant="outline" onClick={reset}>
          Reset filters
        </Button>
      }
    />
  );
}

/** Two-option or multi-option segmented control used for the anomaly toggle and chart switches: the shared sliding pill (ui/segmented). */
export { Segmented } from '@/components/ui/segmented';

/** Small note that says which filters do not narrow this view. */
export function FilterNote({ children }: { children: React.ReactNode }) {
  return <p className="text-caption text-ink-2">{children}</p>;
}
