'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { config } from '@/config';
import { cn } from '@/lib/utils';

export interface SectionLink {
  /** The id of the section element (a <Section id>): the link target and the URL hash. */
  id: string;
  /** One or two words. */
  label: string;
}

/** The URL hash of a section id, kept in the address bar without adding a history entry. */
function setHash(id: string) {
  try {
    window.history.replaceState(window.history.state, '', `${window.location.pathname}${window.location.search}#${id}`);
  } catch {
    // a sandboxed frame may refuse; the scroll still happened
  }
}

/**
 * The in-page section menu of a long page: a compact row of pill links that sticks under the toolbar once the page header has scrolled away.
 * Solid `paper` ground with a hairline below, so the page never shows through. The link of the section being read is the filled pill
 * (an IntersectionObserver watches the sections); a click scrolls smoothly to the section (instantly under reduced motion) and puts its id
 * in the URL hash. A section that is not on the page (while its data loads, or a view that has none) is left out. At phone width the row scrolls
 * inside itself, with the same edge shadow as a wide table, and the current pill is kept in view.
 */
export function SectionNav({ sections }: { sections: readonly SectionLink[] }) {
  const [present, setPresent] = useState<string[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [more, setMore] = useState(false);
  const row = useRef<HTMLUListElement>(null);
  const bar = useRef<HTMLElement>(null);
  const key = sections.map((s) => s.id).join('|');

  // which sections exist now: the page draws them once its data has loaded
  useEffect(() => {
    const ids = key.split('|');
    const main = document.getElementById('main');
    let frame = 0;
    const read = () => {
      frame = 0;
      const next = ids.filter((id) => document.getElementById(id));
      setPresent((p) => (p.join('|') === next.join('|') ? p : next));
    };
    read();
    if (!main || typeof MutationObserver === 'undefined') return;
    const mo = new MutationObserver(() => {
      if (!frame) frame = requestAnimationFrame(read);
    });
    mo.observe(main, { childList: true, subtree: true });
    return () => {
      mo.disconnect();
      if (frame) cancelAnimationFrame(frame);
    };
  }, [key]);

  // the section being read: the first one that crosses the band under the toolbar and this menu
  useEffect(() => {
    if (present.length === 0 || typeof IntersectionObserver === 'undefined') return;
    const offset = (bar.current?.getBoundingClientRect().height ?? 0) + config.toolbar.heightPx;
    const seen = new Set<string>();
    const foot = () => window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - config.table.scrollSlackPx;
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => (e.isIntersecting ? seen.add(e.target.id) : seen.delete(e.target.id)));
        const first = foot() ? present[present.length - 1] : present.find((id) => seen.has(id));
        if (first) setActive(first);
      },
      { rootMargin: `-${offset}px 0px -${config.sectionNav.bottomMarginPct}% 0px` },
    );
    present.forEach((id) => {
      const el = document.getElementById(id);
      if (el) io.observe(el);
    });
    // at the very foot of the page a short last section never reaches the reading band, so the last one is current
    const atFoot = () => {
      if (foot()) setActive(present[present.length - 1]);
    };
    window.addEventListener('scroll', atFoot, { passive: true });
    return () => {
      io.disconnect();
      window.removeEventListener('scroll', atFoot);
    };
  }, [present]);

  // an id in the address opens on its section
  useEffect(() => {
    if (present.length === 0) return;
    const id = window.location.hash.slice(1);
    if (id && present.includes(id)) {
      document.getElementById(id)?.scrollIntoView();
      setActive(id);
    }
    // only when the sections first appear
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [present.length > 0]);

  // keep the current pill in view inside a row that scrolls, and show the edge shadow while more is hidden
  const measure = useCallback(() => {
    const el = row.current;
    if (!el) return;
    const hidden = el.scrollWidth - el.clientWidth;
    setMore(hidden > config.table.scrollSlackPx && el.scrollLeft < hidden - config.table.scrollSlackPx);
  }, []);
  useEffect(() => {
    const el = row.current;
    if (!el) return;
    measure();
    const ro = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
    ro?.observe(el);
    return () => ro?.disconnect();
  }, [measure, present]);
  useEffect(() => {
    const el = row.current;
    const cur = el?.querySelector<HTMLElement>('[aria-current="location"]');
    if (!el || !cur || el.scrollWidth <= el.clientWidth) return;
    el.scrollTo({ left: cur.offsetLeft - (el.clientWidth - cur.offsetWidth) / 2 });
  }, [active]);

  if (present.length < 2) return null;
  const links = sections.filter((s) => present.includes(s.id));
  const current = active && present.includes(active) ? active : present[0];
  const go = (e: React.MouseEvent, id: string) => {
    const target = document.getElementById(id);
    if (!target) return;
    e.preventDefault();
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    target.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    setHash(id);
    setActive(id);
  };
  return (
    <nav
      ref={bar}
      aria-label="On this page"
      data-section-nav=""
      className="sticky top-toolbar z-20 -mx-4 border-b border-rule bg-paper shadow-[0_2px_4px_var(--card-shadow)] lg:-mx-6"
    >
      <div className="relative mx-auto max-w-page px-4 lg:px-6">
        <ul ref={row} onScroll={measure} className="m-0 flex list-none items-center gap-1 overflow-x-auto p-0 py-1.5">
          {links.map((s) => {
            const on = s.id === current;
            return (
              <li key={s.id} className="shrink-0">
                <a
                  href={`#${s.id}`}
                  aria-current={on ? 'location' : undefined}
                  onClick={(e) => go(e, s.id)}
                  className={cn(
                    'interactive relative flex min-h-8 items-center whitespace-nowrap rounded-full px-3 text-callout focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
                    on ? 'bg-history font-semibold text-on-history' : 'font-medium text-ink hover:bg-fill',
                  )}
                >
                  {s.label}
                </a>
              </li>
            );
          })}
        </ul>
        {more ? (
          <span
            aria-hidden
            data-testid="section-nav-fade"
            className="pointer-events-none absolute inset-y-0 right-0 w-2 shadow-[inset_-8px_0_6px_-6px_var(--shadow-b)] lg:hidden"
          />
        ) : null}
      </div>
    </nav>
  );
}
