'use client';

import { createContext, useContext, useState } from 'react';
import { createPortal } from 'react-dom';

/** The element the header's right-hand column lives in; <PageAside> portals into it. */
const AsideTarget = createContext<HTMLElement | null>(null);

interface PageHeaderProps {
  title: string;
  /** Usually an <Insight />: the computed description (left), with its sources behind a small disclosure; it may also fill the right column through <PageAside>. */
  children?: React.ReactNode;
}

/**
 * Page title (large title, bold) and the description under it, across the full width of the content: the title and the lede
 * (up to 90 characters a line) on the left, and from xl (1280 px) a right-hand column for what the page already knows, such as
 * the other computed sentences of the view (see <PageAside>). The column exists only while something is in it, so a page with
 * nothing to add gives the lede the whole width. The title moves into the toolbar once it scrolls away.
 */
export function PageHeader({ title, children }: PageHeaderProps) {
  const [target, setTarget] = useState<HTMLElement | null>(null);
  return (
    <header className="grid gap-x-8 gap-y-3 xl:grid-cols-[minmax(0,1fr)_auto]">
      <div className="flex min-w-0 flex-col gap-1.5">
        <h1 className="text-large-title font-bold tracking-[-0.02em]">{title}</h1>
        <AsideTarget.Provider value={target}>{children}</AsideTarget.Provider>
      </div>
      <div ref={setTarget} className="empty:hidden xl:w-[26rem]" data-page-aside="" />
    </header>
  );
}

/** Content for the header's right-hand column (below the lede on a narrow screen). Renders nothing outside a <PageHeader>. */
export function PageAside({ children }: { children: React.ReactNode }) {
  const target = useContext(AsideTarget);
  return target ? createPortal(children, target) : null;
}
