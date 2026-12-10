'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Search } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { config } from '@/config';
import { downloadCsv, toCsv, type CsvValue } from '@/lib/csv';
import { cn } from '@/lib/utils';

export interface ExColumn<T> {
  key: string;
  header: string;
  value: (row: T) => string | number | null | undefined;
  render?: (row: T) => React.ReactNode;
  numeric?: boolean;
}

interface ExceptionTableProps<T> {
  caption: string;
  columns: ExColumn<T>[];
  rows: T[];
  csvName: string;
  rowKey: (row: T, index: number) => string;
  /** Rows to mark as the series passed in the URL. */
  highlight?: (row: T) => boolean;
  /** Extra controls (selects) shown beside the text filter. */
  toolbar?: React.ReactNode;
  initialSort?: { key: string; dir: 'asc' | 'desc' };
  emptyTitle: string;
  emptyHint: string;
}

type Sort = { key: string; dir: 'asc' | 'desc' } | null;

function compare(a: string | number | null | undefined, b: string | number | null | undefined): number {
  if (a == null && b == null) return 0;
  if (a == null) return 1;
  if (b == null) return -1;
  if (typeof a === 'number' && typeof b === 'number') return a - b;
  return String(a).localeCompare(String(b), undefined, { numeric: true });
}

/** Sortable, text-filterable table that marks highlighted rows and downloads exactly the rows on screen. */
export function ExceptionTable<T>({ caption, columns, rows, csvName, rowKey, highlight, toolbar, initialSort, emptyTitle, emptyHint }: ExceptionTableProps<T>) {
  const [filter, setFilter] = useState('');
  const [sort, setSort] = useState<Sort>(initialSort ?? null);
  const [shown, setShown] = useState<number>(config.table.drillRows);
  /** Rows from this index on were added by the last "Show more rows" and fade in. */
  const [fresh, setFresh] = useState<number>(Number.POSITIVE_INFINITY);
  const firstMarked = useRef<HTMLTableRowElement | null>(null);

  const processed = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    let out = needle ? rows.filter((r) => columns.some((c) => String(c.value(r) ?? '').toLowerCase().includes(needle))) : rows;
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      if (col) {
        const sign = sort.dir === 'asc' ? 1 : -1;
        out = [...out].sort((a, b) => sign * compare(col.value(a), col.value(b)));
      }
    }
    // A marked series always sorts into view first on the first page.
    if (highlight) out = [...out.filter(highlight), ...out.filter((r) => !highlight(r))];
    return out;
  }, [rows, columns, filter, sort, highlight]);

  const marked = highlight ? processed.filter(highlight).length : 0;
  useEffect(() => {
    firstMarked.current?.scrollIntoView({ block: 'nearest' });
  }, [marked, rows]);

  const toggleSort = (key: string) => setSort((s) => (s?.key !== key ? { key, dir: 'asc' } : s.dir === 'asc' ? { key, dir: 'desc' } : null));
  const download = () =>
    downloadCsv(`${csvName}.csv`, toCsv(columns.map((c) => c.header), processed.map((r) => columns.map((c): CsvValue => c.value(r)))));

  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div className="flex min-w-0 flex-1 flex-wrap items-end gap-2">
          <label className="relative flex min-w-0 flex-1 items-center sm:max-w-xs">
            <span className="sr-only">Filter {caption}</span>
            <Search className="pointer-events-none absolute left-3 size-4 text-ink-3" aria-hidden />
            <input
              type="search"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                setShown(config.table.drillRows);
                setFresh(Number.POSITIVE_INFINITY);
              }}
              placeholder="Filter rows"
              className="interactive min-h-9 w-full rounded-control bg-fill-3 pl-8 pr-2 text-callout text-ink placeholder:text-ink-2 hover:bg-fill-2 focus:bg-control focus:outline-2 focus:outline-focus max-lg:min-h-11"
            />
          </label>
          {toolbar}
        </div>
        <Button variant="bordered" onClick={download} disabled={processed.length === 0}>
          <Download aria-hidden />
          Download CSV
        </Button>
      </div>
      {rows.length === 0 ? (
        <EmptyState title={emptyTitle} hint={emptyHint} />
      ) : (
        <>
          <div className="overflow-x-auto rounded-control">
            <table className="w-full border-collapse text-callout tabular-nums">
              <caption className="sr-only">{caption}</caption>
              <thead>
                <tr>
                  {columns.map((c) => {
                    const state = sort?.key === c.key ? sort.dir : null;
                    const Icon = state === 'asc' ? ArrowUp : state === 'desc' ? ArrowDown : ArrowUpDown;
                    return (
                      <th key={c.key} scope="col" aria-sort={state === 'asc' ? 'ascending' : state === 'desc' ? 'descending' : 'none'} className={cn('group/th border-b border-rule-strong p-0 text-footnote font-medium', c.numeric ? 'text-right' : 'text-left')}>
                        <button
                          type="button"
                          onClick={() => toggleSort(c.key)}
                          className={cn('flex min-h-10 w-full items-center gap-1 px-2 py-1 text-left leading-tight text-ink-2 interactive hover:bg-accent hover:text-ink focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus max-lg:min-h-11', state && 'text-ink', c.numeric && 'justify-end')}
                        >
                          {c.header}
                          <Icon className={cn('size-4 shrink-0 interactive', state ? 'text-ink opacity-100' : 'text-ink-3 opacity-0 group-hover/th:opacity-100 group-focus-within/th:opacity-100')} aria-hidden />
                        </button>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {processed.slice(0, shown).map((row, i) => {
                  const mark = highlight ? highlight(row) : false;
                  return (
                    <tr
                      key={rowKey(row, i)}
                      ref={mark && !firstMarked.current ? firstMarked : undefined}
                      data-highlight={mark ? 'true' : undefined}
                      aria-current={mark ? 'true' : undefined}
                      className={cn('border-b border-rule last:border-b-0 hover:bg-accent', mark && 'bg-[color-mix(in_srgb,var(--history)_10%,var(--surface))]', i >= fresh && 'row-in')}
                    >
                      {columns.map((c, ci) => (
                        <td key={c.key} className={cn('px-2 py-2 align-top', c.numeric && 'text-right')}>
                          {ci === 0 && mark ? <span className="mr-1 rounded-full bg-fill-3 px-2 py-0.5 text-footnote font-medium text-tint">Selected</span> : null}
                          {c.render ? c.render(row) : (c.value(row) ?? '-')}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {processed.length === 0 ? <EmptyState
              inline
              title="No rows match this search"
              hint="Shorten the text or reset the selects above"
              action={
                <Button variant="bordered" onClick={() => setFilter('')}>
                  Clear search
                </Button>
              }
            /> : null}
          <div className="flex flex-wrap items-center justify-between gap-2 text-callout text-ink-2" aria-live="polite">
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
                className="interactive -my-1 inline-flex min-h-10 items-center rounded-control px-2 text-callout font-medium text-tint hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
              >
                Show more rows
              </button>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}

/** A labelled native select for table filters; empty value means all. */
export function SelectFilter({ label, value, options, onChange }: { label: string; value: string; options: string[]; onChange: (v: string) => void }) {
  return (
    <label className="flex flex-col gap-0.5 text-footnote text-ink-2">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="min-h-10 max-w-52 rounded-control bg-control px-2 text-callout text-ink ring-1 ring-inset ring-rule-strong max-lg:min-h-11"
      >
        <option value="">All</option>
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    </label>
  );
}
