'use client';

import { useMemo, useState } from 'react';
import { ArrowUp, Download, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { ScrollCue } from '@/components/ScrollCue';
import { config } from '@/config';
import { downloadCsv, toCsv, type CsvValue } from '@/lib/csv';
import { cn } from '@/lib/utils';
import { formatChangeNote } from '@/lib/format';

/** Text cells are tidied for display (CSV export keeps the stored value). */
function displayCell(v: unknown) {
  if (v == null || v === '') return '-';
  return typeof v === 'string' ? formatChangeNote(v) : (v as React.ReactNode);
}

export interface Column<T> {
  key: string;
  header: string;
  /** Raw value for sorting, filtering and CSV. */
  value: (row: T) => string | number | null | undefined;
  /** Display text; defaults to the raw value. Use lib/format.ts here. */
  render?: (row: T) => React.ReactNode;
  /** Right-align numbers. */
  numeric?: boolean;
}

interface DataTableProps<T> {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  /** File name for the CSV download, without extension. */
  csvName?: string;
  /** Shown when there are no rows at all. */
  emptyTitle?: string;
  emptyHint?: string;
  rowKey?: (row: T, index: number) => string;
  /** Rows shown before "Show more rows"; defaults to config.table.pageSize. A short first page keeps a table inside a calm page; each click adds config.table.pageSize rows. */
  initialRows?: number;
}

/** First column pinned on scroll: opaque background so the columns passing under it stay hidden. */
const ground = 'bg-[var(--panel-bg,var(--surface))]';
/** The header row sticks to the top of the scroll box; its bottom hairline is a shadow because borders do not travel with a sticky cell. */
const headEdge = 'shadow-[inset_0_-1px_0_var(--color-rule-strong)]';
const stickyHead = `sticky left-0 top-0 z-30 ${ground} shadow-[1px_0_0_var(--color-rule),inset_0_-1px_0_var(--color-rule-strong)]`;
const stickyCell = `interactive sticky left-0 z-10 ${ground} shadow-[1px_0_0_var(--color-rule)] group-hover:bg-fill-4 max-sm:max-w-40`;

type SortState = { key: string; dir: 'asc' | 'desc' } | null;

function compare(a: string | number | null | undefined, b: string | number | null | undefined): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true });
}

