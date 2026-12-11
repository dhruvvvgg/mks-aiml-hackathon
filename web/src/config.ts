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
    /** A list with more options than this gets a search field; a shorter one is a plain menu. */
    searchMin: 8,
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
    /** Upcoming events listed before the rest open behind a disclosure; the same as topActions, so the two cards side by side hold the same number of rows. */
    eventsShown: 5,
    /** Largest flags listed on the anomaly page before the full ranking table, and the bars of the chart of effect by type beside it. */
    topFlags: 7,
  },

  /**
   * The chart standard, px. Every chart is one of these sizes (see <EChart size>): a hero timeline (one per page), a secondary
   * line / column / stacked column, a horizontal bar list (rows x barRow + barPad, between barMin and barMax, at most barsMax
   * bars: the rest go in "Other" or the table), or one small multiple. The height is the plot's: a legend row sits above it.
   */
  chart: {
    hero: 320,
    heroMobile: 260,
    secondary: 240,
    secondaryMobile: 220,
    multiple: 140,
    barRow: 32,
    barPad: 40,
    barMin: 160,
    barMax: 360,
    barsMax: 8,
    /** Horizontal bar lists: category labels wrap at this width, px, with this line height. */
    barLabelWidth: 190,
    barLabelLineHeight: 14,
    /** Most columns a column chart draws; a longer series is a line. */
    columnsMax: 24,
    /** Bars: share of the category band a bar fills, and the thinnest and thickest a bar gets, px. */
    barShare: 62,
    barMinWidth: 6,
    barMaxWidth: 22,
    /** Most line series drawn on one chart; more are small multiples or a pick-one (see <SmallMultiples>). */
    linesMax: 4,
    /** The mean drawn over a monthly line that is too noisy to read raw (the backorders line), in months. */
    meanMonths: 12,
  },

  /** Popover distance from its trigger, px; the room a popover keeps from the window edge; a tooltip's distance from its control. */
  layout: {
    popoverOffset: 4,
    /** Widths mirrored by --spacing-rail and --spacing-rail-icon in globals.css: a popover keeps clear of the sidebar nav. */
    sidebarWidth: 240,
    railWidth: 64,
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
   * scrolled titleScrollPx. The context (scope, months, series, rows, reliability, data notes) is written out to the right of the
   * filters when there are contextStripMinPx left beside them; with less it is one "i" button with a popover.
   */
  toolbar: {
    inlineFiltersMinPx: 850,
    contextStripMinPx: 430,
    titleScrollPx: 56,
    /** Mirrors --spacing-toolbar in globals.css: the section menu sticks right under it. */
    heightPx: 56,
  },

  /** The in-page section menu: the section counts as current while its top is in the upper part of the window (the bottom margin cuts the rest). */
  sectionNav: { bottomMarginPct: 60, minSections: 3 },

  /** Heatmap legend: the strengths drawn as steps (no gradient). */
  heat: {
    steps: [0, 0.25, 0.5, 0.75, 1],
    /** The macro heatmap: the indicator label column, the best-lag column and the narrowest a lag column gets before the map scrolls sideways, px. */
    labelPx: 200,
    bestPx: 80,
    cellMinPx: 44,
  },

  /** Hit areas in px, mirrored by the size-9 / size-11 utilities: an icon button is at least 36 px (44 on a phone), its glyph smaller. */
  hitArea: {
    desktop: 36,
    touch: 44,
  },
} as const;

export type AppConfig = typeof config;
