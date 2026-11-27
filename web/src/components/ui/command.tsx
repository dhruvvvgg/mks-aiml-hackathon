'use client';

import * as React from 'react';
import { Command as CommandPrimitive } from 'cmdk';
import { Search } from 'lucide-react';
import { cn } from '@/lib/utils';

export const Command = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive>
>(({ className, ...props }, ref) => (
  <CommandPrimitive ref={ref} className={cn('flex w-full flex-col overflow-hidden rounded-group bg-raised text-ink', className)} {...props} />
));
Command.displayName = 'Command';

export const CommandInput = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Input>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Input>
>(({ className, ...props }, ref) => (
  <div className="flex items-center gap-2 border-b border-rule px-3" cmdk-input-wrapper="">
    <Search className="size-4 shrink-0 text-ink-2" aria-hidden />
    <CommandPrimitive.Input
      ref={ref}
      className={cn(
        'min-h-10 w-full bg-transparent text-body text-ink outline-none placeholder:text-ink-2 max-lg:min-h-11',
        className,
      )}
      {...props}
    />
  </div>
));
CommandInput.displayName = 'CommandInput';

export const CommandList = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.List>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.List>
>(({ className, ...props }, ref) => (
  <CommandPrimitive.List ref={ref} className={cn('max-h-72 overflow-y-auto overflow-x-hidden p-1.5', className)} {...props} />
));
CommandList.displayName = 'CommandList';

export const CommandEmpty = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Empty>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Empty>
>((props, ref) => <CommandPrimitive.Empty ref={ref} className="px-3 py-4 text-callout text-ink-2" {...props} />);
CommandEmpty.displayName = 'CommandEmpty';

/** A menu row: a leading check mark slot, the title, an optional trailing value. The highlighted row is filled with the tint, as in a macOS menu. */
export const CommandItem = React.forwardRef<
  React.ElementRef<typeof CommandPrimitive.Item>,
  React.ComponentPropsWithoutRef<typeof CommandPrimitive.Item>
>(({ className, ...props }, ref) => (
  <CommandPrimitive.Item
    ref={ref}
    className={cn(
      'interactive relative flex min-h-9 cursor-default items-center gap-2 rounded-control px-2 text-body text-ink outline-none select-none data-[selected=true]:bg-fill-3 data-[disabled=true]:opacity-50 max-lg:min-h-11',
      className,
    )}
    {...props}
  />
));
CommandItem.displayName = 'CommandItem';
