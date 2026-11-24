/**
 * Single typed config for layout constants and thresholds.
 * Numeric literals are allowed here and nowhere else under src/ (see scripts/check-no-numbers.mjs).
 * The reliability thresholds are defaults; when the export supplies thresholds from
 * outputs/review/plan_filter_context.parquet, the landing JSON value wins (see lib/reliability.ts).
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

  /** Data tables: rows shown before "show more", and rows added per click. */
  table: {
    pageSize: 25,
  },

  /** Popover distance from its trigger, px. */
  layout: {
    popoverOffset: 4,
  },

  /** Hit areas in px, mirrored by the min-h-10 / min-h-11 utilities. */
  hitArea: {
    desktop: 40,
    touch: 44,
  },
} as const;

export type AppConfig = typeof config;
