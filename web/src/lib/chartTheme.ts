/**
 * ECharts theme and helpers from web/DESIGN.md. Colours and sizes live here; this file is exempt
 * from the no-numbers check. The forecast start month is never typed in: callers pass the value
 * they got from the data manifest/landing JSON (see lib/data.ts, useForecastStart).
 */

import { formatMonthLabel } from './format';

export type ThemeName = 'light' | 'dark';

/** The two themes' colours. src/app/globals.css declares the same values as CSS variables (a test keeps them equal). */
export const palettes = {
  light: {
    paper: '#F5F5F7',
    surface: '#FFFFFF',
    raised: '#FFFFFF',
    accent: '#EFEFF2',
    ink: '#1D1D1F',
    ink2: '#68686D',
    ink3: '#8E8E93',
    ink4: '#C7C7CC',
    rule: '#E3E3E8',
    ruleStrong: '#D2D2D7',
    history: '#004788',
    onHistory: '#FFFFFF',
    shipments: '#6691B8',
    forecast: '#3F7A12',
    band: 'rgba(63, 122, 18, 0.09)',
    /** Legend swatch for the band (the band itself is too faint to read as a swatch). */
    bandSwatch: 'rgba(63, 122, 18, 0.4)',
    hatch: 'rgba(63, 122, 18, 0.15)',
    scenario: '#A04A00',
    risk: '#D70015',
    good: '#1A7F37',
    focus: '#0071E3',
    scrim: 'rgba(0, 0, 0, 0.4)',
    shadowA: 'rgba(0, 0, 0, 0.07)',
    shadowB: 'rgba(0, 0, 0, 0.1)',
  },
  dark: {
    paper: '#000000',
    surface: '#1C1C1E',
    raised: '#2C2C2E',
    accent: '#2C2C2E',
    ink: '#F5F5F7',
    ink2: '#98989F',
    ink3: '#636366',
    ink4: '#48484A',
    rule: '#38383A',
    ruleStrong: '#48484A',
    history: '#5E9EDC',
    onHistory: '#000000',
    shipments: '#4879A8',
    forecast: '#8CC63F',
    band: 'rgba(140, 198, 63, 0.14)',
    bandSwatch: 'rgba(140, 198, 63, 0.4)',
    hatch: 'rgba(140, 198, 63, 0.22)',
    scenario: '#FF9F0A',
    risk: '#FF453A',
    good: '#30D158',
    focus: '#409CFF',
    scrim: 'rgba(0, 0, 0, 0.6)',
    shadowA: 'rgba(0, 0, 0, 0.4)',
    shadowB: 'rgba(0, 0, 0, 0.5)',
  },
} as const;

export type ColorKey = keyof (typeof palettes)['light'];

/** Fixed family palette per theme, ordered by family code; each at least 3:1 on that theme's surface. */
export const familyPalettes: Record<ThemeName, Record<string, string>> = {
  light: { BSS: '#004788', CSS: '#BF6A00', ELA: '#1E8449', HYD: '#707070', PMP: '#C2185B', PTC: '#00829B', THM: '#857000' },
  dark: { BSS: '#5E9EDC', CSS: '#F5A020', ELA: '#4CC27A', HYD: '#A8A8A8', PMP: '#F2689F', PTC: '#3FD0D0', THM: '#D8D040' },
};

/** Colours for the flagged-point types on the history pages, per theme. */
export const typePalettes: Record<ThemeName, readonly string[]> = {
  light: ['#B84F00', '#5B7F00', '#B85C00', '#B03A55', '#2A7D90', '#8A5A00', '#882255', '#2E7D6E', '#6A6A6A', '#117733', '#B5498A', '#1F78B4'],
  dark: ['#F08A4B', '#A6CF4A', '#E8A04A', '#EE7C94', '#4DC3D8', '#C9B458', '#D96BA0', '#5CC0A8', '#C0C0C0', '#5CC27A', '#E58AC0', '#6FB5E8'],
};

/** CSS variable name for a palette key: ink2 becomes --ink-2, onHistory becomes --on-history. */
const cssName = (key: string) => `--${key.replace(/([A-Z]|\d+)/g, (m) => `-${m.toLowerCase()}`)}`;

