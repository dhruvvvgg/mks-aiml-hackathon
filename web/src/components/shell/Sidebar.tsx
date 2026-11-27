'use client';

import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { cn } from '@/lib/utils';

/** The product name on one line: "Celeris Demand Plan". On the icon rail it is read out but not drawn. */
export function Brand({ rail }: { rail?: boolean }) {
  return (
    <div className="flex h-11 items-center px-2">
      <span className={cn('min-w-0 truncate text-headline font-semibold leading-tight', rail && 'max-lg:sr-only')}>
        <span>Celeris</span> <span>Demand Plan</span>
      </span>
    </div>
  );
}

/**
 * A macOS-style sidebar: 240 px from lg, an icon rail between md and lg, absent below md (the toolbar opens the same
 * list in a sheet). Solid fill, a hairline on its right edge. The fill and the hairline belong to a column that is as tall as the
 * whole page (a full-page capture, a print or an overscroll never shows the paper under it); only the aside inside it is sticky. The theme menu is at the bottom. The rows are tight enough that
 * every section, Help and the theme button included, fits a 768 px tall window with no scrolling; the list scrolls vertically
 * only in a shorter one, and never horizontally.
 */
export function Sidebar() {
  return (
    <div data-sidebar-column="" className="hidden w-rail-icon shrink-0 bg-sidebar shadow-[inset_-1px_0_0_var(--color-rule)] md:block lg:w-rail">
      <aside className="sticky top-0 h-dvh w-full">
        <div className="flex h-full min-h-0 flex-col px-3 pb-2 pt-1">
          <Brand rail />
          <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden" data-sidebar-scroll="">
            <NavListConnected variant="sidebar" />
          </div>
          <div className="mt-1 border-t border-rule pt-2">
            <ThemeToggle variant="sidebar" />
          </div>
        </div>
      </aside>
    </div>
  );
}
