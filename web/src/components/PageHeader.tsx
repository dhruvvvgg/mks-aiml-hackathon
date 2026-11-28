'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { Hint } from '@/components/Hint';

/** Where the page's computed sentences say their figures come from: each <Insight> registers its list, the header shows one (i) for all of them. */
const SourcesRegistry = createContext<((key: string, sources: string[]) => void) | null>(null);

interface PageHeaderProps {
  title: string;
  /** Usually an <Insight />: the computed description (left); further sentences follow as paragraphs. Its sources open from one (i) beside the title. */
  children?: React.ReactNode;
}

/**
 * Page title (large title, bold) and the description under it, across the full width of the content: the lede, then the page's other
 * computed sentences as further paragraphs in the same text style (see <Insight>). Lines stop at 120 characters, which only matters
 * on a very wide screen. The title moves into the toolbar once it scrolls away.
 *
 * The sources of the sentences are not a disclosure under the text: one info button (the same <Hint> popover the cards
 * use) sits right of the title on every page, and lists them.
 */
export function PageHeader({ title, children }: PageHeaderProps) {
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
    <header className="flex flex-col gap-3 xl:gap-1.5">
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
      <div data-page-lede="" className="flex min-w-0 flex-col gap-1.5">
        <SourcesRegistry.Provider value={register}>
          {children}
        </SourcesRegistry.Provider>
      </div>
    </header>
  );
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
