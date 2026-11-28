import { typeColors } from '@/lib/chartTheme';

/**
 * Layout and chart constants for the History views. Only sizes and colours live here, never data.
 * Each numeric line carries the allow marker, because the no-numbers check applies to this folder.
 */
export const SIZE = {
  shipmentsLine: 5, // check-numbers: allow chart layout constant
  markerLarge: 9, // check-numbers: allow chart layout constant
  markerSmall: 6, // check-numbers: allow chart layout constant
  barWidth: '62%', // check-numbers: allow chart layout constant
  legendGap: 12, // check-numbers: allow chart layout constant
  gridTop: 56, // check-numbers: allow chart layout constant
  gridTopTall: 72, // check-numbers: allow chart layout constant
  tooltipWidth: 360, // check-numbers: allow chart layout constant
  labelWidth: 150, // check-numbers: allow chart layout constant
  rotate: 30, // check-numbers: allow chart layout constant
  fadedOpacity: 0.35, // check-numbers: allow chart layout constant
  zForecast: 3, // check-numbers: allow chart layer
  zMarker: 5, // check-numbers: allow chart layer
  manyMarkers: 3, // check-numbers: allow legend rows threshold
  gridSmall: 16, // check-numbers: allow chart layout constant
  barGap: '10%', // check-numbers: allow chart layout constant
  eolBefore: 24, // check-numbers: allow window shown before an end of life
  eolAfter: 6, // check-numbers: allow window shown after an end of life
  qLow: 0.1, // check-numbers: allow percentile for the ramp band
  qMid: 0.5, // check-numbers: allow percentile for the ramp median
  qHigh: 0.9, // check-numbers: allow percentile for the ramp band
  topIssues: 12, // check-numbers: allow layout constant
  /** How many reasons a hover lists per type before it says "and more". */
  /** Gap between a hand-over marker line and its label, and the drop of the later marker's label under the earlier one's, in px. */
  markLabelGap: 4, // check-numbers: allow chart layout constant
  markLabelStagger: 22, // check-numbers: allow chart layout constant
  /** A marker in the right part of the plot (share of the width) puts its label on its left, so it is never cut at the edge. */
  markLabelFlip: 0.6, // check-numbers: allow chart layout constant
  hoverReasons: 3, // check-numbers: allow layout constant
  /** Rows of the ranked table shown in the chart legend colours. */
  topShown: 8, // check-numbers: allow layout constant
} as const;

/** Colour for each flagged-point type. Shapes mark the effect (data, supply, demand), colours the type. */
export const TYPE_PALETTE = typeColors;

export const EFFECT_SYMBOL: Record<string, string> = {
  observation: 'circle',
  supply: 'diamond',
  demand: 'triangle',
  none: 'rect',
};

/** Plain-words labels for the effect_on field. */
export const EFFECT_LABEL: Record<string, string> = {
  observation: 'Data (how it was recorded)',
  supply: 'Supply (stockout or backorder)',
  demand: 'Demand (what customers ordered)',
  none: 'No effect',
};

export const EFFECT_SHORT: Record<string, string> = {
  observation: 'Data',
  supply: 'Supply',
  demand: 'Demand',
  none: 'None',
};

/** Flagged-point types in a fixed order so a type keeps its colour on every filter. */
export const TYPE_ORDER = [
  'unit scale error',
  'missing units',
  'sign error',
  'price error',
  'revenue error',
  'duplicate load / restatement',
  'lost row',
  'lost row (ERP migration)',
  'missing region',
  'date error (year 2062)', // check-numbers: allow type name from the register
  'units contradict stockout file',
  'series gap at end',
  'sales before master launch date',
  'stockout (listed)',
  'stockout (estimated, unlisted)',
  'backorder carried in',
  'one-off order',
  'level shift',
  'ordering-cycle change',
  'customer switch',
  'discontinued SKU',
  'lost account (orders stopped)',
] as const;