/**
 * Colours as CSS variable references. Use them in DOM styles directly; in chart options they stay as written and
 * EChart swaps them for the active theme's value (resolveTokens), so an option never goes stale on a theme change.
 */
export const colors = Object.fromEntries((Object.keys(palettes.light) as ColorKey[]).map((k) => [k, `var(${cssName(k)})`])) as Record<ColorKey, string>;

/** Family colours as CSS variable references, ordered by family code. */
export const familyColors: Record<string, string> = Object.fromEntries(Object.keys(familyPalettes.light).map((f) => [f, `var(--fam-${f.toLowerCase()})`]));

/** The family hues in an order that keeps neighbours apart: for charts that need one distinct line per series (a legend to match by eye), not a family code. */
export const lineHues: readonly string[] = ['BSS', 'CSS', 'ELA', 'PMP', 'PTC', 'THM', 'HYD'].map((f) => familyColors[f]);

/** Flagged-point type colours as CSS variable references. */
export const typeColors: readonly string[] = typePalettes.light.map((_, i) => `var(--type-${i})`);

/** Every variable's concrete value in a theme, by CSS name. */
function tokenTable(theme: ThemeName): Record<string, string> {
  const t: Record<string, string> = {};
  (Object.keys(palettes[theme]) as ColorKey[]).forEach((k) => {
    t[cssName(k)] = palettes[theme][k];
  });
  Object.entries(familyPalettes[theme]).forEach(([f, v]) => {
    t[`--fam-${f.toLowerCase()}`] = v;
  });
  typePalettes[theme].forEach((v, i) => {
    t[`--type-${i}`] = v;
  });
  return t;
}
const tables: Record<ThemeName, Record<string, string>> = { light: tokenTable('light'), dark: tokenTable('dark') };

/** A colour written as a variable reference, as a concrete colour in the theme; other strings pass through. */
export function resolveColor(color: string, theme: ThemeName): string {
  return color.replace(/var\((--[a-z0-9-]+)\)/g, (whole, name: string) => tables[theme][name] ?? whole);
}

/** Stands in for the hatch fill in an option; resolveTokens swaps it for the theme's canvas pattern. */
export const HATCH_FILL = 'var(--hatch-pattern)';

/**
 * Copy of a chart option with every variable reference replaced by the theme's concrete colour (canvas cannot read
 * CSS variables). Only plain objects and arrays are walked; anything else, such as a canvas pattern, passes through.
 */
export function resolveTokens<T>(node: T, theme: ThemeName): T {
  if (typeof node === 'string') {
    if (node === HATCH_FILL) return (hatchPattern(theme) ?? palettes[theme].band) as unknown as T;
    return (node.includes('var(--') ? resolveColor(node, theme) : node) as unknown as T;
  }
  if (Array.isArray(node)) {
    let changed = false;
    const out = node.map((v) => {
      const r = resolveTokens(v, theme);
      if (r !== v) changed = true;
      return r;
    });
    return (changed ? out : node) as unknown as T;
  }
  if (node && typeof node === 'object' && Object.getPrototypeOf(node) === Object.prototype) {
    let changed = false;
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(node)) {
      const r = resolveTokens(v, theme);
      if (r !== v) changed = true;
      out[k] = r;
    }
    return (changed ? out : node) as T;
  }
  return node;
}

/** Two-stop sequential scale for the heatmap: surface to history, in the theme. */
export const sequentialScale = (theme: ThemeName) => [palettes[theme].surface, palettes[theme].history] as const;
/** Diverging scale for bias: risk to surface to history, in the theme. */
export const divergingScale = (theme: ThemeName) => [palettes[theme].risk, palettes[theme].surface, palettes[theme].history] as const;

export const chartSizes = {
  /** Caption 1 (11.5 px): axis labels and legends read in secondaryLabel. */
  axisLabel: 11.5,
  legend: 11.5,
  tooltip: 13,
  tooltipRadius: 12,
  /** Gridlines are the separator colour at this alpha. */
  gridAlpha: 0.7,
  lineWidth: 2,
  hatchTile: 8,
} as const;

/** Grid for combined charts: room on top for a legend that may wrap on narrow screens. */
export const timelineGrid = { top: 64, left: 8, right: 16, bottom: 8, containLabel: true } as const;
export const timelineGridWithAxis = { ...timelineGrid, right: 8 } as const;