/** Sortable, filterable table with a CSV download of the rows currently matching the filter. */
export function DataTable<T>({ caption, columns, rows, csvName = 'table', emptyTitle, emptyHint, rowKey, initialRows = config.table.pageSize }: DataTableProps<T>) {
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState<SortState>(null);
  const [shown, setShown] = useState<number>(initialRows);
  /** Rows from this index on were added by the last "Show more rows" and fade in. */
  const [fresh, setFresh] = useState<number>(Number.POSITIVE_INFINITY);
  /** Per column: prose gets a minimum width, short text never wraps. */
  const fit = useMemo(
    () =>
      columns.map((c) => {
        if (c.numeric) return 'nowrap' as const;
        const longest = rows.reduce((m, r) => Math.max(m, String(c.value(r) ?? '').length), 0);
        return longest > config.table.proseChars ? ('prose' as const) : longest <= config.table.nowrapChars ? ('nowrap' as const) : ('auto' as const);
      }),
    [columns, rows],
  );

  const processed = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    let out = needle
      ? rows.filter((r) => columns.some((c) => String(c.value(r) ?? '').toLowerCase().includes(needle)))
      : rows;
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col) {
        const sign = sort.dir === 'asc' ? 1 : -1;
        out = [...out].sort((a, b) => sign * compare(col.value(a), col.value(b)));
      }
    }
    return out;
  }, [rows, columns, filter, sort]);

  const toggleSort = (key: string) =>
    setSort((s) => (s?.key !== key ? { key, dir: 'asc' } : s.dir === 'asc' ? { key, dir: 'desc' } : null));

  const download = () =>
    downloadCsv(
      `${csvName}.csv`,
      toCsv(
        columns.map((c) => c.header),
        processed.map((r) => columns.map((c): CsvValue => c.value(r))),
      ),
    );

  if (rows.length === 0) {
    return <EmptyState title={emptyTitle ?? 'No rows to show for this selection'} hint={emptyHint ?? 'Clear the SKU or customer filter to see more'} />;
  }

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="relative flex min-w-0 flex-1 items-center sm:max-w-xs">
          <span className="sr-only">Filter {caption}</span>
          <Search className="pointer-events-none absolute left-2.5 size-4 text-ink-3" aria-hidden />
          <input
            type="search"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setShown(initialRows);
              setFresh(Number.POSITIVE_INFINITY);
            }}
            placeholder="Filter rows"
            className="interactive min-h-9 w-full rounded-pop-row bg-fill-2 pl-8 pr-2 text-callout text-ink placeholder:text-ink-2 hover:bg-fill-3 focus:bg-control focus:outline-2 focus:outline-focus max-lg:min-h-11"
          />
        </label>
        <Button variant="bordered" onClick={download}>
          <Download aria-hidden />
          Download CSV
        </Button>
      </div>
      <ScrollCue watch={`${processed.length}-${shown}`} scrollClassName="max-h-[min(36rem,75dvh)] overflow-y-auto">
        <table className="w-full border-collapse text-callout tabular-nums">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              {columns.map((c, ci) => {
                const state = sort?.key === c.key ? sort.dir : null;
                return (
                  <th
                    key={c.key}
                    scope="col"
                    aria-sort={state === 'asc' ? 'ascending' : state === 'desc' ? 'descending' : 'none'}
                    className={cn(
                      'group/th p-0 text-footnote font-medium',
                      c.numeric ? 'text-right' : 'text-left',
                      fit[ci] === 'prose' && 'min-w-56',
                      ci === 0 ? stickyHead : cn('sticky top-0 z-20', ground, headEdge),
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(c.key)}
                      className={cn(
                        'interactive flex min-h-10 w-full items-center gap-1 px-3 text-ink-2 hover:bg-fill-4 hover:text-ink focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus max-lg:min-h-11',
                        state && 'text-ink',
                        c.numeric && 'justify-end',
                      )}
                    >
                      {c.header}
                      <ArrowUp
                        className={cn('turn size-3.5 shrink-0', state ? 'text-ink opacity-100' : 'text-ink-3 opacity-0 group-hover/th:opacity-100 group-focus-within/th:opacity-100', state === 'desc' && 'rotate-180')}
                        aria-hidden
                      />
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {processed.slice(0, shown).map((row, i) => (
              <tr key={rowKey ? rowKey(row, i) : i} className={cn('interactive group border-b border-rule last:border-b-0 hover:bg-fill-4', i >= fresh && 'row-in')}>
                {columns.map((c, ci) => (
                  <td
                    key={c.key}
                    className={cn(
                      'px-3 py-2.5 align-top leading-[1.4]',
                      c.numeric && 'text-right',
                      fit[ci] === 'prose' && 'min-w-56',
                      fit[ci] === 'nowrap' && 'whitespace-nowrap',
                      ci === 0 && stickyCell,
                    )}
                  >
                    {c.render ? c.render(row) : displayCell(c.value(row))}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollCue>
      {processed.length === 0 ? (
        <EmptyState
          inline
          title="No rows match this search"
          action={
            <Button variant="bordered" onClick={() => setFilter('')}>
              Clear search
            </Button>
          }
        />
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 text-footnote text-ink-2" aria-live="polite">
        <span>
          Showing {Math.min(shown, processed.length).toLocaleString(config.format.locale)} of {processed.length.toLocaleString(config.format.locale)} rows
        </span>
        {shown < processed.length ? (
          <button
            type="button"
            onClick={() => {
              setFresh(shown);
              setShown((n) => n + config.table.pageSize);
            }}
            className="interactive -my-1 inline-flex min-h-9 items-center rounded-control px-2.5 text-callout font-medium text-tint hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
          >
            Show more rows
          </button>
        ) : null}
      </div>
    </div>
  );
}
