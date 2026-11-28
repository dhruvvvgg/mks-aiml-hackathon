/**
 * ECharts theme and helpers from web/DESIGN.md. Colours and sizes live here; this file is exempt
 * from the no-numbers check. The forecast start month is never typed in: callers pass the value
 * they got from the data manifest/landing JSON (see lib/data.ts, useForecastStart).
 */

import type { CSSProperties } from 'react';
import { config } from '../config';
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
    hatch: 'rgba(63, 122, 18, 0.12)',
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
    hatch: 'rgba(140, 198, 63, 0.14)',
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
  /** Footnote (12 px): axis labels, legends and chart captions read in secondaryLabel; 12 is the smallest size in the app. */
  axisLabel: 12,
  legend: 12,
  tooltip: 13,
  tooltipRadius: 12,
  /** Gridlines are the separator colour at this alpha, solid. */
  gridAlpha: 0.4,
  /** In the light theme the separator is already pale, so the gridline uses the stronger one at a higher alpha. */
  gridAlphaLight: 0.7,
  lineWidth: 2,
  hatchTile: 8,
} as const;

/** Grid for combined charts: the plot starts 16 px under the legend row (the legend is HTML, above the canvas) and keeps room for the last month label. */
export const timelineGrid = { top: 16, left: 8, right: 28, bottom: 8, containLabel: true } as const;
export const timelineGridWithAxis = { ...timelineGrid, right: 8 } as const;

/** Line dash patterns beyond solid/dashed/dotted, for series that share a hue family. */
export const dashStyles = { dashDot: [10, 4, 2, 4] } as const;

/** Responsive adaptation of any chart option (applied by EChart from the measured width). */
export const adapt = {
  /** Under this width, px, a chart counts as narrow (a phone). */
  narrowBelow: 560,
  /** Room kept right of the plot on narrow charts so the last axis label is not clipped. */
  narrowRight: 24,
  /** Share of the chart width that horizontal-bar category labels may take; labels wrap to two lines, then end in an ellipsis (the full text is in the tooltip). */
  labelShare: 0.4,
  /** Category labels: px per line, and the most lines. */
  labelLine: 16,
  labelLines: 2,
  /** Room kept right of the plot on a month axis so the last label (centred on the final tick) is not clipped. */
  edgeLabel: 28,
  /** Room left of the plot for the value axis labels, px: used to estimate how wide the hatched forecast field is. */
  leftAxis: 48,
  /** Estimated px per character of a 12 px label, and the padding of the seam label inside the hatched field, left and right, px. */
  char: 6.6,
  seamPad: 10,
  /** Share of the chart width the x-axis category labels share, and the narrowest a label may be cut to, px. Labels wrap inside their slot and are never rotated. */
  labelSlotShare: 0.78,
  labelMin: 36,
  /** Month axes: more months than this counts as a long range (years only); a short range labels every `monthTickEvery`th month. */
  longRangeMonths: 36,
  monthTickEvery: 6,
  /** Bars: the surface-coloured gap between stacked segments (a border of half this on each), and the rounded data end, px. */
  stackGap: 2,
  barRadius: 4,
} as const;

const SEAM_LABEL = 'Forecast starts';

type Loose = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const asList = (v: unknown): Loose[] => (Array.isArray(v) ? (v as Loose[]) : v && typeof v === 'object' ? [v as Loose] : []);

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

/* ---- Heights of the chart standard ---- */

export type ChartSize = 'hero' | 'secondary' | 'multiple' | { bars: number };

/** Height of a horizontal bar list: rows x 32 + 40, never under 160 or over 360. Draw at most config.chart.barsMax bars. */
export const barListHeight = (rows: number) => Math.min(config.chart.barMax, Math.max(config.chart.barMin, rows * config.chart.barRow + config.chart.barPad));

/** Plot height, px, on a desktop and on a phone, for a size of the standard. */
export function chartHeights(size: ChartSize): { desktop: number; mobile: number } {
  if (typeof size === 'object') {
    const h = barListHeight(Math.min(size.bars, config.chart.barsMax));
    return { desktop: h, mobile: h };
  }
  if (size === 'hero') return { desktop: config.chart.hero, mobile: config.chart.heroMobile };
  if (size === 'multiple') return { desktop: config.chart.multiple, mobile: config.chart.multiple };
  return { desktop: config.chart.secondary, mobile: config.chart.secondaryMobile };
}

