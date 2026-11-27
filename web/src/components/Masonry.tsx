'use client';

import { Children, isValidElement, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { config } from '@/config';
import { layoutMasonry, pickPreset, type MasonryPreset } from '@/lib/masonry';
import { cn } from '@/lib/utils';

interface MasonryProps {
  /** Each child is one card. Put a key on children that come from a list. */
  children: React.ReactNode;
  /** Column count and gap by width; defaults to config.masonry.presets (1 column, 2 from md, 3 from xl). */
  presets?: readonly MasonryPreset[];
  className?: string;
  /** Classes for the wrapper around each card (rarely needed). */
  itemClassName?: string;
}

interface Measured {
  width: number;
  heights: number[];
}

const same = (a: Measured, b: Measured) => a.width === b.width && a.heights.length === b.heights.length && a.heights.every((h, i) => h === b.heights[i]);

/**
 * Cards in balanced columns. Each card goes to the column that is shortest at that moment (see lib/masonry.ts), so the
 * columns even out by placement; a card is never stretched, it hugs its own content, and every column starts at the same
 * top edge. The cards stay in the DOM in source order (screen readers and the Tab key read them in that order) and are
 * positioned with left and top.
 *
 * Cards are measured with a ResizeObserver, so a card that collapses, expands or finishes loading moves its neighbours
 * on the same frame. Before the first measurement (the static HTML, and the first frame after hydration) the cards are a
 * plain single column; they are placed once, before the next paint.
 *
 *   <Masonry>
 *     <Panel title="A" collapsible>...</Panel>
 *     <Panel title="B">...</Panel>
 *   </Masonry>
 */
export function Masonry({ children, presets = config.masonry.presets, className, itemClassName }: MasonryProps) {
  const root = useRef<HTMLDivElement>(null);
  const nodes = useRef<(HTMLDivElement | null)[]>([]);
  const refs = useRef<((node: HTMLDivElement | null) => void)[]>([]);
  const observer = useRef<ResizeObserver | null>(null);
  const [measured, setMeasured] = useState<Measured>({ width: 0, heights: [] });
  const [settled, setSettled] = useState(false);

  const cards = useMemo(() => Children.toArray(children), [children]);
  const count = cards.length;

  const measure = useCallback(() => {
    const el = root.current;
    if (!el) return;
    const next: Measured = {
      width: Math.floor(el.clientWidth),
      heights: nodes.current.slice(0, count).map((n) => (n ? Math.ceil(n.getBoundingClientRect().height) : 0)),
    };
    setMeasured((prev) => (same(prev, next) ? prev : next));
  }, [count]);
  const measureRef = useRef(measure);
  useLayoutEffect(() => {
    measureRef.current = measure;
  });

  // After every commit: place cards the moment they exist or change, before paint.
  useLayoutEffect(() => {
    measure();
  });

  // One observer for the Masonry and every card: a width change (window, sidebar) or a height change (collapse, data) re-places.
  useEffect(() => {
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => measureRef.current());
    observer.current = ro;
    if (root.current) ro.observe(root.current);
    nodes.current.forEach((n) => n && ro.observe(n));
    return () => {
      ro.disconnect();
      observer.current = null;
    };
  }, []);

  const refFor = (i: number) =>
    (refs.current[i] ??= (node: HTMLDivElement | null) => {
      const prev = nodes.current[i];
      if (prev && prev !== node) observer.current?.unobserve(prev);
      nodes.current[i] = node;
      if (node) observer.current?.observe(node);
    });

  const preset = pickPreset(measured.width, presets);
  const ready = measured.width > 0 && measured.heights.length === count && count > 0;
  const layout = useMemo(() => (ready ? layoutMasonry(measured.heights, measured.width, { ...preset, columns: Math.min(preset.columns, count) }) : null), [ready, measured, preset, count]);

  // Position changes ease only once the cards have been placed, so nothing slides in from the corner on load.
  useEffect(() => {
    if (!ready || settled) return;
    const f = requestAnimationFrame(() => setSettled(true));
    return () => cancelAnimationFrame(f);
  }, [ready, settled]);

  return (
    <div
      ref={root}
      data-masonry=""
      data-ready={ready}
      data-settled={settled}
      data-columns={layout?.columns}
      className={cn('masonry', !ready && 'flex flex-col gap-4', className)}
      style={layout ? { height: layout.height } : undefined}
    >
      {cards.map((card, i) => {
        const p = layout?.items[i];
        return (
          <div
            key={isValidElement(card) && card.key != null ? card.key : i}
            ref={refFor(i)}
            data-masonry-item=""
            className={cn('masonry-item min-w-0', itemClassName)}
            style={p ? { width: p.width, left: p.x, top: p.y } : undefined}
          >
            {card}
          </div>
        );
      })}
    </div>
  );
}
