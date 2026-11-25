import { config } from '@/config';

const { format: f } = config;
const MINUS = '−';

const intFmt = new Intl.NumberFormat(f.locale, { maximumFractionDigits: 0 });

function fixed(decimals: number) {
  return new Intl.NumberFormat(f.locale, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function isFiniteNumber(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

/** Thousands separators, no decimals: 58219 -> "58,219". */
export function formatInt(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return '-';
  const text = intFmt.format(Math.abs(value));
  return value < 0 && text !== intFmt.format(0) ? `${MINUS}${text}` : text;
}

/** Units with their label: formatUnits(1200) -> "1,200 units". */
export function formatUnits(value: number | null | undefined, unit = 'units'): string {
  const text = formatInt(value);
  return text === '-' ? text : `${text} ${unit}`;
}

/** USD with M/K/B suffix: 2480000 -> "$2.48M", 48200 -> "$48.2K". */
export function formatUsd(value: number | null | undefined): string {
  if (!isFiniteNumber(value)) return '-';
  const abs = Math.abs(value);
  let text: string;
  if (abs >= f.billion) text = `$${fixed(f.usdBigDecimals).format(abs / f.billion)}B`;
  else if (abs >= f.million) text = `$${fixed(f.usdBigDecimals).format(abs / f.million)}M`;
  else if (abs >= f.thousand) text = `$${fixed(f.usdSmallDecimals).format(abs / f.thousand)}K`;
  else text = `$${fixed(f.usdTinyDecimals).format(abs)}`;
  return value < 0 ? `${MINUS}${text}` : text;
}

/**
 * Percent to one decimal. `scale` says what the input is:
 * "ratio" (0.2757 -> "27.6%", the default) or "percent" (27.57 -> "27.6%").
 */
export function formatPct(
  value: number | null | undefined,
  scale: 'ratio' | 'percent' = 'ratio',
): string {
  if (!isFiniteNumber(value)) return '-';
  const pct = scale === 'ratio' ? value * f.percentScale : value;
  const body = fixed(f.pctDecimals).format(Math.abs(pct));
  const isZero = Number(body.replace(/,/g, '')) === 0;
  return pct < 0 && !isZero ? `${MINUS}${body}%` : `${body}%`;
}

/** Signed percent for changes and bias: "+3.2%" / "−1.4%". */
export function formatSignedPct(
  value: number | null | undefined,
  scale: 'ratio' | 'percent' = 'ratio',
): string {
  if (!isFiniteNumber(value)) return '-';
  const text = formatPct(value, scale);
  const isZero = Number(text.replace(/[^0-9.]/g, '')) === 0;
  return text.startsWith(MINUS) || isZero ? text : `+${text}`;
}

/** Month counts with the unit named: 19 -> "19 months", 1 -> "1 month". */
export function formatMonths(count: number | null | undefined): string {
  if (!isFiniteNumber(count)) return '-';
  return `${formatInt(count)} ${count === 1 ? 'month' : 'months'}`;
}

/** "2026-11" or "2026-11-01" -> "Nov 2026". Unparseable text is returned as is. */
export function formatMonthLabel(month: string | null | undefined): string {
  if (!month) return '-';
  const match = /^(\d{4})-(\d{2})/.exec(month);
  if (!match) return month;
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1));
  return new Intl.DateTimeFormat(f.locale, { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date);
}

/** "2019-01" to "2026-10" as one range string. */
export function formatMonthRange(from: string | null | undefined, to: string | null | undefined): string {
  if (!from || !to) return '-';
  return `${from} to ${to}`;
}

/**
 * Tidy a stored audit note for display: numbers written with a decimal point ("16300.0", "248248.0")
 * get thousands separators, "a -> b" reads "a to b", and an empty old value reads "blank".
 * Whole numbers without a decimal point (raw row ids) are left as stored.
 */
export function formatChangeNote(note: string | null | undefined): string {
  if (!note) return '';
  return note
    .replace(/(^|[^\d.])(-?\d+\.\d+)(?![\d.])/g, (_all, pre: string, num: string) =>
      `${pre}${Number(num).toLocaleString('en-US', { maximumFractionDigits: 2 })}`)
    .replace(/: -> /g, ': blank to ')
    .replace(/ -> /g, ' to ');
}