/** Line dash patterns beyond solid/dashed/dotted, for series that share a hue family. */
export const dashStyles = { dashDot: [10, 4, 2, 4] } as const;

/** Responsive adaptation of any chart option (applied by EChart from the measured size). */
export const adapt = {
  /** Under this width, px, a chart counts as narrow (a phone). */
  narrowBelow: 560,
  /** Legend item estimate: marker plus text gap, px, and px per character; the gap between items; one row's height. */
  legendMarker: 26,
  legendChar: 6.6,
  legendGap: 12,
  legendRow: 24,
  legendPad: 10,
  /** Room kept right of the plot on narrow charts so the last axis label is not clipped. */
  narrowRight: 24,
  /** Share of a narrow chart that horizontal-bar category labels may take; labels wrap inside it (two lines, three at most) before anything is cut. */
  labelShare: 0.4,
  /** Wrapped label lines: px per line, the most lines a row is sized for, and px of padding around them. */
  labelLine: 15,
  labelLines: 3,
  labelRowPad: 5,
  /** Room kept right of the plot on a month axis so the last label (centred on the final tick) is not clipped. */
  edgeLabel: 20,
  /** Room left of the plot for the value axis labels, px: used to estimate how wide the hatched forecast field is. */
  leftAxis: 48,
  /** Padding of the seam label inside the hatched field, left and right, px. */
  seamPad: 10,
  /** Share of the chart width the x-axis category labels share, and the narrowest a label may be cut to, px. Labels are cut with an ellipsis and never rotated. */
  labelSlotShare: 0.78,
  labelMin: 36,
  /** Month axes: more months than this counts as a long range (years only); a short range labels every `monthTickEvery`th month. */
  longRangeMonths: 36,
  monthTickEvery: 6,
  /**
   * Line ends are not labelled in a right-hand gutter: every chart keeps a compact legend row above the plot, so the plot
   * runs the full width of the card. (0 turns the direct labels off; the code for them stays for a chart that wants a gutter.)
   */
  directLabelMax: 0,
  /** Grid top, px, once the legend is gone: room for the seam label and the end labels. */
  directTop: 28,
  /** Gap, px, between the legend row and the plot. */
  legendToPlot: 6,
  /** Gap above or below the point an end label belongs to, px. */
  endLabelGap: 6,
  /** Height each category of a horizontal bar chart needs per bar, px, and the room for axis and padding. */
  categoryRow: 20,
  plotPad: 56,
} as const;

const SEAM_LABEL = 'Forecast starts';

type Loose = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const asList = (v: unknown): Loose[] => (Array.isArray(v) ? (v as Loose[]) : v && typeof v === 'object' ? [v as Loose] : []);

function legendNames(legend: Loose, series: Loose[]): string[] {
  if (Array.isArray(legend.data)) return legend.data.map((d: unknown) => (typeof d === 'string' ? d : String((d as Loose)?.name ?? '')));
  return series.map((s) => String(s.name ?? '')).filter(Boolean);
}

/** Rows a wrapping legend needs: items are packed left to right and wrap when the next one does not fit. */
function legendRowCount(names: string[], width: number): number {
  const room = Math.max(width - adapt.legendGap, 1);
  let rows = 1;
  let used = 0;
  names.forEach((n) => {
    const w = adapt.legendMarker + n.length * adapt.legendChar;
    if (used > 0 && used + w > room) {
      rows += 1;
      used = 0;
    }
    used += w + adapt.legendGap;
  });
  return rows;
}

const MONTH_NAME = /^\d{4}-\d{2}$/;

/** True when every category is a "YYYY-MM" month. */
export const isMonthAxis = (names: string[]) => names.length > 0 && names.every((n) => MONTH_NAME.test(n));

/**
 * The one x-axis label format for month charts. A short range labels every sixth month as "Jan 2027"; a long range
 * (more than three years) shows the year at each January. Never rotated.
 */
