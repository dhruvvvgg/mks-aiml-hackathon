'use client';

import { useId, useState } from 'react';
import { usePathname } from 'next/navigation';
import { ChevronDown, CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react';
import { Note } from '@/components/Note';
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
  /** true: the data notes start open and their height is reserved up front, so they do not push the page down when they load. */
  notesOpenByDefault?: boolean;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <span className="whitespace-nowrap">
      <span className="text-ink-2">{label} </span>
      <span className="font-medium tabular-nums text-ink">{value}</span>
    </span>
  );
}

/**
 * One compact line: active filters, months, series, rows, the reliability flag and, when there are any, a
 * "N data notes" button that opens the warnings. The notes are closed everywhere except Today. The section keeps
 * a minimum height (one line, or room for the open notes on Today) so nothing moves when the figures arrive.
 */
export function ContextBar({ filters, monthsCovered, seriesCount, rows, reliable, nonComparable = [], confidence, notesOpenByDefault = false }: ContextBarProps) {
  const active = FILTER_KEYS.filter((k) => filters[k]);
  const [open, setOpen] = useState(notesOpenByDefault);
  const notesId = useId();
  const n = nonComparable.length;
  return (
    <section
      aria-label="Context for this view"
      className={cn('border-b border-rule bg-surface px-4 py-1 text-label', notesOpenByDefault ? 'min-h-[8.25rem] max-sm:min-h-[11.5rem]' : 'min-h-10')}
    >
      <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-0.5">
        <span className="flex flex-wrap items-center gap-1">
          {active.length === 0 ? (
            <span className="text-ink-2">All data, no filters</span>
          ) : (
            active.map((k) => (
              <span key={k} className="rounded-control border border-rule bg-paper px-2 py-0.5">
                <span className="text-ink-2">{FILTER_LABELS[k]}: </span>
                <span className="font-medium text-ink">{filters[k]}</span>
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
        {n > 0 ? (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={notesId}
            onClick={() => setOpen((v) => !v)}
            className="relative inline-flex min-h-8 items-center gap-1 rounded-control px-1.5 text-scenario transition-colors duration-150 after:absolute after:inset-x-0 after:-inset-y-1 hover:bg-accent focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
          >
            <TriangleAlert className="size-4" aria-hidden />
            <span className="font-medium">{n === 1 ? '1 data note' : `${n} data notes`}</span>
            <ChevronDown className={cn('size-4 transition-transform duration-150', open && 'rotate-180')} aria-hidden />
          </button>
        ) : null}
      </div>
      {n > 0 && open ? (
        <ul id={notesId} data-disclosure-body className="mb-1 mt-1 flex flex-col gap-1">
          {nonComparable.map((w) => (
            <li key={w}>
              <Note tone="amber">{w}</Note>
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

/** The context bar fed by useSelection(): rendered once by the AppShell, so every page shows it. Notes start open on Today only. */
export function ContextBarConnected() {
  const sel = useSelection();
  const pathname = usePathname();
  const ready = sel.status === 'ready';
  const today = pathname === '/';
  return (
    <ContextBar
      key={today ? 'today' : 'page'}
      notesOpenByDefault={today}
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
