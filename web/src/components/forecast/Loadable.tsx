'use client';

import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { Reveal } from '@/components/Reveal';
import type { AsyncState } from '@/lib/data';

/** Renders children once data has loaded, cross-fading in from a placeholder of the same shape; says so when it has not loaded. Never a blank panel. */
export function Loadable<T>({
  state,
  what,
  shape = 'page',
  children,
}: {
  state: AsyncState<T>;
  what: string;
  shape?: 'page' | 'kpis' | 'chart' | 'table';
  children: (data: T) => React.ReactNode;
}) {
  if (!state.loading && (state.error || !state.data)) {
    return (
      <EmptyState
        title={`Could not load ${what}`}
        hint="Run the export step (make app) so the data files exist, then reload this page."
        kind="error"
      />
    );
  }
  return (
    <Reveal ready={!state.loading && Boolean(state.data)} placeholder={<LoadingState what={what} shape={shape} className="max-h-[24rem] overflow-hidden" />}>
      {state.data ? <div className="flex min-w-0 flex-col gap-6">{children(state.data)}</div> : null}
    </Reveal>
  );
}
