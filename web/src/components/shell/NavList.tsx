'use client';

import Link from 'next/link';
import { usePathname, useSearchParams } from 'next/navigation';
import { Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { NAV_SECTIONS, isActive } from '@/lib/nav';
import { withQuery } from '@/lib/filters';
import { cn } from '@/lib/utils';

interface NavListProps {
  query: string;
  variant: 'rail' | 'sheet';
  onNavigate?: () => void;
}

/**
 * Navigation links. Every link carries the current query string, so filters persist across pages.
 * The active highlight is one element that slides between items (transform), placed from the active link's measured
 * position; until it has been measured the active link paints its own background, so there is no flash.
 */
function NavList({ query, variant, onNavigate }: NavListProps) {
  const pathname = usePathname();
  const rail = variant === 'rail';
  const nav = useRef<HTMLElement>(null);
  const [slot, setSlot] = useState<{ y: number; h: number } | null>(null);
  const [ready, setReady] = useState(false);

  const measure = useCallback(() => {
    const el = nav.current;
    const link = el?.querySelector<HTMLElement>('a[aria-current="page"]');
    if (!el || !link) {
      setSlot(null);
      return;
    }
    const y = link.getBoundingClientRect().top - el.getBoundingClientRect().top;
    const h = link.getBoundingClientRect().height;
    setSlot((s) => (s && s.y === y && s.h === h ? s : { y, h }));
  }, []);

  useLayoutEffect(measure, [measure, pathname]);
  useEffect(() => {
    const el = nav.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);
  // switch the slide on only after the first placement, so the highlight never animates in from the corner
  useEffect(() => {
    if (!slot || ready) return;
    const f = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(f);
  }, [slot, ready]);

  return (
    <nav ref={nav} aria-label="Main" className="relative flex flex-col gap-2">
      {slot ? <span aria-hidden data-ready={ready} className="nav-indicator" style={{ height: slot.h, transform: `translateY(${slot.y}px)` }} /> : null}
      {NAV_SECTIONS.map((section, index) => (
        <div key={section.id} className="flex flex-col gap-0.5">
          {section.items.length > 1 || section.label !== section.items[0].label ? (
            <p
              className={cn(
                'px-2 pt-2 text-caption font-semibold text-ink-2',
                rail && 'max-xl:sr-only',
              )}
            >
              {section.label}
            </p>
          ) : null}
          {rail && index > 0 ? <div aria-hidden className="mx-2 hidden border-t border-rule max-xl:block" /> : null}
          <ul className="flex flex-col gap-0.5">
            {section.items.map((item) => {
              const active = isActive(pathname, item.href);
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={withQuery(item.href, query)}
                    aria-current={active ? 'page' : undefined}
                    aria-label={rail ? item.label : undefined}
                    title={rail ? item.label : undefined}
                    onClick={onNavigate}
                    className={cn(
                      'interactive relative flex min-h-10 items-center gap-2 rounded-control px-2 text-body focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
                      rail && 'max-xl:justify-center',
                      active
                        ? cn('font-semibold text-ink', !slot && 'bg-history/12')
                        : 'text-ink-2 hover:bg-accent hover:text-ink',
                    )}
                  >
                    <Icon className="size-4 shrink-0" aria-hidden />
                    <span className={cn('truncate', rail && 'max-xl:sr-only')}>{item.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function Connected(props: Omit<NavListProps, 'query'>) {
  const query = useSearchParams().toString();
  return <NavList query={query} {...props} />;
}

/** Reads the query string client-side; the static HTML renders the links without it. */
export function NavListConnected(props: Omit<NavListProps, 'query'>) {
  return (
    <Suspense fallback={<NavList query="" {...props} />}>
      <Connected {...props} />
    </Suspense>
  );
}
