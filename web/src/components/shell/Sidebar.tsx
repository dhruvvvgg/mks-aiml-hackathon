'use client';

import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { cn } from '@/lib/utils';

/** The product name on one line: "Celeris Demand Plan". On the icon rail it is read out but not drawn. */
export function Brand({ rail }: { rail?: boolean }) {
  return (
    <div className={cn('flex h-11 items-center px-2', rail && '[@media(max-height:760px)]:h-9')}>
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
 * every section, Help and the theme button included, fits with no scrolling and no scrollbar, down to a 700 px tall window: below
 * 760 px tall a compact mode tightens the rows, section titles and brand (a height media query).
 */
export function Sidebar() {
  return (
    <div data-sidebar-column="" className="hidden w-rail-icon shrink-0 bg-sidebar shadow-[inset_-1px_0_0_var(--color-rule)] md:block lg:w-rail">
      <aside className="sticky top-0 h-dvh w-full">
        <div className="flex h-full min-h-0 flex-col px-3 pb-2 pt-1">
          <Brand rail />
          <div className="min-h-0 flex-1" data-sidebar-scroll="">
            <NavListConnected variant="sidebar" />
          </div>
          <div className="mt-1 border-t border-rule pt-2 [@media(max-height:760px)]:pt-1">
            <ThemeToggle variant="sidebar" />
          </div>
        </div>
      </aside>
    </div>
  );
}