export function monthAxisLabel(months: string[]) {
  const long = months.length > adapt.longRangeMonths;
  return {
    interval: 0,
    hideOverlap: true,
    rotate: 0,
    formatter: (value: string, index: number) => (long ? (value.endsWith('-01') ? value.slice(0, 4) : '') : index % adapt.monthTickEvery === 0 ? formatMonthLabel(value) : ''),
  };
}

const lastFilled = (data: unknown): number => {
  if (!Array.isArray(data)) return -1;
  for (let i = data.length - 1; i >= 0; i -= 1) {
    const v = data[i];
    const raw = v && typeof v === 'object' && !Array.isArray(v) ? (v as Loose).value : v;
    if (raw !== null && raw !== undefined && !(typeof raw === 'number' && Number.isNaN(raw))) return i;
  }
  return -1;
};

/** Colour a series draws with, as written in the option (a variable reference or a colour). */
const seriesColor = (s: Loose): string => s.lineStyle?.color ?? s.itemStyle?.color ?? colors.ink2;

/** A drawn band: a stacked area with a visible fill (the invisible base below it has none). */
const isBand = (s: Loose) => s.stack !== undefined && s.areaStyle?.color !== undefined;

/**
 * Labels each line at its end, for a chart with a few line series; the caller drops the legend. Lines that stop before
 * the right edge (history) are labelled up and to the left of their last point; lines that reach it are labelled in the
 * right margin, pushed apart vertically where they would touch. Phones keep the legend (no room for a margin). Returns null when the chart does not qualify.
 */
function directLabels(series: Loose[], names: string[]): { series: Loose[]; margin: number } | null {
  if (names.length === 0 || names.length > adapt.directLabelMax) return null;
  const named = series.filter((s) => names.includes(String(s.name ?? '')));
  if (named.length === 0 || !named.every((s) => s.type === 'line')) return null;
  const length = series.reduce((m, s) => Math.max(m, Array.isArray(s.data) ? s.data.length : 0), 0);
  let margin = 0;
  const mapped = series.map((s) => {
    if (!names.includes(String(s.name ?? ''))) return s;
    const band = isBand(s);
    const early = !band && lastFilled(s.data) < length - 1;
    const text = String(s.name);
    if (!early) margin = Math.max(margin, text.length * adapt.legendChar + adapt.endLabelGap * 2);
    return {
      ...s,
      endLabel: {
        show: true,
        formatter: () => text,
        color: band ? colors.ink2 : seriesColor(s),
        fontSize: chartSizes.axisLabel,
        fontFamily,
        // history stops inside the plot: label it above-left of its last point; a line that reaches the edge is labelled in the right margin
        align: early ? 'right' : 'left',
        verticalAlign: early ? 'bottom' : 'middle',
        distance: 0,
        offset: early ? [0, -adapt.endLabelGap] : [adapt.endLabelGap, 0],
      },
      // labels in the margin keep their own height order: any that would touch are pushed apart vertically
      labelLayout: early ? { hideOverlap: true } : { moveOverlap: 'shiftY' },
    };
  });
  return { series: mapped, margin: Math.ceil(margin) };
}

/**
 * Makes an option readable at the measured size, in one place for every chart:
 *  - a month axis gets the shared month format; other category labels are cut to their slot with an ellipsis (full text
 *    in a tooltip) and never rotated;
 *  - three lines or fewer are labelled at their ends and lose the legend; more keep a wrapping legend (never paged)
 *    with room reserved above the grid;
 *  - room for the last label, truncated category labels on horizontal bars, and extra height where a legend or a long
 *    list of bars would not fit. Returns the option and the extra px of height.
 */
