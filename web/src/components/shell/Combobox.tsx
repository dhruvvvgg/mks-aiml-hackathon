'use client';

import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, ChevronsUpDown } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { Collapse } from '@/components/ui/collapse';
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from '@/components/ui/command';
import { config } from '@/config';
import { cn } from '@/lib/utils';
import { formatInt } from '@/lib/format';
import type { FilterOption } from '@/lib/data';

interface ComboboxProps {
  label: string;
  allLabel: string;
  /** The selected values; [] means all. */
  value: string[];
  options: FilterOption[];
  loading?: boolean;
  /** The new selection; [] clears the filter. */
  onChange: (value: string[]) => void;
  /**
   * toolbar: an Apple pop-up button of a fixed width, the label over the current choice.
   * field: the same button at the full width of its container, for the Filters popover.
   */
  variant?: 'toolbar' | 'field';
}

/**
 * Multi-select as an Apple pop-up button. The menu is the shared popover surface: 36 px rows, each selected row marked with a
 * check, arrow-key navigation, and an internal scroll when the list is long. Choosing a row toggles it and keeps the menu open,
 * so several values can be picked in one go; the "All" row clears the filter and closes the menu. A list of more than
 * config.combobox.searchMin options also gets a search field (a plain menu does not need one). Renders at most
 * config.combobox.maxVisible rows; search narrows the rest. The button shows the one value, or the first value and "+n more".
 */
export function Combobox({ label, allLabel, value, options, loading, onChange, variant = 'toolbar' }: ComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const listId = useId();

  const nameOf = (v: string) => {
    const o = options.find((x) => x.value === v);
    return o?.label ?? o?.value ?? v;
  };
  const any = value.length > 0;
  // The toolbar button is narrow: a value with a short code (family, SKU) shows the code; the full name is in the tooltip and the
  // accessible name. The wider Filters popover has room for the name.
  const shortOf = (v: string) => (variant === 'field' ? nameOf(v) : v);
  const shownValue = !any ? allLabel : value.length === 1 ? shortOf(value[0]) : `${value[0]} +${value.length - 1}`;
  const fullValue = any ? value.map(nameOf).join(', ') : allLabel;
  const chosen = new Set(value);

  const { visible, total } = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const matches = needle
      ? options.filter((o) => `${o.label ?? ''} ${o.value}`.toLowerCase().includes(needle))
      : options;
    return { visible: matches.slice(0, config.combobox.maxVisible), total: matches.length };
  }, [options, query]);

  const clear = () => {
    onChange([]);
    setOpen(false);
    setQuery('');
  };
  // Toggling keeps the menu and the search open, so the next value can be picked straight away. The selection is tracked
  // locally as well, so a second quick toggle builds on the first even before the URL (and so `value`) has caught up.
  const pending = useRef<string[] | null>(null);
  useEffect(() => {
    pending.current = null;
  }, [value]);
  const toggle = (v: string) => {
    const base = pending.current ?? value;
    const next = base.includes(v) ? base.filter((x) => x !== v) : [...base, v];
    pending.current = next;
    onChange(next);
  };

  const typed = query.trim();
  const canUseTyped = options.length === 0 && typed.length > 0;
  const inline = variant === 'field';
  const searchable = options.length > config.combobox.searchMin || options.length === 0;
  const menu = useRef<HTMLDivElement>(null);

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
      aria-label={`${label}: ${fullValue}`}
      title={`${label}: ${fullValue}`}
      onClick={inline ? () => {
            setOpen(!open);
            setQuery('');
          } : undefined}
      className={cn(
        'interactive flex min-h-10 min-w-0 items-center justify-between gap-2 rounded-control bg-control px-3 text-left ring-1 ring-inset hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
        inline ? 'w-full' : 'w-36 shrink-0',
        any ? 'ring-history' : 'ring-rule-strong',
      )}
    >
      <span className="flex min-w-0 flex-col leading-tight">
        <span className="truncate text-footnote text-ink-2">{label}</span>
        <span className={cn('truncate text-callout', any ? 'font-semibold text-tint' : 'text-ink')}>{shownValue}</span>
      </span>
      {inline ? <ChevronDown className={cn('turn size-4 shrink-0 text-ink-3', open && 'rotate-180')} aria-hidden /> : <ChevronsUpDown className="size-4 shrink-0 text-ink-3" aria-hidden />}
    </button>
  );

  const list = (
    <Command
      ref={menu}
      shouldFilter={false}
      defaultValue={value[0] ?? '__all__'}
      tabIndex={-1}
      onKeyDown={inline ? (e) => { if (e.key === 'Escape' && open) { e.stopPropagation(); setOpen(false); setQuery(''); } } : undefined}
    >
      {searchable ? <CommandInput value={query} onValueChange={setQuery} placeholder={`Search ${label.toLowerCase()}`} aria-label={`Search ${label.toLowerCase()}`} /> : null}
      <CommandList id={listId} aria-label={label} aria-multiselectable="true">
        <CommandItem value="__all__" onSelect={clear}>
          <Check className={cn('size-4 shrink-0 text-tint', any ? 'opacity-0' : 'opacity-100')} strokeWidth={config.icon.stroke} aria-hidden />
          {allLabel}
          {value.length > 1 ? <span className="ml-auto shrink-0 whitespace-nowrap pl-2 text-footnote text-ink-2">{value.length} selected</span> : null}
        </CommandItem>
        {visible.map((o) => (
          <CommandItem key={o.value} value={o.value} onSelect={() => toggle(o.value)} data-checked={chosen.has(o.value) || undefined}>
            <Check className={cn('size-4 shrink-0 text-tint', chosen.has(o.value) ? 'opacity-100' : 'opacity-0')} strokeWidth={config.icon.stroke} aria-hidden />
            <span className="truncate">{o.label ?? o.value}</span>
            {o.label && o.label !== o.value ? <span className="ml-auto shrink-0 whitespace-nowrap pl-2 text-footnote text-ink-2">{o.value}</span> : null}
          </CommandItem>
        ))}
        {canUseTyped ? (
          <CommandItem value={`__typed__${typed}`} onSelect={() => { toggle(typed); setQuery(''); }}>
            Use &ldquo;{typed}&rdquo;
          </CommandItem>
        ) : null}
        {total > visible.length ? <p className="px-2 py-2 text-footnote text-ink-2">Showing the first {formatInt(visible.length)} of {formatInt(total)}. Keep typing to narrow the list.</p> : null}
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
          <div className="pt-1.5">{open || mounted ? <div className="overflow-hidden rounded-pop-row bg-fill-3 p-1.5">{list}</div> : null}</div>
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
      <PopoverContent
        className="w-80"
        onOpenAutoFocus={(e) => {
          // a menu with no search field has nothing to focus: focus the list itself, so the arrow keys work at once
          if (!searchable) {
            e.preventDefault();
            menu.current?.focus();
          }
        }}
      >
        {list}
      </PopoverContent>
    </Popover>
  );
}
