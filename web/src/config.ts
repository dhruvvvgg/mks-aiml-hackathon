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
    /** Rows of a drill-down or ranking table shown before "Show more rows". */
    drillRows: 8,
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
    /** Upcoming events listed before the rest open behind a disclosure. */
    eventsShown: 6,
    /** Largest flags listed on the anomaly page before the full ranking table. */
    topFlags: 5,
  },

  /** Timeline chart heights, px. */
  chart: {
    timelineHeightDesktop: 340,
    timelineHeightMobile: 300,
  },

  /** Popover distance from its trigger, px; the room a popover keeps from the window edge; a tooltip's distance from its control. */
  layout: {
    popoverOffset: 4,
    /** Most KPI tiles in one row. */
    kpiMax: 4,
    popoverEdge: 12,
    tooltipOffset: 8,
  },

  /** Tooltips: ms before one opens, and ms within which moving to the next control opens it at once. */
  tooltip: { delayMs: 300, skipMs: 200 },

  /** SF-style symbols: the stroke of a lucide icon beside regular text, and of a large empty-state icon. */
  icon: { stroke: 1.75, light: 1.5 },

  /** Motion in ms, mirroring --dur-base (200 ms) in globals.css (the CSS owns the animation; these only time a class or an unmount). */
  motion: {
    baseMs: 200,
    /** How long <html> carries theme-switching, so colours cross-fade once and pages never animate on load. */
    themeSwitchMs: 220,
  },

  /**
   * Top toolbar. The five filters stay as pop-up buttons while the room for them is at least inlineFiltersMinPx;
   * below that they fold into one "Filters" button with a popover. The page title joins the toolbar once the page has
   * scrolled titleScrollPx.
   */
  toolbar: {
    inlineFiltersMinPx: 750,
    titleScrollPx: 56,
  },

  /**
   * Masonry columns, by the Masonry's own width (px): one column on a phone, two from md and three from xl, measured
   * inside the shell (a 240 px sidebar and 24 px page margins), so md is about a 768 px window and xl a 1366 px one.
   * Cards keep the gap and never stretch to a column's height. gap is px between cards, across and down.
   */
  masonry: {
    presets: [
      { name: 'base', minWidth: 0, columns: 1, gap: 16 },
      { name: 'md', minWidth: 640, columns: 2, gap: 20 },
      { name: 'xl', minWidth: 1100, columns: 3, gap: 20 },
    ],
  },

  /** Heatmap legend: the strengths drawn as steps (no gradient). */
  heat: { steps: [0, 0.25, 0.5, 0.75, 1] },

  /** Hit areas in px, mirrored by the min-h-10 / min-h-11 utilities. */
  hitArea: {
    desktop: 40,
    touch: 44,
  },
} as const;

export type AppConfig = typeof config;
