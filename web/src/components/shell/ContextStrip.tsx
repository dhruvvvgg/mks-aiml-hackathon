'use client';

import { CircleAlert, CircleCheck, Info, TriangleAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Note } from '@/components/Note';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { FILTER_KEYS, FILTER_LABELS, isSet, valueLabel } from '@/lib/filters';
import { formatInt } from '@/lib/format';
import { useSelection } from '@/lib/useSelection';
import { cn } from '@/lib/utils';

/** What the toolbar says about the view, read once from the shared selection. */
function useContext() {
  const sel = useSelection();
  const ready = sel.status === 'ready';
  const active = FILTER_KEYS.filter((k) => isSet(sel.filters, k));
  return {
    scope: active.length === 0 ? 'All data, no filters' : active.map((k) => `${FILTER_LABELS[k]} ${valueLabel(sel.filters, k)}`).join(', '),
    scoped: active.length > 0,
    months: ready ? sel.monthsCovered : null,
    series: ready ? sel.seriesCount : null,
    rows: ready ? sel.rows : null,
    reliable: ready ? sel.reliable : null,
    confidence: ready ? sel.confidence : null,
    notes: ready ? sel.nonComparable : [],
  };
}

type Context = ReturnType<typeof useContext>;

/** The reliability flag: a symbol and a short phrase; the full sentence is the title. */
function Reliability({ reliable, short = false }: { reliable: boolean | null; short?: boolean }) {
  if (reliable === true) {
    return (
      <span className="inline-flex items-center gap-1 whitespace-nowrap text-good" title="Enough data for a firm reading">
        <CircleCheck className="size-4 shrink-0" aria-hidden />
        {short ? 'Firm reading' : 'Enough data for a firm reading'}
      </span>
    );
  }
  if (reliable === false) {
    return (
      <span className="inline-flex items-center gap-1 whitespace-nowrap font-semibold text-risk" title="Thin selection: read as indicative">
        <CircleAlert className="size-4 shrink-0" aria-hidden />
        {short ? 'Indicative only' : 'Thin selection: read as indicative'}
      </span>
    );
  }
  return <span className="whitespace-nowrap text-ink-2">{short ? 'Reliability pending' : 'Reliability shows when data is loaded'}</span>;
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <span className="whitespace-nowrap">
      <span className="text-ink-2">{label} </span>
      <span className="font-medium tabular-nums text-ink">{value}</span>
    </span>
  );
}

function NotesList({ notes }: { notes: string[] }) {
  return (
    <ul className="flex flex-col gap-1.5">
      {notes.map((w) => (
        <li key={w}>
          <Note tone="amber">{w}</Note>
        </li>
      ))}
    </ul>
  );
}

/** "N data notes": a button that opens the notes (warnings that an aggregate is not comparable) in a popover. */
function NotesButton({ notes }: { notes: string[] }) {
  const n = notes.length;
  if (n === 0) return null;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="interactive relative -mx-2 inline-flex min-h-9 items-center gap-1 whitespace-nowrap rounded-control px-2 text-scenario hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus aria-expanded:bg-fill-3 max-lg:min-h-11"
        >
          <TriangleAlert className="size-4 shrink-0" aria-hidden />
          <span className="font-medium">{n === 1 ? '1 data note' : `${n} data notes`}</span>
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-96 p-2">
        <p className="px-1.5 pb-1.5 pt-1 text-footnote font-semibold text-ink-2">Read these figures with care</p>
        <NotesList notes={notes} />
      </PopoverContent>
    </Popover>
  );
}

/**
 * The context of the view, in the toolbar's free space to the right of the filters: the scope ("All data, no filters" or the
 * active filters), the months, series and rows, the reliability flag and the "N data notes" button. Two short lines, so the
 * toolbar stays one row of 56 px. It is the same on every page and, being in the toolbar, stays in view while the page scrolls.
 */
export function ContextStripFull({ className }: { className?: string }) {
  const c = useContext();
  return (
    <div role="group" aria-label="Context for this view" className={cn('flex min-w-0 items-center justify-end gap-4 text-footnote', className)}>
      <div className="flex min-w-0 flex-col gap-0.5 leading-tight">
        <span className={cn('truncate', c.scoped ? 'font-medium text-ink' : 'text-ink-2')} title={c.scope}>
          {c.scope}
        </span>
        <span className="flex min-w-0 items-center gap-3 truncate">
          <span className="whitespace-nowrap tabular-nums text-ink">{c.months ?? '-'}</span>
          <Stat label="Series" value={formatInt(c.series)} />
          <Stat label="Rows" value={formatInt(c.rows)} />
        </span>
      </div>
      <div className="flex shrink-0 flex-col items-start gap-0.5 leading-tight">
        <Reliability reliable={c.reliable} short />
        {c.notes.length > 0 ? <NotesButton notes={c.notes} /> : c.confidence ? <Stat label="Backtest" value={c.confidence} /> : <span aria-hidden>&nbsp;</span>}
      </div>
    </div>
  );
}

/** The same context behind one "i" button, for a toolbar with no room to write it out. */
export function ContextStripCompact({ className }: { className?: string }) {
  const c = useContext();
  const flagged = c.notes.length > 0 || c.reliable === false;
  const Icon = flagged ? TriangleAlert : Info;
  const label = `Context for this view${c.notes.length > 0 ? `, ${c.notes.length === 1 ? '1 data note' : `${c.notes.length} data notes`}` : ''}${c.reliable === false ? ', thin selection' : ''}`;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="plain" size="icon" aria-label={label} className={cn('shrink-0', flagged && 'text-scenario', className)}>
          <Icon aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-2">
        <div className="flex flex-col gap-2 px-1.5 py-1 text-callout">
          <p className={cn(c.scoped ? 'font-medium text-ink' : 'text-ink-2')}>{c.scope}</p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 tabular-nums">
            <dt className="text-ink-2">Months</dt>
            <dd className="text-right font-medium">{c.months ?? '-'}</dd>
            <dt className="text-ink-2">Series</dt>
            <dd className="text-right font-medium">{formatInt(c.series)}</dd>
            <dt className="text-ink-2">Rows</dt>
            <dd className="text-right font-medium">{formatInt(c.rows)}</dd>
            {c.confidence ? (
              <>
                <dt className="text-ink-2">Backtest reliability</dt>
                <dd className="text-right font-medium">{c.confidence}</dd>
              </>
            ) : null}
          </dl>
          <Reliability reliable={c.reliable} />
          {c.notes.length > 0 ? <NotesList notes={c.notes} /> : null}
        </div>
      </PopoverContent>
    </Popover>
  );
}
