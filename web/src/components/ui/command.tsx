'use client';

import * as React from 'react';
import { Command as CommandPrimitive } from 'cmdk';
import { Search } from 'lucide-react';
import { cn, menuRow } from '@/lib/utils';

/** A list with keyboard navigation (arrows, Home, End, Enter, type to search). It sits in a popover's 7 px pad and brings no surface of its own. */
export const Command = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive>
>(({ className, ...props }, ref) => <CommandPrimitive ref={ref} className={cn('flex w-full flex-col text-ink outline-none', className)} {...props} />);
Command.displayName = 'Command';

/** An Apple search field: a magnifier, a rounded systemFill ground, a 32 px height (42 on a phone). Show it only when the list is long. */
export const CommandInput = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Input>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Input>
>(({ className, ...props }, ref) => (
  <div
    // No focus ring here: the field takes focus as soon as its menu opens, so a ring would always show and read as an error
    // state. The caret marks the focus; keyboard users are already inside the open menu.
    className="mb-1.5 flex min-h-9 items-center gap-1.5 rounded-pop-row bg-fill-2 px-2 max-lg:min-h-12"
    cmdk-input-wrapper=""
  >
    <Search className="size-4 shrink-0 text-ink-2" aria-hidden />
    <CommandPrimitive.Input
      ref={ref}
      className={cn('min-h-9 w-full bg-transparent text-body text-ink outline-none focus-visible:outline-none placeholder:text-ink-2 max-lg:min-h-12', className)}
      {...props}
    />
  </div>
));
CommandInput.displayName = 'CommandInput';

/** The scrolling part of a list: it stops at 288 px (or the room on screen) and scrolls inside. */
export const CommandList = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.List>
>(({ className, ...props }, ref) => (
  <CommandPrimitive.List ref={ref} className={cn('max-h-72 overflow-y-auto overflow-x-hidden overscroll-contain', className)} {...props} />
));
CommandList.displayName = 'CommandList';

export const CommandEmpty = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Empty>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Empty>
>((props, ref) => <CommandPrimitive.Empty ref={ref} className="px-2 py-3 text-callout text-ink-2" {...props} />);
CommandEmpty.displayName = 'CommandEmpty';

/** A menu row: a leading check mark slot, the title, an optional trailing value. The highlighted row is tinted. */
export const CommandItem = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Item>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Item>
>(({ className, ...props }, ref) => <CommandPrimitive.Item ref={ref} className={cn(menuRow, className)} {...props} />);
CommandItem.displayName = 'CommandItem';
