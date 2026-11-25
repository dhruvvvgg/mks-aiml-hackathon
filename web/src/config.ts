/**
 * Single typed config for layout constants and thresholds.
 * Numeric literals are allowed here and nowhere else under src/ (see scripts/check-no-numbers.mjs).
 * The reliability thresholds are defaults; when the export supplies thresholds from
 * outputs/review/plan_filter_context.parquet, the manifest value wins (see lib/reliability.ts).
 */

export const config = {
  /** Folder under /public that the export step writes to. */
  dataBase: '/data',

  /** Thin-selection thresholds for the reliability flag (defaults, logged as a decision). */
  reliability: {
    minSeries: 3,
    minRows: 36,
    minMonths: 24,
  },

  /** Number formatting constants (format.ts holds no numeric literals of its own). */
  format: {
    thousand: 1_000,
    million: 1_000_000,
    billion: 1_000_000_000,
    percentScale: 100,
    pctDecimals: 1,
    usdBigDecimals: 2,
    usdSmallDecimals: 1,
    usdTinyDecimals: 0,
    locale: 'en-US',
  },

  /** Filter comboboxes: how many options are rendered at once (the search narrows the rest). */
  combobox: {
    maxVisible: 60,
  },

  /** Loading placeholders: how many figure tiles and table rows they draw. */
  skeleton: { tiles: 4, rows: 5 },

  /** Data tables: rows shown before "show more", and rows added per click. */
  table: {
    pageSize: 25,
    /** A text column whose longest cell is over this many characters gets a minimum width (prose). */
    proseChars: 48,
    /** A text column whose longest cell is at most this many characters never wraps (dates, codes, names). */
    nowrapChars: 20,
    /** Scroll distance, px, under which a table counts as scrolled all the way to the right. */
    scrollSlackPx: 2,
  },

  /** Calendar arithmetic for "YYYY-MM" month strings. */
  calendar: {
    monthsPerYear: 12,
    yearDigits: 4,
  },

  /** Windows used by the Today page (the same 12-month windows the export uses for its change figures). */
  windows: {
    mixMonths: 12,
    topActions: 5,
  },

  /** Timeline chart heights, px. */
  chart: {
    timelineHeightDesktop: 340,
    timelineHeightMobile: 300,
  },

  /** Popover distance from its trigger, px. */
  layout: {
    popoverOffset: 4,
  },

  /** Motion in ms, mirroring --dur-base in globals.css (the CSS owns the animation; these only time a class or an unmount). */
  motion: {
    baseMs: 180,
    /** How long <html> carries theme-switching, so colours cross-fade once and pages never animate on load. */
    themeSwitchMs: 200,
  },

  /** Hit areas in px, mirrored by the min-h-10 / min-h-11 utilities. */
  hitArea: {
    desktop: 40,
    touch: 44,
  },
} as const;

export type AppConfig = typeof config;
