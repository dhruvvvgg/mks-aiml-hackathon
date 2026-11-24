'use client';

import Link from 'next/link';
import { usePathname, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { NAV_SECTIONS, isActive } from '@/lib/nav';
import { withQuery } from '@/lib/filters';
import { cn } from '@/lib/utils';

interface NavListProps {
  query: string;
  variant: 'rail' | 'sheet';
  onNavigate?: () => void;
}

/** Navigation links. Every link carries the current query string, so filters persist across pages. */
function NavList({ query, variant, onNavigate }: NavListProps) {
  const pathname = usePathname();
  const rail = variant === 'rail';
  return (
    <nav aria-label="Main" className="flex flex-col gap-2">
      {NAV_SECTIONS.map((section, index) => (
        <div key={section.id} className="flex flex-col gap-0.5">
          {section.items.length > 1 || section.label !== section.items[0].label ? (
            <p
              className={cn(
                'px-2 pt-2 text-label font-semibold text-ink-2',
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
                      'flex min-h-10 items-center gap-2 rounded-control border-l-2 px-2 text-body transition-colors duration-150 ease-out focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
                      rail && 'max-xl:justify-center',
                      active
                        ? 'border-history bg-accent font-semibold text-ink'
                        : 'border-transparent text-ink-2 hover:bg-accent hover:text-ink',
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
