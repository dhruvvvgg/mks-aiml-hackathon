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
export function forecastStartMarkLine(month: string, label = 'Forecast starts') {
  return {
    silent: true,
    symbol: 'none',
    animation: false,
    lineStyle: { color: colors.ink2, type: 'solid' as const, width: 1 },
    label: {
      show: true,
      formatter: label,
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
export function forecastSeam(startMonth: string, endMonth: string) {
  return {
    markLine: forecastStartMarkLine(startMonth),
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
