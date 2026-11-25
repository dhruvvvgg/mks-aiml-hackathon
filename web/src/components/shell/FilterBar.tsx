'use client';

import { useState } from 'react';
import { ListFilter, RotateCcw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Collapse } from '@/components/ui/collapse';
import { Combobox } from './Combobox';
import { FILTER_ALL_LABELS, FILTER_KEYS, FILTER_LABELS, activeFilterCount, useFilters } from '@/lib/filters';
import { useFilterOptions } from '@/lib/data';

/** Five shared filters as searchable comboboxes plus reset. State lives in the URL. Sits inside the top bar (see ContextBar); folds away on small screens. */
export function FilterBar() {
  const { filters, setFilter, reset } = useFilters();
  const options = useFilterOptions();
  const [open, setOpen] = useState(false);
  const count = activeFilterCount(filters);

  return (
    <div role="search" aria-label="Filters" className="px-4 py-2">
      <div className="flex items-center justify-between gap-2 lg:hidden">
        <Button
          variant="outline"
          aria-expanded={open}
          aria-controls="filter-fields"
          onClick={() => setOpen((v) => !v)}
        >
          <ListFilter aria-hidden />
          Filters{count > 0 ? ` (${count})` : ''}
        </Button>
        {count > 0 ? (
          <Button variant="ghost" onClick={reset}>
            <RotateCcw aria-hidden />
            Reset
          </Button>
        ) : null}
      </div>
      <Collapse open={open} id="filter-fields" className="collapse-lg">
        <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:mt-0 lg:grid-cols-[repeat(5,minmax(0,1fr))_auto]">
          {FILTER_KEYS.map((key) => (
            <Combobox
              key={key}
              label={FILTER_LABELS[key]}
              allLabel={FILTER_ALL_LABELS[key]}
              value={filters[key]}
              options={options.data?.[key] ?? []}
              loading={options.loading}
              onChange={(v) => setFilter(key, v)}
            />
          ))}
          <Button variant="outline" onClick={reset} disabled={count === 0} className="max-lg:hidden">
            <RotateCcw aria-hidden />
            Reset
          </Button>
        </div>
      </Collapse>
    </div>
  );
}
