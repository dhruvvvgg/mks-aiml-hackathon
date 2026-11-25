'use client';

import { cn } from '@/lib/utils';

interface SegmentedProps<T extends string> {
  label: string;
  value: T;
  options: Array<{ value: T; label: string }>;
  onChange: (v: T) => void;
}

/** A row of toggle buttons for choosing one view of a chart. Hit areas follow DESIGN.md. */
export function Segmented<T extends string>({ label, value, options, onChange }: SegmentedProps<T>) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button
            key={o.value}
            type="button"
            aria-pressed={on}
            onClick={() => onChange(o.value)}
            className={cn(
              'min-h-10 rounded-control border px-3 text-label font-medium transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
              on ? 'border-history bg-history text-on-history' : 'border-rule bg-surface text-ink hover:bg-accent',
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}
