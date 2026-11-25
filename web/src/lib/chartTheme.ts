/**
 * ECharts theme and helpers from web/DESIGN.md. Colours and sizes live here; this file is exempt
 * from the no-numbers check. The forecast start month is never typed in: callers pass the value
 * they got from the data manifest/landing JSON (see lib/data.ts, useForecastStart).
 */

export const colors = {
  paper: '#F7F9FB',
  surface: '#FFFFFF',
  ink: '#16212B',
  ink2: '#4A5866',
  ink3: '#7B8794',
  rule: '#DDE3E9',
  history: '#2E5E8C',
  shipments: '#8AA4BD',
  forecast: '#0E7C6B',
  band: 'rgba(14, 124, 107, 0.14)',
  /** Legend swatch for the band (the band itself is too faint to read as a swatch). */
  bandSwatch: 'rgba(14, 124, 107, 0.4)',
  scenario: '#8A5A00',
  risk: '#B42318',
  good: '#1A7F37',
  focus: '#1F6FEB',
} as const;

/** Fixed family palette, ordered by family code. */
export const familyColors: Record<string, string> = {
  BSS: '#2E5E8C',
  CSS: '#C26A1B',
  ELA: '#3B8E5A',
  HYD: '#7A4FA0',
  PMP: '#B8455C',
  PTC: '#3A8FA3',
  THM: '#7C6A2E',
};

/** Single-hue sequential scale (white to history) for the heatmap. */
export const sequentialScale = ['#FFFFFF', colors.history] as const;
/** Diverging scale for bias: risk to white to history. */
export const divergingScale = [colors.risk, '#FFFFFF', colors.history] as const;

