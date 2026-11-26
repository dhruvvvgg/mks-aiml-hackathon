import { describe, expect, it } from 'vitest';
import {
  FILTER_KEYS,
  activeFilterCount,
  parseFilters,
  resetFilterQuery,
  serializeFilters,
  setFilterQuery,
  withQuery,
} from './filters';

describe('filters: URL round-trip', () => {
  it('reads the five filters from a query string', () => {
    const state = parseFilters('family=BSS&region=EU&sku=A-1&channel=OEM&customer=Acme%20Ltd');
    expect(state).toEqual({ family: 'BSS', region: 'EU', sku: 'A-1', channel: 'OEM', customer: 'Acme Ltd' });
  });

  it('round-trips state through the query string', () => {
    const state = { family: 'HYD', customer: 'A & B, Inc.', sku: 'x/y' };
    expect(parseFilters(serializeFilters(state).toString())).toEqual(state);
  });

  it('writes filters in a fixed order whatever order they were set in', () => {
    const a = serializeFilters({ customer: 'c', family: 'f' }).toString();
    const b = serializeFilters({ family: 'f', customer: 'c' }).toString();
    expect(a).toBe(b);
    expect(a.startsWith('family=')).toBe(true);
  });

  it('keeps unrelated params and drops empty values', () => {
    const out = serializeFilters({ family: 'BSS', region: '' }, 'tab=table&region=EU').toString();
    expect(out).toBe('family=BSS&tab=table');
  });

  it('ignores empty and unknown filter params when reading', () => {
    expect(parseFilters('family=&foo=bar')).toEqual({});
    expect(parseFilters(null)).toEqual({});
  });

  it('sets and clears one filter without touching the others', () => {
    const set = setFilterQuery('family=BSS&region=EU', 'channel', 'OEM');
    expect(parseFilters(set)).toEqual({ family: 'BSS', region: 'EU', channel: 'OEM' });
    const cleared = setFilterQuery(set, 'region', null);
    expect(parseFilters(cleared)).toEqual({ family: 'BSS', channel: 'OEM' });
  });
});

describe('filters: reset', () => {
  it('clears all five filters and keeps other params', () => {
    const out = resetFilterQuery('family=BSS&sku=1&region=EU&channel=OEM&customer=c&tab=table');
    expect(out).toBe('tab=table');
    for (const key of FILTER_KEYS) expect(new URLSearchParams(out).has(key)).toBe(false);
  });

  it('gives an empty string when nothing else is set', () => {
    expect(resetFilterQuery('family=BSS')).toBe('');
  });
});

describe('filters: helpers', () => {
  it('counts active filters', () => {
    expect(activeFilterCount({})).toBe(0);
    expect(activeFilterCount({ family: 'BSS', sku: 'x' })).toBe(2);
  });

  it('appends the query only when there is one', () => {
    expect(withQuery('/glossary/', '')).toBe('/glossary/');
    expect(withQuery('/glossary/', 'family=BSS')).toBe('/glossary/?family=BSS');
  });
});
