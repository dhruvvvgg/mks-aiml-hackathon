'use client';

import { Suspense, useRef } from 'react';
import { usePathname } from 'next/navigation';
import { LoadingState } from '@/components/LoadingState';
import { Skeleton } from '@/components/ui/skeleton';
import { TooltipProvider } from '@/components/ui/tooltip';
import { Sidebar } from './Sidebar';
import { Toolbar } from './Toolbar';
import { ContextBarConnected } from './ContextBar';
import { SelectionProvider } from '@/lib/useSelection';
import { cn } from '@/lib/utils';
import { config } from '@/config';

/**
 * The page body. After the first navigation each new page fades in (opacity only, so nothing moves); the first load does
 * not animate. The page's own route key restarts the fade.
 */
function PageBody({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const first = useRef(pathname);
  const navigated = pathname !== first.current;
  return (
    <div key={pathname} className={cn('flex min-w-0 flex-1 flex-col', navigated && 'page-enter')}>
      {children}
    </div>
  );
}

/**
 * The frame of every page, in the Apple layout: a sidebar (240 px; an icon rail between md and lg; a sheet below md,
 * opened from the toolbar), then a column with the sticky toolbar (page title, filters, Reset), the context line and the
 * page. Pages do not render the toolbar. Everything is a solid fill on the grouped background.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <TooltipProvider delayDuration={config.tooltip.delayMs} skipDelayDuration={config.tooltip.skipMs}>
      <div className="min-h-dvh md:flex">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-control focus:bg-raised focus:px-3 focus:py-2 focus:text-ink focus:shadow-float"
        >
          Skip to content
        </a>
        <Sidebar />
        <div className="flex min-w-0 flex-1 flex-col">
          <Suspense
            fallback={
              <>
                <div className="h-toolbar border-b border-rule bg-paper" aria-hidden />
                <main id="main" className="flex min-w-0 flex-1 flex-col gap-4 p-4 lg:p-6" aria-busy="true">
                  <div aria-hidden className="flex flex-col gap-2">
                    <Skeleton className="h-8 w-56" />
                    <Skeleton className="h-4 w-full max-w-[72ch]" />
                  </div>
                  <LoadingState what="the page" />
                </main>
              </>
            }
          >
            <SelectionProvider>
              <Toolbar />
              <ContextBarConnected />
              <main id="main" className="flex min-w-0 flex-1 flex-col">
                <PageBody>{children}</PageBody>
              </main>
            </SelectionProvider>
          </Suspense>
        </div>
      </div>
    </TooltipProvider>
  );
}
