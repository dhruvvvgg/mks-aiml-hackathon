'use client';

import { TriangleAlert, CircleCheck, CircleAlert } from 'lucide-react';
import { FILTER_KEYS, FILTER_LABELS, useFilters, type FilterState } from '@/lib/filters';
import { useSelection } from '@/lib/useSelection';
import { formatInt } from '@/lib/format';
import { cn } from '@/lib/utils';

export interface ContextBarProps {
  /** Active filters; an empty object means no filter is set. */
  filters: FilterState;
  /** Months covered by the view, already formatted, e.g. "2019-01 to 2028-05". */
  monthsCovered?: string | null;
  seriesCount?: number | null;
  rows?: number | null;
  /** true: reliable; false: thin selection; null/undefined: not known yet. */
  reliable?: boolean | null;
  /** Plain-words warnings that an aggregate is not comparable (e.g. revenue across a price-rise year). */
  nonComparable?: string[];
  /** Worst backtest reliability of the active dimensions: "high" | "medium" | "low". */
  confidence?: string | null;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <span className="whitespace-nowrap">
      <span className="text-ink-2">{label} </span>
      <span className="font-semibold tabular-nums text-ink">{value}</span>
    </span>
  );
}

/** Active filters, months covered, series and rows behind the view, reliability flag and warnings. */
export function ContextBar({ filters, monthsCovered, seriesCount, rows, reliable, nonComparable = [], confidence }: ContextBarProps) {
  const active = FILTER_KEYS.filter((k) => filters[k]);
  return (
    <section aria-label="Context for this view" className="min-h-[5.25rem] border-b border-rule bg-surface px-4 py-2 text-label">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="flex flex-wrap items-center gap-1">
          {active.length === 0 ? (
            <span className="text-ink-2">All data, no filters</span>
          ) : (
            active.map((k) => (
              <span key={k} className="rounded-control border border-rule bg-paper px-2 py-0.5">
                <span className="text-ink-2">{FILTER_LABELS[k]}: </span>
                <span className="font-semibold text-ink">{filters[k]}</span>
              </span>
            ))
          )}
        </span>
        <Stat label="Months" value={monthsCovered ?? '-'} />
        <Stat label="Series" value={formatInt(seriesCount)} />
        <Stat label="Rows" value={formatInt(rows)} />
        {confidence ? <Stat label="Backtest reliability" value={confidence} /> : null}
        {reliable === true ? (
          <span className="inline-flex items-center gap-1 text-good">
            <CircleCheck className="size-4" aria-hidden />
            Enough data for a firm reading
          </span>
        ) : reliable === false ? (
          <span className="inline-flex items-center gap-1 font-semibold text-risk">
            <CircleAlert className="size-4" aria-hidden />
            Thin selection: read as indicative
          </span>
        ) : (
          <span className="text-ink-2">Reliability shows when data is loaded</span>
        )}
      </div>
      {nonComparable.length > 0 ? (
        <ul className={cn('mt-1 flex flex-col gap-0.5 text-scenario')}>
          {nonComparable.map((w) => (
            <li key={w} className="flex items-start gap-1">
              <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>{w}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

/** Reads the active filters from the URL. Wrap in Suspense. */
export function ContextBarLive(props: Omit<ContextBarProps, 'filters'>) {
  const { filters } = useFilters();
  return <ContextBar filters={filters} {...props} />;
}

/** The context bar fed by useSelection(): rendered once by the AppShell, so every page shows it. */
export function ContextBarConnected() {
  const sel = useSelection();
  const ready = sel.status === 'ready';
  return (
    <ContextBar
      filters={sel.filters}
      monthsCovered={ready ? sel.monthsCovered : null}
      seriesCount={ready ? sel.seriesCount : null}
      rows={ready ? sel.rows : null}
      reliable={ready ? sel.reliable : null}
      confidence={ready ? sel.confidence : null}
      nonComparable={ready ? sel.nonComparable : []}
    />
  );
}
