'use client';

import * as React from 'react';
import * as DialogPrimitive from '@radix-ui/react-dialog';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

export const Sheet = DialogPrimitive.Root;
export const SheetTrigger = DialogPrimitive.Trigger;
export const SheetClose = DialogPrimitive.Close;

/** Bottom sheet: the menu on narrow screens. */
export const SheetContent = React.forwardRef<
  React.ElementRef<typeof DialogPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> & { title: string }
>(({ className, children, title, ...props }, ref) => (
  <DialogPrimitive.Portal>
    <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-ink/40" />
    <DialogPrimitive.Content
      ref={ref}
      data-sheet=""
      className={cn(
        'fixed inset-x-0 bottom-0 isolate z-50 flex max-h-[85dvh] flex-col rounded-t-panel border border-rule bg-surface shadow-float outline-none',
        className,
      )}
      {...props}
    >
      <div className="flex items-center justify-between border-b border-rule px-4 py-2">
        <DialogPrimitive.Title className="font-display text-section font-semibold">{title}</DialogPrimitive.Title>
        <DialogPrimitive.Close
          aria-label="Close menu"
          className="inline-flex size-11 items-center justify-center rounded-control text-ink-2 transition-colors duration-150 hover:bg-accent focus-visible:outline-2 focus-visible:outline-focus"
        >
          <X className="size-4" aria-hidden />
        </DialogPrimitive.Close>
      </div>
      <DialogPrimitive.Description className="sr-only">Site navigation</DialogPrimitive.Description>
      <div className="overflow-y-auto p-2">{children}</div>
    </DialogPrimitive.Content>
  </DialogPrimitive.Portal>
));
SheetContent.displayName = 'SheetContent';