export function adaptOption<T extends object>(option: T, width: number, height = 0): { option: T; extra: number } {
  if (!width) return { option, extra: 0 };
  const o = { ...(option as Loose) };
  const narrow = width < adapt.narrowBelow;
  let series = asList(o.series);
  const seriesIsList = Array.isArray(o.series);
  const setSeries = (list: Loose[]) => {
    series = list;
    o.series = seriesIsList ? list : list[0];
  };
  let extra = 0;

  function fixLegend(l: Loose): Loose {
    if (l.show === false) return l;
    const { type: _type, ...rest } = l;
    void _type;
    return { ...rest, left: rest.left ?? 0, ...(rest.width === undefined ? { right: rest.right ?? 0 } : {}), top: rest.top ?? 0 };
  }
  const legends = asList(o.legend).filter((l) => l.show !== false);
  let legendNeed = 0;
  let direct = false;
  let directMargin = 0;
  if (legends.length === 1 && legendNames(legends[0], series).length === 1 && series.length === 1 && series[0].type === 'bar') {
    // one bar series: the title already says what the bars are
    o.legend = Array.isArray(o.legend) ? (o.legend as Loose[]).map((l) => ({ ...l, show: false })) : { ...(o.legend as Loose), show: false };
    legends.length = 0;
  }
  if (legends.length === 1 && !narrow) {
    const labelled = directLabels(series, legendNames(legends[0], series));
    if (labelled) {
      direct = true;
      directMargin = labelled.margin;
      setSeries(labelled.series);
      o.legend = Array.isArray(o.legend) ? (o.legend as Loose[]).map((l) => ({ ...l, show: false })) : { ...(o.legend as Loose), show: false };
    }
  }
  if (!direct && legends.length) {
    o.legend = Array.isArray(o.legend) ? (o.legend as Loose[]).map(fixLegend) : fixLegend(o.legend as Loose);
    legendNeed = legendRowCount(legendNames(legends[0], series), width) * adapt.legendRow + adapt.legendPad;
  }

  const grids = asList(o.grid);
  if (grids.length <= 1) {
    const g = { ...(grids[0] ?? {}) };
    const original = typeof g.top === 'number' ? g.top : baseGrid.top;
    if (direct) {
      if (original > adapt.directTop) g.top = adapt.directTop;
    } else if (legendNeed > 0) {
      // the plot starts right under the legend rows: a taller grid top than that is empty space, a shorter one grows the chart
      g.top = legendNeed + adapt.legendToPlot;
      if (g.top > original) extra += g.top - original;
    }
    if (narrow) g.right = Math.max(typeof g.right === 'number' ? g.right : 0, adapt.narrowRight);
    if (asList(o.xAxis).some((ax) => ax.type === 'category' && Array.isArray(ax.data) && isMonthAxis(ax.data.map((d: unknown) => String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d))))) {
      g.right = Math.max(typeof g.right === 'number' ? g.right : 0, adapt.edgeLabel);
    }
    if (direct) g.right = Math.max(typeof g.right === 'number' ? g.right : 0, directMargin);
    g.containLabel = true;
    o.grid = g;
  }

  /*
   * "Forecast starts" must sit inside the hatched field: two short lines when the chart is narrow, and dropped (the line and
   * the hatch stay) when the field is too narrow to hold even that.
   */
  {
    const monthsOn = asList(o.xAxis).find((ax) => ax.type === 'category' && Array.isArray(ax.data))?.data as unknown[] | undefined;
    const rightRoom = typeof (o.grid as Loose | undefined)?.right === 'number' ? ((o.grid as Loose).right as number) : 0;
    const fit = (s: Loose): Loose => {
      if (s?.markArea?.label?.formatter !== SEAM_LABEL || !monthsOn?.length) return s;
      const start = s.markArea.data?.[0]?.[0]?.xAxis;
      const at = monthsOn.findIndex((d) => String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d) === start);
      const text = narrow ? SEAM_LABEL.replace(' ', '\n') : SEAM_LABEL;
      if (at < 0) return s;
      const field = ((monthsOn.length - 1 - at) / Math.max(monthsOn.length - 1, 1)) * (width - adapt.leftAxis - rightRoom);
      const need = Math.max(...text.split('\n').map((l) => l.length)) * adapt.legendChar + adapt.seamPad;
      return { ...s, markArea: { ...s.markArea, label: { ...s.markArea.label, show: field >= need, formatter: text } } };
    };
    if (series.length) setSeries(series.map(fit));
  }

  const fixX = (ax: Loose): Loose => {
    if (ax.type === 'value') return { ...ax, axisLabel: { ...(ax.axisLabel ?? {}), hideOverlap: true } };
    if (ax.type !== 'category') return ax;
    const names: string[] = Array.isArray(ax.data) ? ax.data.map((d: unknown) => String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d)) : [];
    if (isMonthAxis(names)) return { ...ax, axisLabel: { ...(ax.axisLabel ?? {}), ...monthAxisLabel(names) } };
    const label = { ...(ax.axisLabel ?? {}), hideOverlap: true, rotate: 0 };
    if (names.length > 1 && label.formatter === undefined) {
      label.width = Math.max(adapt.labelMin, Math.floor((width * adapt.labelSlotShare) / names.length));
      label.overflow = 'break'; // wrap at spaces inside the slot; the full text is also in the tooltip
      label.interval = 0;
      label.hideOverlap = false; // each label already fits its own slot
    }
    return { ...ax, axisLabel: label, triggerEvent: true, tooltip: { show: true, ...(ax.tooltip ?? {}) } };
  };
  if (o.xAxis) o.xAxis = Array.isArray(o.xAxis) ? (o.xAxis as Loose[]).map(fixX) : fixX(o.xAxis as Loose);

  const fixY = (ax: Loose): Loose => {
    if (ax.type !== 'category') return ax;
    const label = { ...(ax.axisLabel ?? {}) };
    if (narrow) {
      const cap = Math.floor(width * adapt.labelShare);
      label.width = typeof label.width === 'number' ? Math.min(label.width, cap) : cap;
      label.interval = 0;
    }
    if (typeof label.width === 'number' && (label.overflow === undefined || label.overflow === 'truncate')) label.overflow = 'break';
    return { ...ax, axisLabel: label, triggerEvent: true, tooltip: { show: true, ...(ax.tooltip ?? {}) } };
  };
  if (o.yAxis) o.yAxis = Array.isArray(o.yAxis) ? (o.yAxis as Loose[]).map(fixY) : fixY(o.yAxis as Loose);

  /* Horizontal bars: every category gets a readable row, so a long list grows the chart instead of squashing it. */
  const yAxes = asList(o.yAxis);
  const bars = series.filter((s) => s.type === 'bar');
  if (height && yAxes.length === 1 && yAxes[0].type === 'category' && bars.length && Array.isArray(yAxes[0].data)) {
    const stacked = bars.some((s) => s.stack !== undefined);
    const labelWidth = (yAxes[0].axisLabel as Loose | undefined)?.width;
    const longest = yAxes[0].data.reduce((m: number, d: unknown) => Math.max(m, String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d).length), 0);
    const lines = typeof labelWidth === 'number' ? Math.min(adapt.labelLines, Math.max(1, Math.ceil((longest * adapt.legendChar) / labelWidth))) : 1;
    const wrapped = lines > 1 ? lines * adapt.labelLine + adapt.labelRowPad : 0;
    const perCategory = Math.max((stacked ? 1 : bars.length) * adapt.categoryRow, wrapped);
    const grid = o.grid as Loose;
    const need = yAxes[0].data.length * perCategory + adapt.plotPad + (typeof grid.top === 'number' ? grid.top : 0);
    extra = Math.max(extra, need - height);
  }

  return { option: o as T, extra: Math.max(0, Math.round(extra)) };
}