/** Style that sets the plot height of a size of the standard as two custom properties; pair it with `chartBox` on the box that takes the height (a chart, its loading placeholder or its empty state). */
export const chartVars = (size: ChartSize) => {
  const { desktop, mobile } = chartHeights(size);
  return { '--chart-h': `${desktop}px`, '--chart-hm': `${mobile}px` } as CSSProperties;
};
export const chartBox = 'h-(--chart-h) max-sm:h-(--chart-hm)';
/** The same size as a floor: the box is at least this tall and grows into spare height of a stretched card (see <EChart fill>). */
export const chartMin = 'min-h-(--chart-h) max-sm:min-h-(--chart-hm)';

/** The first `max` rows of an already sorted list, for a bar list: the rest belong in "Other" or in the table below. */
export const topBars = <T,>(rows: readonly T[], max: number = config.chart.barsMax): T[] => rows.slice(0, max);

/**
 * Pick-one for a chart with too many lines: the selected series keeps its colour and width and sits on top, the others are drawn
 * thin in the quaternary label grey. Pair it with a picker; with no selection nothing changes.
 */
export function focusSeries<S extends object>(series: S[], selected: string | null | undefined): S[] {
  if (!selected) return series;
  return series.map((raw) => {
    const s = raw as Loose;
    const on = String(s.name ?? '') === selected;
    return (on ? { ...s, z: 10 } : { ...s, z: 1, lineStyle: { ...(s.lineStyle ?? {}), color: colors.ink4, width: 1, type: 'solid' }, itemStyle: { ...(s.itemStyle ?? {}), color: colors.ink4 } }) as unknown as S;
  });
}

/* ---- Legend: derived from the option, drawn as HTML above the plot ---- */

export interface LegendItem {
  name: string;
  /** A colour or a variable reference (usable in a DOM style as written). */
  color: string;
  kind: 'line' | 'dashed' | 'dotted' | 'bar' | 'band' | 'marker';
  /** A tint of the colour (a second year of the same measure), 0 to 1; absent is solid. */
  opacity?: number;
}

const FALLBACK_COLORS = [colors.history, colors.forecast, colors.scenario, colors.risk, colors.shipments, colors.good];

/** A drawn band: a stacked area with a visible fill (the invisible base below it has none). */
const isBand = (s: Loose) => s.stack !== undefined && s.areaStyle?.color !== undefined;

/** A series that only exists to carry a drawing (a band's invisible base), never listed. */
const isHelper = (s: Loose) => s.lineStyle?.opacity === 0 && s.areaStyle?.color === undefined;

/** Colour a series draws with, as written in the option (a variable reference or a colour). */
const seriesColor = (s: Loose, index: number): string => {
  const c = s.lineStyle?.color ?? s.itemStyle?.color ?? s.areaStyle?.color;
  return typeof c === 'string' ? c : FALLBACK_COLORS[index % FALLBACK_COLORS.length];
};

/**
 * The legend entries of an option: the names in option.legend.data (or, without a legend, every named series), each with
 * the colour and the stroke its series draws with. A chart with fewer than two entries has no legend: the title names it.
 */
export function legendItemsOf(option: object): LegendItem[] {
  const o = option as Loose;
  const series = asList(o.series);
  const declared = asList(o.legend).flatMap((l) => (Array.isArray(l.data) ? (l.data as unknown[]) : []));
  const names: string[] =
    declared.length > 0
      ? declared.map((d) => (typeof d === 'string' ? d : String((d as Loose)?.name ?? '')))
      : series.filter((s) => !isHelper(s) && s.name !== undefined).map((s) => String(s.name));
  const items: LegendItem[] = [];
  names.forEach((name) => {
    const at = series.findIndex((s) => String(s.name ?? '') === name);
    if (at < 0 || isHelper(series[at])) return;
    const s = series[at];
    const kind: LegendItem['kind'] = isBand(s) ? 'band' : s.type === 'bar' ? 'bar' : s.type === 'scatter' ? 'marker' : s.lineStyle?.type === 'dashed' || Array.isArray(s.lineStyle?.type) ? 'dashed' : s.lineStyle?.type === 'dotted' ? 'dotted' : 'line';
    const opacity = typeof s.itemStyle?.opacity === 'number' ? s.itemStyle.opacity : undefined;
    items.push({ name, color: kind === 'band' ? colors.bandSwatch : seriesColor(s, at), kind, ...(opacity !== undefined ? { opacity } : {}) });
  });
  return items.length >= 2 ? items : [];
}

/**
 * Makes an option readable at the measured width, in one place for every chart. There is no ECharts legend and nothing
 * here guesses at legend heights: the legend is HTML above the canvas (see <ChartLegend>), so the plot always starts at the top.
 *  - containLabel on the grid, so no axis label is ever drawn outside the canvas;
 *  - a month axis gets the shared month format and room right of the plot for its last label; other x labels wrap inside their slot, never rotate;
 *  - category labels on a horizontal bar chart take at most 40% of the width, wrap to two lines and then end in an ellipsis (the full text is in the tooltip);
 *  - bars: 62% of the category band, 6 to 22 px thick, a 4 px rounded data end, a 2 px surface gap between stacked segments.
 */