export const chartSizes = {
  axisLabel: 12,
  legend: 12,
  tooltip: 13,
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
  narrowRight: 28,
  /** Share of a narrow chart that horizontal-bar category labels may take. */
  labelShare: 0.3,
  /** Longest category label, characters, before x-axis labels are rotated on narrow charts. */
  rotateChars: 7,
  rotate: 35,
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

/**
 * Makes an option readable at the measured size: wrapping legends (never paged) with room reserved above the
 * grid, thinned and rotated x labels, room for the last label, truncated category labels on horizontal bars, and
 * extra height where a legend or a long list of bars would not fit. Returns the option and the extra px of height.
 */
export function adaptOption<T extends object>(option: T, width: number, height = 0): { option: T; extra: number } {
  if (!width) return { option, extra: 0 };
  const o = { ...(option as Loose) };
  const narrow = width < adapt.narrowBelow;
  const series = asList(o.series);
  let extra = 0;

  function fixLegend(l: Loose): Loose {
    if (l.show === false) return l;
    const { type: _type, ...rest } = l;
    void _type;
    return { ...rest, left: rest.left ?? 0, ...(rest.width === undefined ? { right: rest.right ?? 0 } : {}), top: rest.top ?? 0 };
  }
  const legends = asList(o.legend).filter((l) => l.show !== false);
  let legendNeed = 0;
  if (legends.length) {
    o.legend = Array.isArray(o.legend) ? (o.legend as Loose[]).map(fixLegend) : fixLegend(o.legend as Loose);
    legendNeed = legendRowCount(legendNames(legends[0], series), width) * adapt.legendRow + adapt.legendPad;
  }

  const grids = asList(o.grid);
  if (grids.length <= 1) {
    const g = { ...(grids[0] ?? {}) };
    const original = typeof g.top === 'number' ? g.top : echartsTheme.grid.top;
    if (legendNeed > original) {
      g.top = legendNeed;
      extra += legendNeed - original;
    }
    if (narrow) g.right = Math.max(typeof g.right === 'number' ? g.right : 0, adapt.narrowRight);
    g.containLabel = true;
    o.grid = g;
  }

  const fixX = (ax: Loose): Loose => {
    if (ax.type === 'value') return { ...ax, axisLabel: { ...(ax.axisLabel ?? {}), hideOverlap: true } };
    if (ax.type !== 'category') return ax;
    const label = { ...(ax.axisLabel ?? {}) };
    label.hideOverlap = true;
    const names: string[] = Array.isArray(ax.data) ? ax.data.map((d: unknown) => String(typeof d === 'object' && d ? ((d as Loose).value ?? '') : d)) : [];
    if (narrow && label.formatter === undefined) {
      if (label.interval === 0) delete label.interval;
      const longest = names.reduce((m, n) => Math.max(m, n.length), 0);
      if (longest > adapt.rotateChars && label.rotate === undefined && names.length > 1 && names.length * longest * adapt.legendChar > width) label.rotate = adapt.rotate;
    }
    return { ...ax, axisLabel: label };
  };
  if (o.xAxis) o.xAxis = Array.isArray(o.xAxis) ? (o.xAxis as Loose[]).map(fixX) : fixX(o.xAxis as Loose);

  const fixY = (ax: Loose): Loose => {
    if (ax.type !== 'category' || !narrow) return ax;
    const cap = Math.floor(width * adapt.labelShare);
    const label = { ...(ax.axisLabel ?? {}) };
    label.width = typeof label.width === 'number' ? Math.min(label.width, cap) : cap;
    label.overflow = 'truncate';
    label.interval = 0;
    return { ...ax, axisLabel: label };
  };
  if (o.yAxis) o.yAxis = Array.isArray(o.yAxis) ? (o.yAxis as Loose[]).map(fixY) : fixY(o.yAxis as Loose);

  /* Horizontal bars: every category gets a readable row, so a long list grows the chart instead of squashing it. */
  const yAxes = asList(o.yAxis);
  const bars = series.filter((s) => s.type === 'bar');
  if (height && yAxes.length === 1 && yAxes[0].type === 'category' && bars.length && Array.isArray(yAxes[0].data)) {
    const stacked = bars.some((s) => s.stack !== undefined);
    const perCategory = (stacked ? 1 : bars.length) * adapt.categoryRow;
    const grid = o.grid as Loose;
    const need = yAxes[0].data.length * perCategory + adapt.plotPad + (typeof grid.top === 'number' ? grid.top : 0);
    extra = Math.max(extra, need - height);
  }

  return { option: o as T, extra: Math.max(0, Math.round(extra)) };
}

/** Inline style that makes the chart fill its wrapper. */
export const chartFillStyle = { height: '100%', width: '100%' } as const;

export const CELERIS_THEME = 'celeris';

const fontFamily = "Barlow, ui-sans-serif, system-ui, sans-serif";

/** Theme object for echarts.registerTheme(CELERIS_THEME, echartsTheme). */
export const echartsTheme = {
  color: [colors.history, colors.forecast, colors.scenario, colors.risk, colors.shipments, colors.good],
  backgroundColor: 'transparent',
  animation: false,
  textStyle: { fontFamily, color: colors.ink2, fontSize: chartSizes.axisLabel },
  title: { textStyle: { color: colors.ink, fontFamily } },
  legend: {
    left: 0,
    top: 0,
    icon: 'roundRect',
    itemWidth: 16,
    itemHeight: 3,
    textStyle: { color: colors.ink2, fontSize: chartSizes.legend, fontFamily },
  },
  grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
  categoryAxis: {
    axisLine: { lineStyle: { color: colors.rule } },
    axisTick: { show: false },
    axisLabel: { color: colors.ink2, fontSize: chartSizes.axisLabel },
    splitLine: { show: false },
  },
  timeAxis: {
    axisLine: { lineStyle: { color: colors.rule } },
    axisTick: { show: false },
    axisLabel: { color: colors.ink2, fontSize: chartSizes.axisLabel },
    splitLine: { show: false },
  },
  valueAxis: {
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { color: colors.ink2, fontSize: chartSizes.axisLabel },
    splitLine: { show: true, lineStyle: { color: colors.rule } },
  },
  line: { symbol: 'none', smooth: false, lineStyle: { width: chartSizes.lineWidth } },
  tooltip: {
    trigger: 'axis',
    backgroundColor: colors.surface,
    borderColor: colors.rule,
    borderWidth: 1,
    textStyle: { color: colors.ink, fontSize: chartSizes.tooltip, fontFamily },
    extraCssText: 'box-shadow: 0 1px 2px rgba(22,33,43,.06), 0 4px 12px rgba(22,33,43,.08); border-radius: 6px;',
  },
};

/* ---- Forecast seam: mark line and hatched field ---- */

let hatchCache: HTMLCanvasElement | null = null;

/** Diagonal hatch tile as a canvas pattern source; null on the server. */
export function hatchPattern(): { image: HTMLCanvasElement; repeat: 'repeat' } | null {
  if (typeof document === 'undefined') return null;
  if (!hatchCache) {
    const size = chartSizes.hatchTile;
    const canvas = document.createElement('canvas');
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.strokeStyle = 'rgba(14, 124, 107, 0.22)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, size);
      ctx.lineTo(size, 0);
      ctx.stroke();
    }
    hatchCache = canvas;
  }
  return { image: hatchCache, repeat: 'repeat' };
}