/** Inline style that makes the chart fill its wrapper. */
export const chartFillStyle = { height: '100%', width: '100%' } as const;

/** The same stack as the page: the system font first, Inter (self-hosted) after it. */
const fontFamily = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Inter Variable', Inter, system-ui, sans-serif";

const baseGrid = { left: 8, right: 16, top: 40, bottom: 8, containLabel: true } as const;

/**
 * Chart motion: a gentle draw on first render (300 ms ease-out) and a shorter move when the data changes (200 ms).
 * EChart turns it off for readers who prefer reduced motion. The seam's mark line and hatched field set their own
 * `animation: false`, so the seam is there from the first frame.
 */
export const chartMotion = {
  animation: true,
  animationDuration: 300,
  animationEasing: 'cubicOut',
  animationDurationUpdate: 200,
  animationEasingUpdate: 'cubicOut',
} as const;

/** Name a theme is registered under. */
export const chartThemeId = (theme: ThemeName) => `celeris-${theme}`;

/** Theme object for echarts.registerTheme(chartThemeId(theme), echartsThemeFor(theme)); real colours, since canvas cannot read CSS variables. */
export function echartsThemeFor(theme: ThemeName) {
  const c = palettes[theme];
  const axis = { axisLine: { lineStyle: { color: c.rule } }, axisTick: { show: false }, axisLabel: { color: c.ink2, fontSize: chartSizes.axisLabel, rotate: 0 }, splitLine: { show: false } };
  return {
    color: [c.history, c.forecast, c.scenario, c.risk, c.shipments, c.good],
    backgroundColor: 'transparent',
    ...chartMotion,
    textStyle: { fontFamily, color: c.ink2, fontSize: chartSizes.axisLabel },
    title: { textStyle: { color: c.ink, fontFamily } },
    legend: {
      left: 0,
      top: 0,
      icon: 'roundRect',
      itemWidth: 16,
      itemHeight: 3,
      textStyle: { color: c.ink2, fontSize: chartSizes.legend, fontFamily },
    },
    grid: baseGrid,
    categoryAxis: axis,
    timeAxis: axis,
    valueAxis: { axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: c.ink2, fontSize: chartSizes.axisLabel }, splitLine: { show: true, lineStyle: { color: c.rule, type: 'solid' as const, width: 1, opacity: chartSizes.gridAlpha } } },
    line: { symbol: 'none', smooth: false, lineStyle: { width: chartSizes.lineWidth } },
    tooltip: {
      trigger: 'axis',
      backgroundColor: c.raised,
      borderColor: c.rule,
      borderWidth: 1,
      borderRadius: chartSizes.tooltipRadius,
      padding: [8, 12],
      className: 'chart-tooltip',
      textStyle: { color: c.ink, fontSize: chartSizes.tooltip, fontFamily },
      // soft shadow and tabular figures; a chart that sets its own extraCssText still gets them from .chart-tooltip in globals.css
      extraCssText: `box-shadow: 0 8px 24px ${c.shadowA}, 0 1px 3px ${c.shadowA}; border-radius: ${chartSizes.tooltipRadius}px; font-variant-numeric: tabular-nums;`,
    },
  };
}

