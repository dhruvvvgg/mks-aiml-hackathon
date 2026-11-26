import { describe, expect, it } from 'vitest';
import {
  formatInt,
  formatMonthLabel,
  formatMonths,
  formatPct,
  formatSignedPct,
  formatUnits,
  formatUsd,
} from './format';

describe('format', () => {
  it('adds thousands separators', () => {
    expect(formatInt(58219)).toBe('58,219');
    expect(formatInt(1234567.6)).toBe('1,234,568');
    expect(formatInt(0)).toBe('0');
  });

  it('labels units', () => {
    expect(formatUnits(1200)).toBe('1,200 units');
    expect(formatUnits(null)).toBe('-');
  });

  it('writes USD with M and K', () => {
    expect(formatUsd(2480000)).toBe('$2.48M');
    expect(formatUsd(48200)).toBe('$48.2K');
    expect(formatUsd(950)).toBe('$950');
    expect(formatUsd(3100000000)).toBe('$3.10B');
    expect(formatUsd(-48200)).toBe('−$48.2K');
  });

  it('writes percentages to one decimal', () => {
    expect(formatPct(0.2757)).toBe('27.6%');
    expect(formatPct(27.57, 'percent')).toBe('27.6%');
    expect(formatPct(0)).toBe('0.0%');
    expect(formatPct(-0.118)).toBe('−11.8%');
    expect(formatPct(-0.00001)).toBe('0.0%');
  });

  it('signs changes and bias', () => {
    expect(formatSignedPct(0.032)).toBe('+3.2%');
    expect(formatSignedPct(-0.014)).toBe('−1.4%');
    expect(formatSignedPct(0)).toBe('0.0%');
  });

  it('counts months with the unit named', () => {
    expect(formatMonths(19)).toBe('19 months');
    expect(formatMonths(1)).toBe('1 month');
  });

  it('shows missing values as a dash', () => {
    expect(formatInt(undefined)).toBe('-');
    expect(formatUsd(Number.NaN)).toBe('-');
    expect(formatPct(null)).toBe('-');
  });

  it('labels months', () => {
    expect(formatMonthLabel('2026-11')).toBe('Nov 2026');
    expect(formatMonthLabel('2026-11-01')).toBe('Nov 2026');
    expect(formatMonthLabel('n/a')).toBe('n/a');
  });
});
