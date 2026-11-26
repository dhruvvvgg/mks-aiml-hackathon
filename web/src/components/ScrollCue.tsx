'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { config } from '@/config';
import { cn } from '@/lib/utils';

/**
 * Wraps a wide table in a sideways scroller. While columns are hidden to the right it shows a short note
 * above and a fade on the right edge, so a reader knows the table scrolls. `watch` re-measures on data changes.
 */
export function ScrollCue({ children, watch, scrollClassName }: { children: React.ReactNode; watch?: unknown; /** Classes for the scrolling box, e.g. a max height so a sticky header has something to stick in. */ scrollClassName?: string }) {
  const scroller = useRef<HTMLDivElement>(null);
  /** 'none': fits; 'more': columns hidden to the right; 'end': scrolled all the way. */
  const [overflow, setOverflow] = useState<'none' | 'more' | 'end'>('none');

  const measure = useCallback(() => {
    const el = scroller.current;
    if (!el) return;
    const hidden = el.scrollWidth - el.clientWidth;
    setOverflow(hidden <= config.table.scrollSlackPx ? 'none' : el.scrollLeft >= hidden - config.table.scrollSlackPx ? 'end' : 'more');
  }, []);

  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    if (el.firstElementChild) ro.observe(el.firstElementChild);
    return () => ro.disconnect();
  }, [measure, watch]);

  return (
    <>
      {overflow !== 'none' ? (
        <p className="text-caption text-ink-2" data-testid="table-scroll-hint">
          Scroll sideways for more columns
        </p>
      ) : null}
      <div className="relative rounded-control border border-rule/70 group-data-[panel=default]/panel:border-transparent group-data-[panel=primary]/panel:border-transparent">
        <div ref={scroller} onScroll={measure} className={cn('overflow-x-auto rounded-control', scrollClassName)}>
          {children}
        </div>
        {overflow === 'more' ? (
          <span
            aria-hidden
            data-testid="table-scroll-fade"
            className="pointer-events-none absolute inset-y-0 right-0 z-20 w-2 rounded-r-control shadow-[inset_-8px_0_6px_-6px_var(--shadow-b)]"
          />
        ) : null}
      </div>
    </>
  );
}