/* ---- Forecast seam: mark line and hatched field ---- */

const hatchCache: Partial<Record<ThemeName, HTMLCanvasElement>> = {};

/** Diagonal hatch tile as a canvas pattern source, in the theme's forecast colour; null on the server. */
export function hatchPattern(theme: ThemeName): { image: HTMLCanvasElement; repeat: 'repeat' } | null {
  if (typeof document === 'undefined') return null;
  let tile = hatchCache[theme];
  if (!tile) {
    const size = chartSizes.hatchTile;
    tile = document.createElement('canvas');
    tile.width = size;
    tile.height = size;
    const ctx = tile.getContext('2d');
    if (ctx) {
      ctx.strokeStyle = palettes[theme].hatch;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, size);
      ctx.lineTo(size, 0);
      ctx.stroke();
    }
    hatchCache[theme] = tile;
  }
  return { image: tile, repeat: 'repeat' };
}

/** Vertical line at the given category-axis month. Its text sits in the hatched field (see forecastHatchedArea), never along the line. */
export function forecastStartMarkLine(month: string) {
  return {
    silent: true,
    symbol: 'none',
    animation: false,
    lineStyle: { color: colors.ink2, type: 'solid' as const, width: 1 },
    label: { show: false },
    data: [{ xAxis: month }],
  };
}

/** Hatched field behind the forecast months (start month to last month); `label` is set horizontally inside its top, against the seam. */
export function forecastHatchedArea(startMonth: string, endMonth: string, label: string | false = SEAM_LABEL) {
  return {
    silent: true,
    animation: false,
    itemStyle: { color: HATCH_FILL },
    label: {
      show: label !== false,
      formatter: label === false ? '' : label,
      position: 'insideTopLeft' as const,
      color: colors.ink2,
      fontSize: chartSizes.axisLabel,
      fontFamily,
      padding: [4, 0, 0, 6],
    },
    data: [[{ xAxis: startMonth }, { xAxis: endMonth }]],
  };
}

/** Both marks for one series: spread into the series that carries the seam. */
export function forecastSeam(startMonth: string, endMonth: string, label: string | false = SEAM_LABEL) {
  return {
    markLine: forecastStartMarkLine(startMonth),
    markArea: forecastHatchedArea(startMonth, endMonth, label),
  };
}

/* ---- Series style presets ---- */

