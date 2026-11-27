'use client';

import { useEffect, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';
import { Menu } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetTrigger } from '@/components/ui/sheet';
import { Brand } from './Sidebar';
import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { FilterBar } from './FilterBar';
import { ContextStripCompact, ContextStripFull } from './ContextStrip';
import { config } from '@/config';
import { findNavItem } from '@/lib/nav';
import { cn } from '@/lib/utils';

/** The phone menu: a button in the toolbar that opens the sidebar's list in a sheet. */
function MenuSheet() {
  const [open, setOpen] = useState(false);
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="plain" size="icon" className="-ml-2 shrink-0 md:hidden" aria-label="Open menu">
          <Menu aria-hidden />
        </Button>
      </SheetTrigger>
      <SheetContent title="Menu" side="left" aria-describedby={undefined}>
        <Brand />
        <NavListConnected variant="sheet" onNavigate={() => setOpen(false)} />
        <div className="mt-auto border-t border-rule pt-2">
          <ThemeToggle variant="sheet" />
        </div>
      </SheetContent>
    </Sheet>
  );
}

/**
 * The filters and the context, in the room between the page title and the right edge. The room is measured on this box (so the
 * toolbar never wraps and never scrolls sideways) and decides three layouts:
 *   wide      the five filters, then the context written out to their right (scope, months, series, rows, reliability, data notes)
 *   medium    the five filters, and the context behind one "i" button
 *   narrow    one "Filters" button, and the "i" button
 * Until it has been measured the controls are laid out but not drawn, so the toolbar does not change height on load.
 */
function ToolbarControls() {
  const box = useRef<HTMLDivElement>(null);
  const [room, setRoom] = useState<number | null>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const read = () => setRoom(Math.floor(el.getBoundingClientRect().width));
    read();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const inline = room === null || room >= config.toolbar.inlineFiltersMinPx;
  const wide = room !== null && room >= config.toolbar.inlineFiltersMinPx + config.toolbar.contextStripMinPx;
  return (
    <div ref={box} className={cn('flex min-w-0 flex-1 items-center gap-3', room === null && 'invisible')}>
      <FilterBar inline={inline} />
      {wide ? <ContextStripFull className="flex-1" /> : <ContextStripCompact className="ml-auto" />}
    </div>
  );
}

/**
 * The top toolbar: one row, solid, with a hairline below, sticky. From left to right: the menu button (phones), the page
 * title in a compact style (phones only, once the page's own large title has scrolled away; from md the sidebar names the page),
 * the filters, which start on the content's left edge (the page margin, 24 px, the same x as the page title and the cards below), the
 * context of the view (see ToolbarControls) and the theme button (phones; elsewhere the theme menu is in the sidebar). It never wraps: the filters fold into one "Filters" button when they would not fit, and the context into one "i" button.
 */
export function Toolbar() {
  const pathname = usePathname();
  const title = findNavItem(pathname)?.title ?? 'Celeris';
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const read = () => setScrolled(window.scrollY > config.toolbar.titleScrollPx);
    read();
    window.addEventListener('scroll', read, { passive: true });
    return () => window.removeEventListener('scroll', read);
  }, [pathname]);

  return (
    <header data-toolbar="" className="sticky top-0 z-30 h-toolbar border-b border-rule bg-paper">
      <div className="mx-auto flex h-full w-full max-w-page items-center gap-3 px-4 md:px-6">
        <MenuSheet />
        <p
          aria-hidden
          title={title}
          className={cn(
            'min-w-0 shrink truncate text-headline font-semibold md:hidden',
            'transition-opacity duration-[var(--dur-base)] ease-[var(--ease-standard)]',
            scrolled ? 'opacity-100' : 'opacity-0',
          )}
        >
          {title}
        </p>
        <ToolbarControls />
        <ThemeToggle variant="bar" className="-mr-2 shrink-0 md:hidden" />
      </div>
    </header>
  );
}
