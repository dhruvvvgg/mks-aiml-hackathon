'use client';

import * as React from 'react';
import * as TooltipPrimitive from '@radix-ui/react-tooltip';
import { cn } from '@/lib/utils';
import { config } from '@/config';

export const TooltipProvider = TooltipPrimitive.Provider;

/**
 * A label for an icon-only control, on hover and keyboard focus. Solid, small, and not the only name the control has:
 * the trigger keeps its own aria-label. `className` goes on the bubble (for example `lg:hidden` where the label is already visible).
 */
export function Tooltip({ label, side = 'right', className, children }: { label: string; side?: 'top' | 'right' | 'bottom' | 'left'; className?: string; children: React.ReactElement }) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          side={side}
          sideOffset={config.layout.tooltipOffset}
          data-pop=""
          className={cn('isolate z-50 rounded-control bg-raised px-2.5 py-1.5 text-footnote font-medium text-ink shadow-float ring-1 ring-rule', className)}
        >
          {label}
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
