import { config } from '@/config';

/**
 * "YYYY-MM" month arithmetic. No dates, no time zones.
 *   parseMonth("2026-11")        -> { year, month } with month 1 to 12
 *   monthIndex("2026-11")        -> months since year 0 (for differences)
 *   monthsBetween(a, b)          -> whole months from a to b (negative when b is earlier)
 *   addMonths(m, n)             -> the month n months after m
 *   monthRange(first, last)      -> every month from first to last inclusive
 */
const { monthsPerYear } = config.calendar;

export function parseMonth(month: string): { year: number; month: number } | null {
  const match = /^(\d{4})-(\d{2})/.exec(month);
  if (!match) return null;
  return { year: Number(match[1]), month: Number(match[2]) };
}

export function monthIndex(month: string): number {
  const p = parseMonth(month);
  return p ? p.year * monthsPerYear + (p.month - 1) : Number.NaN;
}

export function monthsBetween(from: string, to: string): number {
  return monthIndex(to) - monthIndex(from);
}

export function addMonths(month: string, count: number): string {
  const index = monthIndex(month) + count;
  const year = Math.floor(index / monthsPerYear);
  const m = (index % monthsPerYear) + 1;
  return `${String(year).padStart(config.calendar.yearDigits, '0')}-${String(m).padStart(2, '0')}`;
}

export function monthRange(first: string, last: string): string[] {
  const span = monthsBetween(first, last);
  if (!Number.isFinite(span) || span < 0) return [];
  return Array.from({ length: span + 1 }, (_, i) => addMonths(first, i));
}

/** The calendar year of a month string, as text. */
export function yearOf(month: string): string {
  return month.split('-')[0] ?? month;
}
