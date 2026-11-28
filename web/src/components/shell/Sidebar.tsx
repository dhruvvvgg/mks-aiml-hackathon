'use client';

import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { cn } from '@/lib/utils';

/** The product name on one line: "Celeris Demand Plan". On the icon rail it is read out but not drawn. */
export function Brand({ rail }: { rail?: boolean }) {
  return (
    <div className={cn('flex shrink-0 items-center px-2', rail ? 'pt-2' : 'h-11')}>
      <span className={cn('min-w-0 truncate text-headline font-semibold leading-tight', rail && 'max-lg:sr-only')}>
        <span>Celeris</span> <span>Demand Plan</span>
      </span>
    </div>
  );
}

/**
 * A macOS-style sidebar: 240 px from lg, an icon rail between md and lg, absent below md (the toolbar opens the same
 * list in a sheet). Solid fill, a hairline on its right edge. The fill and the hairline belong to a column that is as tall as the
 * whole page (a full-page capture, a print or an overscroll never shows the paper under it); only the aside inside it is sticky.
 * The aside is one flex column that uses its whole height: the brand on top, the nav growing in the middle (its sections share the
 * spare height evenly, and the rows and gaps scale with the window height through the --nav-row and --nav-gap tokens, see NavList),
 * and the theme control pinned at the bottom. It never scrolls and shows no scrollbar, down to a 700 px tall window; rows stop
 * growing at 36 px.
 */
export function Sidebar() {
  return (
    <div data-sidebar-column="" className="hidden w-rail-icon shrink-0 bg-sidebar shadow-[inset_-1px_0_0_var(--color-rule)] md:block lg:w-rail">
      <aside className="sticky top-0 h-dvh w-full overflow-hidden">
        <div className="flex h-full min-h-0 flex-col px-3 pb-3 pt-2">
          <Brand rail />
          <div className="flex min-h-0 flex-1 flex-col py-[var(--nav-edge)]" data-sidebar-scroll="">
            <NavListConnected variant="sidebar" />
          </div>
          <div className="shrink-0 border-t border-rule pt-2">
            <ThemeToggle variant="sidebar" />
          </div>
        </div>
      </aside>
    </div>
  );
}
