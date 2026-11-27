'use client';

import * as React from 'react';
import * as PopoverPrimitive from '@radix-ui/react-popover';
import { config } from '@/config';
import { cn, popSurface } from '@/lib/utils';

export const Popover = PopoverPrimitive.Root;
export const PopoverTrigger = PopoverPrimitive.Trigger;
export const PopoverAnchor = PopoverPrimitive.Anchor;

/**
 * The app's one floating surface (see popSurface): solid raised ground, a 12 px radius, a hairline ring, a soft small shadow
 * and a 7 px pad. It opens from its trigger (aligned to it, and shifted back inside the window when it would overflow, 12 px
 * from the edge), fades and scales from 0.98 over 150 ms, never grows taller than the room left on screen, and scrolls inside
 * when its content is longer. No blur, no transparency.
 */
export const PopoverContent = React.forwardRef<
  React.ElementRef<typeof PopoverPrimitive.Content>,
  React.ComponentPropsWithoutRef<typeof PopoverPrimitive.Content>
>(({ className, align = 'start', sideOffset = config.layout.popoverOffset, collisionPadding = config.layout.popoverEdge, ...props }, ref) => (
  <PopoverPrimitive.Portal>
    <PopoverPrimitive.Content
      ref={ref}
      align={align}
      sideOffset={sideOffset}
      collisionPadding={collisionPadding}
      data-pop=""
      className={cn(popSurface, 'max-h-[var(--radix-popover-content-available-height)] max-w-[calc(100vw-24px)] overflow-y-auto overflow-x-hidden p-2', className)}
      {...props}
    />
  </PopoverPrimitive.Portal>
));
PopoverContent.displayName = 'PopoverContent';
