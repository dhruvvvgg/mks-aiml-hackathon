'use client';

import Link from 'next/link';
import { usePathname, useSearchParams } from 'next/navigation';
import { Suspense } from 'react';
import { NAV_SECTIONS, isActive } from '@/lib/nav';
import { withQuery } from '@/lib/filters';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import { config } from '@/config';

interface NavListProps {
  query: string;
  /** sidebar: full labels from lg, an icon rail with tooltips between md and lg. sheet: the phone menu, always full labels. */
  variant: 'sidebar' | 'sheet';
  onNavigate?: () => void;
}

/**
 * The source list. Sections (Today, History, Forecast, Act, Help), each with its items; the selected row is filled with the
 * tint. Every link carries the current query string, so filters persist across pages. It never scrolls sideways: a label that
 * would not fit is cut with an ellipsis and keeps its full text in `title`.
 */
function NavList({ query, variant, onNavigate }: NavListProps) {
  const pathname = usePathname();
  const rail = variant === 'sidebar';
  return (
    <nav aria-label="Main" className={cn('flex flex-col gap-0.5', rail && '[@media(max-height:760px)]:gap-0')}>
      {NAV_SECTIONS.map((section, index) => {
        const titled = section.items.length > 1 || section.label !== section.items[0].label;
        return (
          <div key={section.id} className={cn('flex flex-col gap-0.5', rail && '[@media(max-height:760px)]:gap-0')}>
            {titled ? <p className={cn('truncate px-3 pb-1 pt-3 text-footnote font-semibold text-ink-2', rail && 'max-lg:sr-only [@media(max-height:760px)]:pt-1.5 [@media(max-height:760px)]:pb-0.5')}>{section.label}</p> : null}
            {rail && index > 0 ? <div aria-hidden className="mx-3 my-1 hidden border-t border-rule max-lg:block" /> : null}
            <ul className={cn('flex flex-col gap-0.5', rail && '[@media(max-height:760px)]:gap-0')}>
              {section.items.map((item) => {
                const active = isActive(pathname, item.href);
                const Icon = item.icon;
                const link = (
                  <Link
                    href={withQuery(item.href, query)}
                    aria-current={active ? 'page' : undefined}
                    aria-label={rail ? item.label : undefined}
                    title={rail ? undefined : item.label}
                    onClick={onNavigate}
                    className={cn(
                      'interactive relative flex items-center gap-3 rounded-control px-3 text-callout font-medium focus-visible:outline-2 focus-visible:outline-focus',
                      variant === 'sheet' ? 'min-h-11' : 'min-h-7 max-lg:min-h-9 [@media(max-height:760px)]:min-h-6',
                      rail && 'max-lg:justify-center max-lg:px-0',
                      active ? 'bg-sidebar-select text-tint' : 'text-ink hover:bg-sidebar-hover',
                    )}
                  >
                    <Icon className={cn('size-4 shrink-0', !active && 'text-ink-2')} strokeWidth={config.icon.stroke} aria-hidden />
                    <span className={cn('min-w-0 truncate', rail && 'max-lg:sr-only')} title={item.label}>
                      {item.label}
                    </span>
                  </Link>
                );
                return (
                  <li key={item.href}>
                    {rail ? (
                      <Tooltip label={item.label} className="lg:hidden">
                        {link}
                      </Tooltip>
                    ) : (
                      link
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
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
