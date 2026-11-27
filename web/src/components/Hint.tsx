'use client';

import { Info } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';

/** Small "what does this mean" popover; works on touch, unlike a title tooltip. */
export function Hint({ label, ariaLabel, children }: { label: string; /** Replaces "What is {label}?". */ ariaLabel?: string; children: React.ReactNode }) {
  return (
    <Popover>
      <PopoverTrigger
        aria-label={ariaLabel ?? `What is ${label}?`}
        className="inline-flex size-10 items-center justify-center rounded-control text-ink-2 interactive hover:bg-fill-3 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-lg:size-11"
      >
        <Info className="size-4" aria-hidden />
      </PopoverTrigger>
      <PopoverContent className="w-72 p-2 text-callout"><div className="px-2 py-1.5">{children}</div></PopoverContent>
    </Popover>
  );
}
