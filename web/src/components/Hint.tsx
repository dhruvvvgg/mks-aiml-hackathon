'use client';

import { Info } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';

/** Small "what does this mean" popover; works on touch, unlike a title tooltip. The glyph button is 28 px; a pseudo-element extends its hit area to 36 px (44 on a phone). One per card, in the header's actions slot (see <Panel hint>). */
export function Hint({ label, ariaLabel, children }: { label: string; /** Replaces "What is {label}?". */ ariaLabel?: string; children: React.ReactNode }) {
  return (
    <Popover>
      <PopoverTrigger
        aria-label={ariaLabel ?? `What is ${label}?`}
        className="interactive relative inline-flex size-7 shrink-0 items-center justify-center rounded-control text-ink-2 after:absolute after:-inset-1 after:content-[''] hover:bg-fill-3 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-lg:after:-inset-2"
      >
        <Info className="size-4" aria-hidden />
      </PopoverTrigger>
      <PopoverContent className="w-80 p-2 text-callout"><div className="flex flex-col gap-2 px-2 py-1">{children}</div></PopoverContent>
    </Popover>
  );
}
