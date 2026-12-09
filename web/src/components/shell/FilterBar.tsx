'use client';

import { useState } from 'react';
import { ListFilter, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Combobox } from './Combobox';
import { FILTER_ALL_LABELS, FILTER_KEYS, FILTER_LABELS, activeFilterCount, useFilters } from '@/lib/filters';
import { useFilterOptions } from '@/lib/data';
import { cn } from '@/lib/utils';

/**
 * The five shared filters in the toolbar. State lives in the URL.
 *
 * `inline` (the toolbar decides, from the room it measured; see Toolbar): five pop-up buttons and a Reset button, in one row.
 * Not inline: one "Filters" button with the number of active filters as a badge, which opens a popover with all five.
 * The toolbar never wraps and never scrolls sideways.
 */
export function FilterBar({ inline, className }: { inline: boolean; className?: string }) {
  const { filters, setFilter, reset } = useFilters();
  const options = useFilterOptions();
  const count = activeFilterCount(filters);
  const [open, setOpen] = useState(false);

  const field = (key: (typeof FILTER_KEYS)[number], variant: 'toolbar' | 'field') => (
    <Combobox
      key={key}
      variant={variant}
      label={FILTER_LABELS[key]}
      allLabel={FILTER_ALL_LABELS[key]}
      value={filters[key] ?? []}
      options={options.data?.[key] ?? []}
      loading={options.loading}
      onChange={(v) => setFilter(key, v)}
    />
  );

  return (
    <div role="search" aria-label="Filters" className={cn('flex min-w-0 items-center gap-2', inline && 'shrink-0', className)}>
      {inline ? (
        <>
          {FILTER_KEYS.map((key) => field(key, 'toolbar'))}
          <Button variant="plain" onClick={reset} disabled={count === 0}>
            <RotateCcw aria-hidden />
            Reset
          </Button>
        </>
      ) : (
        <>
          {count > 0 ? (
            <Button variant="plain" onClick={reset}>
              <RotateCcw aria-hidden />
              <span className="max-sm:sr-only">Reset</span>
            </Button>
          ) : null}
          <Popover open={open} onOpenChange={setOpen}>
            <PopoverTrigger asChild>
              <Button variant="bordered" aria-label={count > 0 ? `Filters, ${count} active` : 'Filters'}>
                <ListFilter aria-hidden />
                Filters
                {count > 0 ? (
                  <span aria-hidden className="inline-flex min-w-5 items-center justify-center rounded-full bg-history px-1.5 text-footnote font-semibold tabular-nums text-on-history">
                    {count}
                  </span>
                ) : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-80 p-2">
              <div className="flex flex-col gap-2">
                {FILTER_KEYS.map((key) => field(key, 'field'))}
                <div className="flex justify-end pt-1">
                  <Button variant="plain" onClick={reset} disabled={count === 0}>
                    <RotateCcw aria-hidden />
                    Reset
                  </Button>
                </div>
              </div>
            </PopoverContent>
          </Popover>
        </>
      )}
    </div>
  );
}
