'use client';

import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Search } from 'lucide-react';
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
}

/** First column pinned on scroll: opaque background so the columns passing under it stay hidden. */
const stickyHead = 'sticky left-0 z-10 bg-paper shadow-[1px_0_0_var(--color-rule)]';
const stickyCell = 'sticky left-0 z-10 bg-surface shadow-[1px_0_0_var(--color-rule)] group-hover:bg-paper max-sm:max-w-40';

type SortState = { key: string; dir: 'asc' | 'desc' } | null;

function compare(a: string | number | null | undefined, b: string | number | null | undefined): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true });
}

/** Sortable, filterable table with a CSV download of the rows currently matching the filter. */
export function DataTable<T>({ caption, columns, rows, csvName = 'table', emptyTitle, emptyHint, rowKey }: DataTableProps<T>) {
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState<SortState>(null);
  const [shown, setShown] = useState<number>(config.table.pageSize);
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
    return <EmptyState title={emptyTitle ?? 'No rows to show'} hint={emptyHint ?? 'Broaden the filters: clear the SKU or customer first.'} />;
  }

  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="relative flex min-w-0 flex-1 items-center sm:max-w-xs">
          <span className="sr-only">Filter {caption}</span>
          <Search className="pointer-events-none absolute left-2 size-4 text-ink-2" aria-hidden />
          <input
            type="search"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setShown(config.table.pageSize);
            }}
            placeholder="Filter rows"
            className="min-h-10 w-full rounded-control border border-rule bg-surface pl-8 pr-2 text-label text-ink placeholder:text-ink-2 max-lg:min-h-11"
          />
        </label>
        <Button variant="outline" onClick={download}>
          <Download aria-hidden />
          Download CSV
        </Button>
      </div>
      <ScrollCue watch={`${processed.length}-${shown}`}>
        <table className="w-full border-collapse text-label tabular-nums">
          <caption className="sr-only">{caption}</caption>
          <thead className="bg-paper">
            <tr>
              {columns.map((c, ci) => {
                const state = sort?.key === c.key ? sort.dir : null;
                const Icon = state === 'asc' ? ArrowUp : state === 'desc' ? ArrowDown : ArrowUpDown;
                return (
                  <th
                    key={c.key}
                    scope="col"
                    aria-sort={state === 'asc' ? 'ascending' : state === 'desc' ? 'descending' : 'none'}
                    className={cn(
                      'border-b border-rule p-0 font-semibold',
                      c.numeric ? 'text-right' : 'text-left',
                      fit[ci] === 'prose' && 'min-w-56',
                      ci === 0 && stickyHead,
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(c.key)}
                      className={cn(
                        'flex min-h-10 w-full items-center gap-1 px-2 text-ink transition-colors duration-150 hover:bg-accent focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus max-lg:min-h-11',
                        c.numeric && 'justify-end',
                      )}
                    >
                      {c.header}
                      <Icon className={cn('size-3.5 shrink-0', state ? 'text-ink' : 'text-ink-3')} aria-hidden />
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {processed.slice(0, shown).map((row, i) => (
              <tr key={rowKey ? rowKey(row, i) : i} className="group border-b border-rule last:border-b-0 hover:bg-paper">
                {columns.map((c, ci) => (
                  <td
                    key={c.key}
                    className={cn(
                      'px-2 py-2 align-top',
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
        <EmptyState title="No rows match this filter" hint="Shorten the search text or clear it to see every row again." />
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 text-label text-ink-2" aria-live="polite">
        <span>
          Showing {Math.min(shown, processed.length).toLocaleString(config.format.locale)} of {processed.length.toLocaleString(config.format.locale)} rows
        </span>
        {shown < processed.length ? (
          <Button variant="ghost" onClick={() => setShown((n) => n + config.table.pageSize)}>
            Show more rows
          </Button>
        ) : null}
      </div>
    </div>
  );
}
