'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { config } from '@/config';

/**
 * Wraps a wide table in a sideways scroller. While columns are hidden to the right it shows a short note
 * above and a fade on the right edge, so a reader knows the table scrolls. `watch` re-measures on data changes.
 */
export function ScrollCue({ children, watch }: { children: React.ReactNode; watch?: unknown }) {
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
      <div className="relative rounded-control border border-rule">
        <div ref={scroller} onScroll={measure} className="overflow-x-auto rounded-control">
          {children}
        </div>
        {overflow === 'more' ? (
          <span
            aria-hidden
            data-testid="table-scroll-fade"
            className="pointer-events-none absolute inset-y-0 right-0 w-8 rounded-r-control bg-[linear-gradient(to_left,var(--color-ink-3),transparent)] opacity-30"
          />
        ) : null}
      </div>
    </>
  );
}
