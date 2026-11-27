'use client';

import * as React from 'react';
import * as TooltipPrimitive from '@radix-ui/react-tooltip';
import { cn, popSurface } from '@/lib/utils';
import { config } from '@/config';

export const TooltipProvider = TooltipPrimitive.Provider;

/**
 * A label for an icon-only control, on hover and keyboard focus. The shared floating surface (popSurface), small, and not the only name the control has:
 * the trigger keeps its own aria-label. `className` goes on the bubble (for example `lg:hidden` where the label is already visible).
 */
interface TooltipProps extends Omit<React.ComponentPropsWithoutRef<typeof TooltipPrimitive.Trigger>, 'children' | 'className'> {
  label: string;
  side?: 'top' | 'right' | 'bottom' | 'left';
  className?: string;
  children: React.ReactElement;
}

export const Tooltip = React.forwardRef<HTMLButtonElement, TooltipProps>(({ label, side = 'right', className, children, ...rest }, ref) => (
  <TooltipPrimitive.Root>
    {/* extra props (from a wrapping trigger such as a menu's) reach the control inside */}
    <TooltipPrimitive.Trigger asChild ref={ref} {...rest}>
      {children}
    </TooltipPrimitive.Trigger>
    <TooltipPrimitive.Portal>
      <TooltipPrimitive.Content
        side={side}
        sideOffset={config.layout.tooltipOffset}
        data-pop=""
        className={cn(popSurface, 'px-2.5 py-1.5 text-footnote font-medium', className)}
      >
        {label}
      </TooltipPrimitive.Content>
    </TooltipPrimitive.Portal>
  </TooltipPrimitive.Root>
));
Tooltip.displayName = 'Tooltip';
