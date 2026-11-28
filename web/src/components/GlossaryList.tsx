'use client';

import { useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import { EmptyState } from '@/components/EmptyState';
import { GLOSSARY } from '@/lib/glossary';
import { cardSurface, cn } from '@/lib/utils';

/** The terms, A to Z, in two columns, with a search field above them. The card has no title of its own: the page is the glossary. */
export function GlossaryList() {
  const [q, setQ] = useState('');
  const terms = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return [...GLOSSARY]
      .sort((a, b) => a.term.localeCompare(b.term))
      .filter((e) => !needle || e.term.toLowerCase().includes(needle) || e.definition.toLowerCase().includes(needle));
  }, [q]);
  return (
    <div className={cn('flex min-w-0 flex-col gap-4 p-4', cardSurface)}>
      <label className="relative flex w-full items-center sm:max-w-xs">
        <span className="sr-only">Search the glossary</span>
        <Search className="pointer-events-none absolute left-3 size-4 text-ink-3" aria-hidden />
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search terms"
          className="interactive min-h-9 w-full rounded-pop-row bg-fill-2 pl-8 pr-2 text-callout text-ink placeholder:text-ink-2 hover:bg-fill-3 focus:bg-control focus:outline-2 focus:outline-focus max-lg:min-h-11"
        />
      </label>
      {terms.length === 0 ? (
        <EmptyState inline title="No term matches this search" hint="Try a shorter word." />
      ) : (
        <dl className="grid gap-x-8 gap-y-5 md:grid-cols-2">
          {terms.map((entry) => (
            <div key={entry.term} id={entry.term.toLowerCase().replace(/[^a-z0-9]+/g, '-')} className="min-w-0">
              <dt className="text-body font-semibold text-ink">{entry.term}</dt>
              <dd className="mt-0.5 max-w-prose text-callout text-ink-2">{entry.definition}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
