'use client';

import * as React from 'react';
import { Check } from 'lucide-react';
import { config } from '@/config';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { cn, menuRow } from '@/lib/utils';

/**
 * Apple's pop-up button menu: one button that opens a short list of mutually exclusive choices, the current one marked with
 * a check. Built on the shared popover surface. Arrow keys, Home and End move between the rows, Enter or Space chooses, Escape
 * closes and returns focus to the button; the menu opens with the current row focused.
 *
 *   <Menu trigger={<button>Theme</button>} label="Theme">
 *     <MenuItem checked onSelect={...} icon={<Sun />}>Light</MenuItem>
 *   </Menu>
 */
interface MenuProps {
  /** The button that opens the menu (it gets the popover trigger props). */
  trigger: React.ReactElement;
  /** Names the menu for a screen reader. */
  label: string;
  side?: 'top' | 'right' | 'bottom' | 'left';
  align?: 'start' | 'center' | 'end';
  className?: string;
  children: React.ReactNode;
}

const MenuClose = React.createContext<() => void>(() => {});

export function Menu({ trigger, label, side = 'bottom', align = 'start', className, children }: MenuProps) {
  const [open, setOpen] = React.useState(false);
  const list = React.useRef<HTMLDivElement>(null);
  const items = () => Array.from(list.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? []);
  const move = (e: React.KeyboardEvent) => {
    const all = items();
    const at = all.indexOf(document.activeElement as HTMLElement);
    const to = e.key === 'ArrowDown' ? (at + 1) % all.length : e.key === 'ArrowUp' ? (at - 1 + all.length) % all.length : e.key === 'Home' ? 0 : e.key === 'End' ? all.length - 1 : -1;
    if (to < 0) return;
    e.preventDefault();
    all[to]?.focus();
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild aria-haspopup="menu">
        {trigger}
      </PopoverTrigger>
      <PopoverContent
        side={side}
        align={align}
        className={cn('w-44', className)}
        onOpenAutoFocus={(e) => {
          e.preventDefault();
          const all = items();
          (all.find((n) => n.getAttribute('aria-checked') === 'true') ?? all[0])?.focus();
        }}
      >
        <div ref={list} role="menu" aria-label={label} onKeyDown={move} className="flex flex-col">
          <MenuClose.Provider value={() => setOpen(false)}>{children}</MenuClose.Provider>
        </div>
      </PopoverContent>
    </Popover>
  );
}

/** One choice: a check slot, an optional icon, the label. */
export function MenuItem({ checked, icon, onSelect, children }: { checked: boolean; icon?: React.ReactNode; onSelect: () => void; children: React.ReactNode }) {
  const close = React.useContext(MenuClose);
  return (
    <button
      type="button"
      role="menuitemradio"
      aria-checked={checked}
      tabIndex={checked ? 0 : -1}
      onClick={() => {
        onSelect();
        close();
      }}
      className={cn(menuRow, '[&_svg]:shrink-0')}
    >
      <Check className={cn('size-4 text-tint', checked ? 'opacity-100' : 'opacity-0')} strokeWidth={config.icon.stroke} aria-hidden />
      {icon ? <span className="flex size-4 items-center justify-center text-ink-2 [&_svg]:size-4">{icon}</span> : null}
      <span className="truncate">{children}</span>
    </button>
  );
}
