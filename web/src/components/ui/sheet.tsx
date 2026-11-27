'use client';

import * as React from 'react';
import * as DialogPrimitive from '@radix-ui/react-dialog';
import { X } from 'lucide-react';
import { cn } from '@/lib/utils';

export const Sheet = DialogPrimitive.Root;
export const SheetTrigger = DialogPrimitive.Trigger;
export const SheetClose = DialogPrimitive.Close;

interface SheetContentProps extends React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> {
  title: string;
  /** left: the sidebar on a phone; bottom: a bottom sheet. */
  side?: 'left' | 'bottom';
  /** What the sheet is, for a screen reader. */
  description?: string;
}

/** A solid sheet over a dimmed page: the sidebar below md (left) or a bottom sheet. */
export const SheetContent = React.forwardRef<React.ElementRef<typeof DialogPrimitive.Content>, SheetContentProps>(
  ({ className, children, title, side = 'left', description = 'Site navigation', ...props }, ref) => (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay data-scrim="" className="fixed inset-0 z-40 bg-scrim" />
      <DialogPrimitive.Content
        ref={ref}
        data-sheet={side}
        className={cn(
          'fixed isolate z-50 flex flex-col bg-sidebar text-ink shadow-float outline-none',
          side === 'left' ? 'inset-y-0 left-0 w-[min(20rem,calc(100vw-48px))] border-r border-rule' : 'inset-x-0 bottom-0 max-h-[85dvh] rounded-t-panel',
          className,
        )}
        {...props}
      >
        <div className="flex min-h-14 items-center justify-between px-4">
          <DialogPrimitive.Title className="text-headline font-semibold">{title}</DialogPrimitive.Title>
          <DialogPrimitive.Close
            aria-label="Close menu"
            className="inline-flex size-11 items-center justify-center rounded-control text-ink-2 interactive hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus"
          >
            <X className="size-4" aria-hidden />
          </DialogPrimitive.Close>
        </div>
        <DialogPrimitive.Description className="sr-only">{description}</DialogPrimitive.Description>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto overflow-x-hidden px-3 pb-3">{children}</div>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  ),
);
SheetContent.displayName = 'SheetContent';
