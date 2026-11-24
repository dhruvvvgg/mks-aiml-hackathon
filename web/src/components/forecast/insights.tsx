'use client';

import { Insight } from '@/components/Insight';

/** The computed sentences of one or more views (shared <Insight>: hidden for a filtered or thin selection). */
export function Insights({ view }: { view: string | string[]; reliable?: boolean | null }) {
  const views = Array.isArray(view) ? view : [view];
  return (
    <>
      {views.map((v) => (
        <Insight key={v} view={v} />
      ))}
    </>
  );
}
