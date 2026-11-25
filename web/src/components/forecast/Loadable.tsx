'use client';

import { EmptyState } from '@/components/EmptyState';
import type { AsyncState } from '@/lib/data';

/** Renders children once data has loaded; says so when it has not. Never a blank panel. */
export function Loadable<T>({
  state,
  what,
  children,
}: {
  state: AsyncState<T>;
  what: string;
  children: (data: T) => React.ReactNode;
}) {
  if (state.loading) {
    return (
      <p role="status" className="min-h-[24rem] p-2 text-label text-ink-2">
        Loading {what}
      </p>
    );
  }
  if (state.error || !state.data) {
    return (
      <EmptyState
        title={`Could not load ${what}`}
        hint="Run the export step (make app) so the data files exist, then reload this page."
      />
    );
  }
  return <>{children(state.data)}</>;
}
