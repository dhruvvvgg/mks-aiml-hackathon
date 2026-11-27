'use client';

import { useEffect, useState } from 'react';
import { usePathname } from 'next/navigation';
import { Menu } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Sheet, SheetContent, SheetTrigger } from '@/components/ui/sheet';
import { Brand } from './Sidebar';
import { NavListConnected } from './NavList';
import { ThemeToggle } from './ThemeToggle';
import { FilterBar } from './FilterBar';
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
 * The top toolbar: one row, solid, with a hairline below, sticky. From left to right: the menu button (phones), the page
 * title in a compact style (it appears once the page's own large title has scrolled away; on a phone it is always
 * there), the filters and Reset, and the theme button (phones; elsewhere the theme toggle is in the sidebar). It
 * never wraps: the filters fold into one "Filters" button when they would not fit (see FilterBar).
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
            'min-w-0 shrink truncate text-headline font-semibold md:w-48 md:shrink-0',
            'transition-opacity duration-[var(--dur-base)] ease-[var(--ease-standard)]',
            scrolled ? 'opacity-100' : 'opacity-100 md:opacity-0',
          )}
        >
          {title}
        </p>
        <FilterBar />
        <ThemeToggle variant="bar" className="-mr-2 shrink-0 md:hidden" />
      </div>
    </header>
  );
}