/** Vertical "Forecast starts" line at the given category-axis month. */
export function forecastStartMarkLine(month: string, label: string | false = SEAM_LABEL) {
  return {
    silent: true,
    symbol: 'none',
    animation: false,
    lineStyle: { color: colors.ink2, type: 'solid' as const, width: 1 },
    label: {
      show: label !== false,
      formatter: label === false ? '' : label,
      position: 'insideEndTop' as const,
      color: colors.ink2,
      fontSize: chartSizes.axisLabel,
      fontFamily,
      padding: [0, 0, 0, 4],
    },
    data: [{ xAxis: month }],
  };
}

/** Hatched field behind the forecast months (start month to last month). */
export function forecastHatchedArea(startMonth: string, endMonth: string) {
  const pattern = hatchPattern();
  return {
    silent: true,
    animation: false,
    itemStyle: { color: pattern ?? 'rgba(14, 124, 107, 0.06)' },
    data: [[{ xAxis: startMonth }, { xAxis: endMonth }]],
  };
}

/** Both marks for one series: spread into the series that carries the seam. */
export function forecastSeam(startMonth: string, endMonth: string, label: string | false = SEAM_LABEL) {
  return {
    markLine: forecastStartMarkLine(startMonth, label),
    markArea: forecastHatchedArea(startMonth, endMonth),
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
const contrast = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
const AA = 4.5;
const STEPS = 100;

const mixed = (color: string, s: number) => [0, 1, 2].map((i) => channel(color, i) * s + 255 * (1 - s));
const inkLum = luminance([0, 1, 2].map((i) => channel(colors.ink, i)));
const inkOk = (color: string, s: number) => contrast(luminance(mixed(color, s)), inkLum) >= AA;
const whiteOk = (color: string, s: number) => contrast(luminance(mixed(color, s)), 1) >= AA;

/**
 * Heat-cell style for `color` mixed into white at `strength` (0 to 1): the background and a text colour that
 * reaches WCAG AA (4.5:1). Mid shades read badly with both ink and white text, so the scale skips that band:
 * the lower half of the strength range maps onto the shades where ink text passes, the upper half onto the
 * shades where white text passes. Cells carry their number, so the skipped band loses no information.
 */
export function heatStyle(color: string, strength: number): { background: string; color: string } {
  const s = Math.min(1, Math.max(0, strength));
  let inkMax = 0;
  while (inkMax < STEPS && inkOk(color, (inkMax + 1) / STEPS)) inkMax += 1;
  let whiteMin = STEPS;
  while (whiteMin > 0 && whiteOk(color, (whiteMin - 1) / STEPS)) whiteMin -= 1;
  const lowTop = inkMax / STEPS;
  const highBottom = whiteMin / STEPS;
  const half = 1 / 2;
  const dark = s > half;
  const mapped = dark ? highBottom + ((s - half) / half) * (1 - highBottom) : (s / half) * lowTop;
  return {
    background: `color-mix(in srgb, ${color} ${Math.round(mapped * STEPS)}%, #FFFFFF)`,
    color: dark ? '#FFFFFF' : colors.ink,
  };
}
