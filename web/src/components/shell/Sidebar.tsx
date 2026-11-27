'use client';

import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { cn } from '@/lib/utils';

/** The product name: "Celeris" over "Demand plan". On the icon rail it is read out but not drawn. */
export function Brand({ rail }: { rail?: boolean }) {
  return (
    <div className="flex min-h-14 items-center px-2.5">
      <span className={cn('min-w-0', rail && 'max-lg:sr-only')}>
        <span className="block truncate text-headline font-semibold leading-tight">Celeris</span>
        <span className="block truncate text-caption-1 leading-tight text-ink-2">Demand plan</span>
      </span>
    </div>
  );
}

/**
 * A macOS-style sidebar: 240 px from lg, an icon rail between md and lg, absent below md (the toolbar opens the same
 * list in a sheet). Solid fill, a hairline on its right edge. The theme toggle is at the bottom. It scrolls vertically
 * if the window is short and never horizontally.
 */
export function Sidebar() {
  return (
    <aside className="sticky top-0 hidden h-dvh w-rail-icon shrink-0 border-r border-rule bg-sidebar md:block lg:w-rail">
      <div className="flex h-full min-h-0 flex-col gap-1 px-3 pb-3 pt-1">
        <Brand rail />
        <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden" data-sidebar-scroll="">
          <NavListConnected variant="sidebar" />
        </div>
        <div className="border-t border-rule pt-2">
          <ThemeToggle variant="sidebar" />
        </div>
      </div>
    </aside>
  );
}
