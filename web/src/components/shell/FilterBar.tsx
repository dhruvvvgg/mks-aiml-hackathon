'use client';

import { useEffect, useRef, useState } from 'react';
import { ListFilter, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Combobox } from './Combobox';
import { config } from '@/config';
import { FILTER_ALL_LABELS, FILTER_KEYS, FILTER_LABELS, activeFilterCount, useFilters } from '@/lib/filters';
import { useFilterOptions } from '@/lib/data';
import { cn } from '@/lib/utils';

/**
 * The five shared filters in the toolbar. State lives in the URL.
 *
 * Wide enough (config.toolbar.inlineFiltersMinPx for the filters' own room): five pop-up buttons and a Reset button, in
 * one row. Narrower: one "Filters" button with the number of active filters as a badge, which opens a popover with all
 * five. The room is measured on the filters' own container, so the toolbar never wraps and never scrolls sideways.
 * Until it has been measured the filters are laid out but not drawn, so the toolbar does not change height on load.
 */
export function FilterBar({ className }: { className?: string }) {
  const { filters, setFilter, reset } = useFilters();
  const options = useFilterOptions();
  const count = activeFilterCount(filters);
  const box = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState<number | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => setRoom(Math.floor(el.getBoundingClientRect().width));
    read();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const inline = room === null || room >= config.toolbar.inlineFiltersMinPx;
  const field = (key: (typeof FILTER_KEYS)[number], variant: 'toolbar' | 'field') => (
    <Combobox
      key={key}
      variant={variant}
      label={FILTER_LABELS[key]}
      allLabel={FILTER_ALL_LABELS[key]}
      value={filters[key]}
      options={options.data?.[key] ?? []}
      loading={options.loading}
      onChange={(v) => setFilter(key, v)}
    />
  );

  return (
    <div ref={box} role="search" aria-label="Filters" className={cn('flex min-w-0 flex-1 items-center justify-end gap-2', room === null && 'invisible', className)}>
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
              Reset
            </Button>
          ) : null}
          <Popover open={open} onOpenChange={setOpen}>
            <PopoverTrigger asChild>
              <Button variant="bordered" aria-label={count > 0 ? `Filters, ${count} active` : 'Filters'}>
                <ListFilter aria-hidden />
                Filters
                {count > 0 ? (
                  <span aria-hidden className="inline-flex min-w-5 items-center justify-center rounded-full bg-history px-1.5 text-caption-1 font-semibold tabular-nums text-on-history">
                    {count}
                  </span>
                ) : null}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-80 p-3">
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
