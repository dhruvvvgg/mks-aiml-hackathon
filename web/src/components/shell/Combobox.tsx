'use client';

import { useEffect, useId, useMemo, useState } from 'react';
import { Check, ChevronDown, ChevronsUpDown } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Collapse } from '@/components/ui/collapse';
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
  /**
   * toolbar: an Apple pop-up button of a fixed width, the label over the current choice.
   * field: the same button at the full width of its container, for the Filters popover.
   */
  variant?: 'toolbar' | 'field';
}

/** Searchable single-select as a pop-up button. Renders at most config.combobox.maxVisible rows; search narrows the rest. The menu marks the selected row with a check. */
export function Combobox({ label, allLabel, value, options, loading, onChange, variant = 'toolbar' }: ComboboxProps) {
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
  const inline = variant === 'field';

  // The inline list stays mounted while its height animates closed.
  const [mounted, setMounted] = useState(false);
  useEffect(() => {
    if (open) {
      setMounted(true);
      return;
    }
    const t = setTimeout(() => setMounted(false), config.motion.baseMs);
    return () => clearTimeout(t);
  }, [open]);

  const trigger = (
    <button
      type="button"
      role="combobox"
      aria-expanded={open}
      aria-haspopup="listbox"
      aria-controls={open ? listId : undefined}
      aria-label={`${label}: ${shownValue}`}
      title={`${label}: ${shownValue}`}
      onClick={inline ? () => {
            setOpen(!open);
            setQuery('');
          } : undefined}
      className={cn(
        'interactive flex min-h-10 min-w-0 items-center justify-between gap-1.5 rounded-control bg-control px-2.5 text-left ring-1 ring-inset hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
        inline ? 'w-full' : 'w-32 shrink-0',
        value ? 'ring-history' : 'ring-rule',
      )}
    >
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="truncate text-caption-2 text-ink-2">{label}</span>
        <span className={cn('truncate text-callout', value ? 'font-semibold text-tint' : 'text-ink')}>{shownValue}</span>
      </span>
      {inline ? <ChevronDown className={cn('turn size-3.5 shrink-0 text-ink-3', open && 'rotate-180')} aria-hidden /> : <ChevronsUpDown className="size-3.5 shrink-0 text-ink-3" aria-hidden />}
    </button>
  );

  const list = (
    <Command shouldFilter={false} onKeyDown={inline ? (e) => { if (e.key === 'Escape' && open) { e.stopPropagation(); setOpen(false); setQuery(''); } } : undefined}>
      <CommandInput value={query} onValueChange={setQuery} placeholder={`Search ${label.toLowerCase()}`} aria-label={`Search ${label.toLowerCase()}`} />
      <CommandList id={listId}>
        <CommandItem value="__all__" onSelect={() => choose(null)}>
          <Check className={cn('size-4 text-tint', value ? 'opacity-0' : 'opacity-100')} aria-hidden />
          {allLabel}
        </CommandItem>
        {visible.map((o) => (
          <CommandItem key={o.value} value={o.value} onSelect={() => choose(o.value)}>
            <Check className={cn('size-4 text-tint', o.value === value ? 'opacity-100' : 'opacity-0')} aria-hidden />
            <span className="truncate">{o.label ?? o.value}</span>
            {o.label && o.label !== o.value ? <span className="ml-auto pl-2 text-footnote text-ink-2">{o.value}</span> : null}
          </CommandItem>
        ))}
        {canUseTyped ? (
          <CommandItem value={`__typed__${typed}`} onSelect={() => choose(typed)}>
            Use &ldquo;{typed}&rdquo;
          </CommandItem>
        ) : null}
        {total > visible.length ? <p className="px-2 py-2 text-footnote text-ink-2">Keep typing to narrow the list.</p> : null}
        {!loading && options.length === 0 && !typed ? (
          <p className="px-2 py-2 text-footnote text-ink-2">Options appear when the data is loaded. You can still type a code.</p>
        ) : null}
        {typed && visible.length === 0 && !canUseTyped ? <CommandEmpty>No match. Try a shorter search.</CommandEmpty> : null}
      </CommandList>
    </Command>
  );

  // Inside the Filters popover the list opens in place, under its button: a popover never opens another popover.
  if (inline) {
    return (
      <div className="min-w-0">
        {trigger}
        <Collapse open={open}>
          <div className="pt-1.5">{open || mounted ? <div className="overflow-hidden rounded-group border border-rule bg-raised">{list}</div> : null}</div>
        </Collapse>
      </div>
    );
  }

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery('');
      }}
    >
      <PopoverTrigger asChild>{trigger}</PopoverTrigger>
      <PopoverContent className="w-72">{list}</PopoverContent>
    </Popover>
  );
}
