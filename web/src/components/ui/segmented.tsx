'use client';

import { cn } from '@/lib/utils';

export interface SegmentedProps<T extends string> {
  /** Names the group for a screen reader: "Chart values", "Break down by". */
  label: string;
  value: T;
  options: ReadonlyArray<{ value: T; label: string }>;
  onChange: (value: T) => void;
  className?: string;
  /**
   * For five or more options, or long labels: below the sm breakpoint the control becomes a pop-up button (a native select), so a
   * phone never gets a strip that scrolls sideways. From sm up it is the segmented control. "lg": the same, up to the lg breakpoint (for a strip of seven).
   */
  compact?: boolean | 'lg';
}

/**
 * Apple's segmented control: a thumb on a systemFill track. The options share one width (the widest label) so the thumb
 * can slide under them with a transform. Each option is a toggle button (aria-pressed) with the usual hit area.
 * Keep it to a handful of nouns.
 */
export function Segmented<T extends string>({ label, value, options, onChange, className, compact = false }: SegmentedProps<T>) {
  const index = Math.max(
    0,
    options.findIndex((o) => o.value === value),
  );
  const control = (
    <div
      role="group"
      aria-label={label}
      style={{ '--n': options.length, '--i': index } as React.CSSProperties}
      className={cn('relative inline-grid max-w-full auto-cols-fr grid-flow-col rounded-group bg-fill p-0.5', compact === true && 'max-sm:hidden', compact === 'lg' && 'max-lg:hidden', className)}
    >
      <span aria-hidden className="seg-indicator" />
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={o.value === value}
          onClick={() => onChange(o.value)}
          className={cn(
            'interactive relative z-10 min-h-8 whitespace-nowrap rounded-control px-3 text-callout focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus max-lg:min-h-11',
            o.value === value ? 'font-semibold text-ink' : 'font-medium text-ink',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
  if (!compact) return control;
  return (
    <>
      {control}
      <select
        aria-label={label}
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className={cn('min-h-11 max-w-full rounded-control bg-control px-3 text-callout text-ink ring-1 ring-inset ring-rule-strong focus-visible:outline-2 focus-visible:outline-focus', compact === 'lg' ? 'lg:hidden' : 'sm:hidden')}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </>
  );
}
