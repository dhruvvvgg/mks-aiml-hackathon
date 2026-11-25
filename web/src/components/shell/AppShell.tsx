'use client';

import { Suspense, useState } from 'react';
import { usePathname } from 'next/navigation';
import { Menu } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetTrigger } from '@/components/ui/sheet';
import { LoadingState } from '@/components/LoadingState';
import { Skeleton } from '@/components/ui/skeleton';
import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { FilterBar } from './FilterBar';
import { ContextBarConnected } from './ContextBar';
import { SelectionProvider } from '@/lib/useSelection';
import { findNavItem } from '@/lib/nav';

function Brand({ compact }: { compact?: boolean }) {
  return (
    <div className="flex min-h-10 items-center px-2 max-xl:min-h-0">
      <span className={compact ? 'max-xl:sr-only' : ''}>
        <span className="block font-display text-section font-semibold leading-tight">Celeris</span>
        <span className="block text-caption leading-tight text-ink-2">Demand plan</span>
      </span>
    </div>
  );
}

function MobileBar() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const current = findNavItem(pathname);
  return (
    <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-rule bg-surface px-2 py-1 lg:hidden">
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Open menu">
            <Menu aria-hidden />
          </Button>
        </SheetTrigger>
        <SheetContent title="Menu" aria-describedby={undefined}>
          <NavListConnected variant="sheet" onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>
      <span className="font-display text-section font-semibold">{current?.label ?? 'Celeris'}</span>
      <ThemeToggle variant="bar" />
    </header>
  );
}

/**
 * Left rail (208 px, icons only below the wide breakpoint, a bottom-sheet menu below the narrow one),
 * filter bar, context bar (fed by useSelection), then the page. Pages do not render the context bar.
 */
export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-dvh lg:flex">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded-control focus:bg-surface focus:px-3 focus:py-2 focus:text-ink focus:shadow-float"
      >
        Skip to content
      </a>
      <aside className="hidden w-rail-icon shrink-0 border-r border-rule bg-surface lg:block xl:w-rail">
        <div className="sticky top-0 flex h-dvh flex-col gap-2 overflow-y-auto p-2">
          <Brand compact />
          <NavListConnected variant="rail" />
          <div className="mt-auto border-t border-rule pt-2">
            <ThemeToggle variant="rail" />
          </div>
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <MobileBar />
        <Suspense
          fallback={
            <>
              <div className="h-14 border-b border-rule bg-surface" aria-hidden />
              <div className="h-10 border-b border-rule bg-surface" aria-hidden />
              <main id="main" className="flex min-w-0 flex-1 flex-col gap-4 p-4" aria-busy="true">
                <div aria-hidden className="flex flex-col gap-2">
                  <Skeleton className="h-7 w-56" />
                  <Skeleton className="h-4 w-full max-w-[72ch]" />
                </div>
                <LoadingState what="the page" />
              </main>
            </>
          }
        >
          <SelectionProvider>
            <FilterBar />
            <ContextBarConnected />
            <main id="main" className="flex min-w-0 flex-1 flex-col">
              {children}
            </main>
          </SelectionProvider>
        </Suspense>
      </div>
    </div>
  );
}
