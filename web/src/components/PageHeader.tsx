'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { Hint } from '@/components/Hint';

/** The element the header's right-hand column lives in; <PageAside> portals into it. */
const AsideTarget = createContext<HTMLElement | null>(null);
/** Where the page's computed sentences say their figures come from: each <Insight> registers its list, the header shows one (i) for all of them. */
const SourcesRegistry = createContext<((key: string, sources: string[]) => void) | null>(null);

interface PageHeaderProps {
  title: string;
  /** Usually an <Insight />: the computed description (left); it may also fill the right column through <PageAside>. Its sources open from one (i) beside the title. */
  children?: React.ReactNode;
}

/**
 * Page title (large title, bold) and the description under it, across the full width of the content. Two columns from xl (1280 px):
 * the title above the lede (up to 90 characters a line) on the left, and on the right what the page already knows, such as the
 * other computed sentences of the view (see <PageAside>). The right column spans the whole header, from the top of the title to the
 * bottom of the lede (the grid has a title row and a text row that takes the rest; the aside spans both), so the two columns are
 * equal-height blocks: the aside's top is the title's top and its bottom is the lede block's bottom. The column exists only while something is in it, so a page with
 * nothing to add gives the lede the whole width. The title moves into the toolbar once it scrolls away.
 *
 * The sources of the sentences are not a disclosure under the text any more: one info button (the same <Hint> popover the cards
 * use) sits right of the title on every page, and lists them.
 */
export function PageHeader({ title, children }: PageHeaderProps) {
  const [target, setTarget] = useState<HTMLElement | null>(null);
  const [bySource, setBySource] = useState<Record<string, string[]>>({});
  const register = useCallback((key: string, sources: string[]) => {
    setBySource((p) => {
      const same = key in p ? p[key].join('\n') === sources.join('\n') : sources.length === 0;
      if (same) return p;
      const next = { ...p };
      if (sources.length === 0) delete next[key];
      else next[key] = sources;
      return next;
    });
  }, []);
  const sources = useMemo(() => [...new Set(Object.values(bySource).flat())], [bySource]);
  return (
    <header className="grid gap-x-8 gap-y-3 xl:grid-cols-[minmax(0,1fr)_auto] xl:grid-rows-[auto_1fr] xl:gap-y-1.5">
      <div className="flex min-w-0 items-center gap-2">
        <h1 className="min-w-0 text-large-title font-bold tracking-[-0.02em]">{title}</h1>
        {sources.length > 0 ? (
          <span data-page-sources="" className="shrink-0">
            <Hint label="sources" ariaLabel="Sources for this page">
              <p className="text-footnote font-semibold text-ink">Sources</p>
              <ul className="flex flex-col gap-1 text-footnote text-ink-2 break-words [overflow-wrap:anywhere]">
                {sources.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
            </Hint>
          </span>
        ) : null}
      </div>
      <div data-page-lede="" className="flex min-w-0 flex-col gap-1.5 xl:col-start-1">
        <SourcesRegistry.Provider value={register}>
          <AsideTarget.Provider value={target}>{children}</AsideTarget.Provider>
        </SourcesRegistry.Provider>
      </div>
      <div ref={setTarget} className="flex flex-col empty:hidden xl:col-start-2 xl:row-span-2 xl:row-start-1 xl:w-[28rem]" data-page-aside="" />
    </header>
  );
}

/** Content for the header's right-hand column (below the lede on a narrow screen). Renders nothing outside a <PageHeader>. */
export function PageAside({ children }: { children: React.ReactNode }) {
  const target = useContext(AsideTarget);
  return target ? createPortal(children, target) : null;
}

/** Tells the header where a view's sentences come from (the (i) beside the title lists them, once per page). Renders nothing; outside a <PageHeader> it does nothing. */
export function PageSources({ id, sources }: { id: string; sources: string[] }) {
  const register = useContext(SourcesRegistry);
  const key = sources.join('\n');
  useEffect(() => {
    if (!register) return;
    register(id, key ? key.split('\n') : []);
    return () => register(id, []);
  }, [register, id, key]);
  return null;
}
