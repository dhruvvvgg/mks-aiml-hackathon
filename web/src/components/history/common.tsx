'use client';

import { EmptyState } from '@/components/EmptyState';
import { Button } from '@/components/ui/button';
import { FILTER_KEYS, FILTER_LABELS, type FilterState } from '@/lib/filters';
import { cn } from '@/lib/utils';

export function LoadingBlock({ what }: { what: string }) {
  return (
    <div role="status" className="flex h-40 items-center justify-center rounded-control border border-dashed border-rule bg-paper text-label text-ink-2">
      Loading {what}
    </div>
  );
}

export function ErrorBlock({ what, error }: { what: string; error: Error }) {
  return <EmptyState title={`Could not load ${what}`} hint={`${error.message}. Reload the page; if it persists, rerun the export step.`} />;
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

/** Two-option or multi-option segmented control used for the anomaly toggle and chart switches. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-control border border-rule bg-paper p-0.5">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            'min-h-9 rounded-control px-3 text-label transition-colors duration-150 max-lg:min-h-11',
            o.value === value ? 'bg-surface font-semibold text-ink shadow-[0_0_0_1px_var(--color-rule)]' : 'text-ink-2 hover:text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

/** Small note that says which filters do not narrow this view. */
export function FilterNote({ children }: { children: React.ReactNode }) {
  return <p className="text-caption text-ink-2">{children}</p>;
}