export const seriesStyle = {
  /** Recorded and reconstructed history: solid. */
  history: { type: 'line' as const, symbol: 'none', lineStyle: { color: colors.history, width: chartSizes.lineWidth, type: 'solid' as const }, itemStyle: { color: colors.history } },
  /** Recorded shipments shown next to demand. */
  shipments: { type: 'line' as const, symbol: 'none', lineStyle: { color: colors.shipments, width: chartSizes.lineWidth, type: 'solid' as const }, itemStyle: { color: colors.shipments } },
  /** P50 forecast: dashed. */
  forecast: { type: 'line' as const, symbol: 'none', lineStyle: { color: colors.forecast, width: chartSizes.lineWidth, type: 'dashed' as const }, itemStyle: { color: colors.forecast } },
  /** Scenario lines: dotted. */
  scenario: { type: 'line' as const, symbol: 'none', lineStyle: { color: colors.scenario, width: chartSizes.lineWidth, type: 'dotted' as const }, itemStyle: { color: colors.scenario } },
};

/**
 * P10 to P90 band as two stacked area series: an invisible P10 base and the P90 minus P10 difference.
 * The tooltip should read P10 and P90 from your own data; these two series are for drawing only.
 */
export function bandSeries(name: string, p10: number[], p90: number[]) {
  const base = {
    type: 'line' as const,
    stack: `band-${name}`,
    symbol: 'none',
    silent: true,
    tooltip: { show: false },
    lineStyle: { opacity: 0 },
    emphasis: { disabled: true },
  };
  return [
    { ...base, name: `${name} P10 base`, data: p10, areaStyle: { opacity: 0 } },
    {
      ...base,
      name,
      data: p90.map((v, i) => v - p10[i]),
      areaStyle: { color: colors.band },
    },
  ];
}

const channel = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
const linear = (v: number) => {
  const c = v / 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const luminance = (rgb: number[]) => 0.2126 * linear(rgb[0]) + 0.7152 * linear(rgb[1]) + 0.0722 * linear(rgb[2]);
const hexLum = (hex: string) => luminance([0, 1, 2].map((i) => channel(hex, i)));
const contrast = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
/** WCAG AA for text is 4.5:1; the scan asks a little more so 8-bit rounding in the browser cannot land under it. */
const AA = 4.55;
const STEPS = 100;

/** `color` mixed into `base` at `s` (0 to 1), as RGB channels. */
const mixed = (color: string, base: string, s: number) => [0, 1, 2].map((i) => channel(color, i) * s + channel(base, i) * (1 - s));

/**
 * Heat-cell style for `color` mixed into the theme's surface at `strength` (0 to 1): the background and a text colour
 * that reaches WCAG AA (4.5:1). `color` is a hex colour or a `colors.*` reference. Mid shades read badly with both the
 * body text and the on-colour text, so the scale skips that band: the lower half of the strength range maps onto the
 * shades where body text (ink) passes, the upper half onto the shades where on-colour text passes (white in the light
 * theme, the paper colour in the dark one). Cells carry their number, so the skipped band loses no information.
 */
export function heatStyle(color: string, strength: number, theme: ThemeName): { background: string; color: string } {
  const p = palettes[theme];
  const hex = resolveColor(color, theme);
  const inkLum = hexLum(p.ink);
  const onLum = hexLum(p.onHistory);
  const lum = (s: number) => luminance(mixed(hex, p.surface, s));
  const s = Math.min(1, Math.max(0, strength));
  let inkMax = 0;
  while (inkMax < STEPS && contrast(lum((inkMax + 1) / STEPS), inkLum) >= AA) inkMax += 1;
  let onMin = STEPS;
  while (onMin > 0 && contrast(lum((onMin - 1) / STEPS), onLum) >= AA) onMin -= 1;
  const lowTop = inkMax / STEPS;
  const highBottom = onMin / STEPS;
  const half = 1 / 2;
  const strong = s > half;
  const mapped = strong ? highBottom + ((s - half) / half) * (1 - highBottom) : (s / half) * lowTop;
  return {
    background: `color-mix(in srgb, ${hex} ${Math.round(mapped * STEPS)}%, ${p.surface})`,
    color: strong ? p.onHistory : p.ink,
  };
}
