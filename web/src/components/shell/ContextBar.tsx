'use client';

import { useId, useState } from 'react';
import { usePathname } from 'next/navigation';
import { ChevronRight, CircleAlert, CircleCheck, TriangleAlert } from 'lucide-react';
import { Note } from '@/components/Note';
import { Collapse } from '@/components/ui/collapse';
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
  /** The figures are still loading: on a page whose notes start open, their height stays reserved until they arrive. */
  loading?: boolean;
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
 * The context line under the toolbar: the active filters, months, series and rows, the reliability flag and, when
 * there are any, a "N data notes" button. It scrolls away with the page (the toolbar above it is the sticky part).
 * The notes open under the line and animate their height. They start open on Today only, where their height is
 * reserved until the figures load so nothing moves.
 */
export function ContextBar({ filters, monthsCovered, seriesCount, rows, reliable, nonComparable = [], confidence, notesOpenByDefault = false, loading = false }: ContextBarProps) {
  const active = FILTER_KEYS.filter((k) => filters[k]);
  const [open, setOpen] = useState(notesOpenByDefault);
  const [touched, setTouched] = useState(false);
  const notesId = useId();
  const n = nonComparable.length;
  const reserve = notesOpenByDefault && loading && !touched;
  return (
    <div className="mx-auto w-full max-w-page px-4 pt-4 md:px-6">
      <section aria-label="Context for this view" className="text-footnote">
        <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-1">
          <span className="flex flex-wrap items-center gap-1.5">
            {active.length === 0 ? (
              <span className="text-ink-2">All data, no filters</span>
            ) : (
              active.map((k) => (
                <span key={k} className="rounded-full bg-fill-2 px-2.5 py-0.5">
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
              onClick={() => {
                setTouched(true);
                setOpen((v) => !v);
              }}
              className="interactive relative inline-flex min-h-8 items-center gap-1 rounded-control px-1.5 text-scenario after:absolute after:inset-x-0 after:-inset-y-1 hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
            >
              <ChevronRight className={cn('turn size-4', open && 'rotate-90')} aria-hidden />
              <TriangleAlert className="size-4" aria-hidden />
              <span className="font-medium">{n === 1 ? '1 data note' : `${n} data notes`}</span>
            </button>
          ) : null}
        </div>
      </section>
      {n > 0 || reserve ? (
        <Collapse open={open} id={notesId} className={cn(reserve && 'min-h-[6.5rem] max-sm:min-h-[9.5rem]')}>
          <ul className="flex flex-col gap-2 pt-2">
            {nonComparable.map((w) => (
              <li key={w}>
                <Note tone="amber">{w}</Note>
              </li>
            ))}
          </ul>
        </Collapse>
      ) : null}
    </div>
  );
}

/** Reads the active filters from the URL. Wrap in Suspense. */
export function ContextBarLive(props: Omit<ContextBarProps, 'filters'>) {
  const { filters } = useFilters();
  return <ContextBar filters={filters} {...props} />;
}

/** The context line fed by useSelection(): rendered once by the AppShell, so every page shows it. Notes start open on Today only. */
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
      loading={!ready}
    />
  );
}