export function adaptOption<T extends object>(option: T, width: number): T {
  if (!width) return option;
  const o = { ...(option as Loose) };
  const narrow = width < adapt.narrowBelow;
  let series = asList(o.series);
  const seriesIsList = Array.isArray(o.series);
  const setSeries = (list: Loose[]) => {
    series = list;
    o.series = seriesIsList ? list : list[0];
  };

  o.legend = { show: false };

  const grids = asList(o.grid);
  if (grids.length <= 1) {
    const g = { ...(grids[0] ?? {}) };
    if (narrow) g.right = Math.max(typeof g.right === 'number' ? g.right : 0, adapt.narrowRight);
    if (asList(o.xAxis).some((ax) => ax.type === 'category' && Array.isArray(ax.data) && isMonthAxis(ax.data.map((d: unknown) => String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d))))) {
      g.right = Math.max(typeof g.right === 'number' ? g.right : 0, adapt.edgeLabel);
    }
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
      const need = Math.max(...text.split('\n').map((l) => l.length)) * adapt.char + adapt.seamPad;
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
      label.lineHeight = adapt.labelLine;
      label.height = adapt.labelLine * adapt.labelLines;
      label.lineOverflow = 'truncate';
      label.interval = 0;
      label.hideOverlap = false; // each label already fits its own slot
    }
    return { ...ax, axisLabel: label, triggerEvent: true, tooltip: { show: true, ...(ax.tooltip ?? {}) } };
  };
  if (o.xAxis) o.xAxis = Array.isArray(o.xAxis) ? (o.xAxis as Loose[]).map(fixX) : fixX(o.xAxis as Loose);

  const fixY = (ax: Loose): Loose => {
    if (ax.type !== 'category') return ax;
    const cap = Math.floor(width * adapt.labelShare);
    const label = { ...(ax.axisLabel ?? {}) };
    label.width = typeof label.width === 'number' ? Math.min(label.width, cap) : cap;
    label.overflow = 'break';
    label.lineHeight = adapt.labelLine;
    label.height = adapt.labelLine * adapt.labelLines;
    label.lineOverflow = 'truncate';
    label.interval = 0;
    return { ...ax, axisLabel: label, triggerEvent: true, tooltip: { show: true, ...(ax.tooltip ?? {}) } };
  };
  if (o.yAxis) o.yAxis = Array.isArray(o.yAxis) ? (o.yAxis as Loose[]).map(fixY) : fixY(o.yAxis as Loose);

  /* Bars: one thickness rule, a rounded data end, a gap between stacked segments. A series that sets its own style keeps it. */
  const horizontal = asList(o.yAxis).some((ax) => ax.type === 'category');
  if (series.some((s) => s.type === 'bar')) {
    setSeries(
      series.map((s) => {
        if (s.type !== 'bar') return s;
        const stacked = s.stack !== undefined;
        const radius = horizontal ? [0, adapt.barRadius, adapt.barRadius, 0] : [adapt.barRadius, adapt.barRadius, 0, 0];
        return {
          ...s,
          barMinWidth: s.barMinWidth ?? config.chart.barMinWidth,
          barMaxWidth: s.barMaxWidth ?? config.chart.barMaxWidth,
          barCategoryGap: s.barCategoryGap ?? `${100 - config.chart.barShare}%`,
          itemStyle: { ...(stacked ? { borderColor: colors.surface, borderWidth: adapt.stackGap / 2 } : { borderRadius: radius }), ...(s.itemStyle ?? {}) },
        };
      }),
    );
  }

  return o as T;
}

/** Inline style that makes the chart fill its box, which is its positioning context (echarts-for-react puts a default height: 300 under any style, so height is reset). */
export const chartFillStyle = { position: 'absolute', inset: 0, height: 'auto' } as const;

/** The same stack as the page: the system font first, Inter (self-hosted) after it. */
const fontFamily = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'Inter Variable', Inter, system-ui, sans-serif";

const baseGrid = { left: 8, right: 24, top: 16, bottom: 8, containLabel: true } as const;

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
    // no ECharts legend: the legend is HTML above the plot (see <ChartLegend>)
    legend: { show: false },
    grid: baseGrid,
    categoryAxis: axis,
    timeAxis: axis,
    valueAxis: { axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: c.ink2, fontSize: chartSizes.axisLabel }, splitLine: { show: true, lineStyle: { color: theme === 'light' ? c.ruleStrong : c.rule, type: 'solid' as const, width: 1, opacity: theme === 'light' ? chartSizes.gridAlphaLight : chartSizes.gridAlpha } } },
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
