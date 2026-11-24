'use client';

import { useId, useMemo, useState } from 'react';
import { Check, ChevronsUpDown } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command';
import { config } from '@/config';
import { cn } from '@/lib/utils';
import type { FilterOption } from '@/lib/data';

interface ComboboxProps {
  label: string;
  allLabel: string;
  value: string | undefined;
  options: FilterOption[];
  loading?: boolean;
  onChange: (value: string | null) => void;
}

/** Searchable single-select. Renders at most config.combobox.maxVisible rows; search narrows the rest. */
export function Combobox({ label, allLabel, value, options, loading, onChange }: ComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const listId = useId();

  const selected = options.find((o) => o.value === value);
  const shownValue = value ? (selected?.label ?? selected?.value ?? value) : allLabel;

  const { visible, total } = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const matches = needle
      ? options.filter((o) => `${o.label ?? ''} ${o.value}`.toLowerCase().includes(needle))
      : options;
    return { visible: matches.slice(0, config.combobox.maxVisible), total: matches.length };
  }, [options, query]);

  const choose = (next: string | null) => {
    onChange(next);
    setOpen(false);
    setQuery('');
  };

  const typed = query.trim();
  const canUseTyped = options.length === 0 && typed.length > 0;

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery('');
      }}
    >
      <PopoverTrigger
        role="combobox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={`${label}: ${shownValue}`}
        className={cn(
          'flex min-h-10 w-full min-w-0 items-center justify-between gap-2 rounded-control border bg-surface px-2 text-left text-label transition-colors duration-150 ease-out hover:bg-accent focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
          value ? 'border-history' : 'border-rule',
        )}
      >
        <span className="flex min-w-0 flex-col leading-tight">
          <span className="text-caption text-ink-2">{label}</span>
          <span className={cn('truncate', value ? 'font-semibold text-ink' : 'text-ink')}>{shownValue}</span>
        </span>
        <ChevronsUpDown className="size-4 shrink-0 text-ink-2" aria-hidden />
      </PopoverTrigger>
      <PopoverContent className="w-72">
        <Command shouldFilter={false}>
          <CommandInput value={query} onValueChange={setQuery} placeholder={`Search ${label.toLowerCase()}`} aria-label={`Search ${label.toLowerCase()}`} />
          <CommandList id={listId}>
            <CommandItem value="__all__" onSelect={() => choose(null)}>
              <Check className={cn('size-4', value ? 'opacity-0' : 'opacity-100')} aria-hidden />
              {allLabel}
            </CommandItem>
            {visible.map((o) => (
              <CommandItem key={o.value} value={o.value} onSelect={() => choose(o.value)}>
                <Check className={cn('size-4', o.value === value ? 'opacity-100' : 'opacity-0')} aria-hidden />
                <span className="truncate">{o.label ?? o.value}</span>
                {o.label && o.label !== o.value ? <span className="ml-auto pl-2 text-caption text-ink-2">{o.value}</span> : null}
              </CommandItem>
            ))}
            {canUseTyped ? (
              <CommandItem value={`__typed__${typed}`} onSelect={() => choose(typed)}>
                Use &ldquo;{typed}&rdquo;
              </CommandItem>
            ) : null}
            {total > visible.length ? (
              <p className="px-2 py-2 text-caption text-ink-2">Keep typing to narrow the list.</p>
            ) : null}
            {!loading && options.length === 0 && !typed ? (
              <p className="px-2 py-2 text-caption text-ink-2">Options appear when the data is loaded. You can still type a code.</p>
            ) : null}
            {typed && visible.length === 0 && !canUseTyped ? <CommandEmpty>No match. Try a shorter search.</CommandEmpty> : null}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
