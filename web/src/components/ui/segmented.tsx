'use client';

import { cn } from '@/lib/utils';

export interface SegmentedProps<T extends string> {
  /** Names the group for a screen reader: "Chart values", "Break down by". */
  label: string;
  value: T;
  options: ReadonlyArray<{ value: T; label: string }>;
  onChange: (value: T) => void;
  className?: string;
}

/**
 * Pick one of a few views. The options share one width (the widest label) so the selected pill can slide under them
 * with a transform. Each option is a toggle button (aria-pressed) with the usual hit area.
 */
export function Segmented<T extends string>({ label, value, options, onChange, className }: SegmentedProps<T>) {
  const index = Math.max(
    0,
    options.findIndex((o) => o.value === value),
  );
  return (
    <div
      role="group"
      aria-label={label}
      style={{ '--n': options.length, '--i': index } as React.CSSProperties}
      className={cn('relative inline-grid max-w-full auto-cols-fr grid-flow-col rounded-group border border-rule/70 bg-paper p-0.5', className)}
    >
      <span aria-hidden className="seg-indicator" />
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            'interactive relative z-10 min-h-9 whitespace-nowrap rounded-control px-3 text-label font-medium focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus max-lg:min-h-10',
            o.value === value ? 'text-ink' : 'text-ink-2 hover:text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
