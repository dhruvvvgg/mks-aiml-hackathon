import { describe, expect, it } from 'vitest';
import {
  FILTER_KEYS,
  activeFilterCount,
  allows,
  hasMulti,
  isSet,
  single,
  valueLabel,
  valuesOf,
  parseFilters,
  resetFilterQuery,
  serializeFilters,
  setFilterQuery,
  withQuery,
} from './filters';

describe('filters: URL round-trip', () => {
  it('reads the five filters from a query string', () => {
    const state = parseFilters('family=BSS&region=EU&sku=A-1&channel=OEM&customer=Acme%20Ltd');
    expect(state).toEqual({ family: ['BSS'], region: ['EU'], sku: ['A-1'], channel: ['OEM'], customer: ['Acme Ltd'] });
  });

  it('round-trips state through the query string', () => {
    const state = { family: ['HYD'], customer: ['A & B, Inc.'], sku: ['x/y'] };
    expect(parseFilters(serializeFilters(state).toString())).toEqual(state);
  });

  it('writes filters in a fixed order whatever order they were set in', () => {
    const a = serializeFilters({ customer: ['c'], family: ['f'] }).toString();
    const b = serializeFilters({ family: ['f'], customer: ['c'] }).toString();
    expect(a).toBe(b);
    expect(a.startsWith('family=')).toBe(true);
  });

  it('keeps unrelated params and drops empty values', () => {
    const out = serializeFilters({ family: ['BSS'], region: [''] }, 'tab=table&region=EU').toString();
    expect(out).toBe('family=BSS&tab=table');
  });

  it('ignores empty and unknown filter params when reading', () => {
    expect(parseFilters('family=&foo=bar')).toEqual({});
    expect(parseFilters(null)).toEqual({});
  });

  it('sets and clears one filter without touching the others', () => {
    const set = setFilterQuery('family=BSS&region=EU', 'channel', 'OEM');
    expect(parseFilters(set)).toEqual({ family: ['BSS'], region: ['EU'], channel: ['OEM'] });
    const cleared = setFilterQuery(set, 'region', null);
    expect(parseFilters(cleared)).toEqual({ family: ['BSS'], channel: ['OEM'] });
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
    expect(activeFilterCount({ family: ['BSS'], sku: ['x'] })).toBe(2);
  });

  it('appends the query only when there is one', () => {
    expect(withQuery('/glossary/', '')).toBe('/glossary/');
    expect(withQuery('/glossary/', 'family=BSS')).toBe('/glossary/?family=BSS');
  });
});

describe('filters: several values', () => {
  it('reads repeated keys as arrays in first-seen order and de-duplicates', () => {
    expect(parseFilters('family=PTC&family=PMP&family=PTC&region=EU')).toEqual({ family: ['PTC', 'PMP'], region: ['EU'] });
    expect(parseFilters('family=&family=PMP')).toEqual({ family: ['PMP'] });
  });

  it('an old single-value URL still parses to one value', () => {
    expect(parseFilters('?family=PTC')).toEqual({ family: ['PTC'] });
  });

  it('serializes several values in FILTER_KEYS order and round-trips', () => {
    const state = { customer: ['A', 'B & C'], region: ['EU', 'US'], family: ['PTC', 'PMP'] };
    const query = serializeFilters(state).toString();
    expect(query).toBe('family=PTC&family=PMP&region=EU&region=US&customer=A&customer=B+%26+C');
    expect(parseFilters(query)).toEqual(state);
  });

  it('setFilterQuery takes an array, a string, an empty array and null', () => {
    expect(parseFilters(setFilterQuery('region=EU', 'family', ['PTC', 'PMP']))).toEqual({ family: ['PTC', 'PMP'], region: ['EU'] });
    expect(parseFilters(setFilterQuery('family=PTC&family=PMP', 'family', 'BSS'))).toEqual({ family: ['BSS'] });
    expect(setFilterQuery('family=PTC&family=PMP&tab=x', 'family', [])).toBe('tab=x');
    expect(setFilterQuery('family=PTC&family=PMP&tab=x', 'family', null)).toBe('tab=x');
  });

  it('allows, isSet, single, valuesOf, valueLabel and hasMulti', () => {
    const f = { family: ['PTC', 'PMP'], region: ['EU'] };
    expect(allows(f, 'family', 'PTC')).toBe(true);
    expect(allows(f, 'family', 'BSS')).toBe(false);
    expect(allows(f, 'family', undefined)).toBe(false);
    expect(allows(f, 'sku', 'anything')).toBe(true);
    expect(allows(f, 'sku', undefined)).toBe(true);
    expect(isSet(f, 'family')).toBe(true);
    expect(isSet(f, 'sku')).toBe(false);
    expect(single(f, 'region')).toBe('EU');
    expect(single(f, 'family')).toBeUndefined();
    expect(single(f, 'sku')).toBeUndefined();
    expect(valuesOf(f, 'sku')).toEqual([]);
    expect(valueLabel(f, 'family')).toBe('PTC, PMP');
    expect(valueLabel(f, 'region')).toBe('EU');
    expect(hasMulti(f)).toBe(true);
    expect(hasMulti({ family: ['PTC'], region: ['EU'] })).toBe(false);
    expect(hasMulti({})).toBe(false);
  });
});
