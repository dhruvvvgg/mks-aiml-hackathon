import { describe, expect, it } from 'vitest';
import { layoutMasonry, pickPreset, type MasonryPreset } from './masonry';

const presets: MasonryPreset[] = [
  { name: 'base', minWidth: 0, columns: 1, gap: 16 },
  { name: 'md', minWidth: 640, columns: 2, gap: 20 },
  { name: 'xl', minWidth: 1100, columns: 3, gap: 20 },
];

describe('pickPreset', () => {
  it('takes the widest preset that fits, whatever the order they are listed in', () => {
    expect(pickPreset(320, presets).name).toBe('base');
    expect(pickPreset(639, presets).name).toBe('base');
    expect(pickPreset(640, presets).name).toBe('md');
    expect(pickPreset(1099, presets).name).toBe('md');
    expect(pickPreset(1100, presets).name).toBe('xl');
    expect(pickPreset(1100, [...presets].reverse()).name).toBe('xl');
  });
});

describe('layoutMasonry', () => {
  const two = { columns: 2, gap: 20 };

  it('puts each card in the shortest column, the leftmost on a tie', () => {
    const l = layoutMasonry([100, 300, 100, 100, 100], 620, two);
    // card 3 lands under card 1 (120 < 320), card 4 under card 3 (240 < 320), and card 5 under card 4 (360 > 320, so column 1)
    expect(l.items.map((i) => i.column)).toEqual([0, 1, 0, 0, 1]);
  });

  it('starts every column at the top and never leaves a gap but the gutter', () => {
    const l = layoutMasonry([80, 200, 50, 50], 620, two);
    expect(l.items[0].y).toBe(0);
    expect(l.items[1].y).toBe(0);
    expect(l.items[2].y).toBe(80 + 20);
    expect(l.items[3].y).toBe(80 + 20 + 50 + 20);
  });

  it('keeps each card its own height: the layout never asks for one to be taller', () => {
    const heights = [56, 400, 120, 56, 240];
    const l = layoutMasonry(heights, 1000, { columns: 3, gap: 20 });
    // the height of the whole is the tallest column's end, so a column is never padded to match its neighbours
    const ends = [0, 1, 2].map((c) => Math.max(0, ...l.items.map((p, i) => (p.column === c ? p.y + heights[i] : 0))));
    expect(l.height).toBe(Math.max(...ends));
    expect(Math.min(...ends)).toBeLessThan(l.height);
  });

  it('a collapsed card (header height only) frees the room below it for the next card', () => {
    const open = layoutMasonry([300, 300, 200], 620, two);
    const collapsed = layoutMasonry([56, 300, 200], 620, two);
    expect(open.items[2].column).toBe(0);
    expect(open.items[2].y).toBe(320);
    expect(collapsed.items[2].column).toBe(0);
    expect(collapsed.items[2].y).toBe(76);
    expect(collapsed.height).toBeLessThan(open.height);
  });

  it('sizes columns from the width and the gap, and places x from the column index', () => {
    const l = layoutMasonry([10, 10, 10], 1000, { columns: 3, gap: 20 });
    expect(l.columnWidth).toBe(320);
    expect(l.items.map((i) => i.x)).toEqual([0, 340, 680]);
    expect(l.items.every((i) => i.width === 320)).toBe(true);
  });

  it('one column stacks cards in order', () => {
    const l = layoutMasonry([100, 50, 70], 360, { columns: 1, gap: 16 });
    expect(l.items.map((i) => i.y)).toEqual([0, 116, 182]);
    expect(l.height).toBe(100 + 16 + 50 + 16 + 70);
  });

  it('is empty-safe and treats an unmeasured card as zero tall', () => {
    expect(layoutMasonry([], 600, two).height).toBe(0);
    const l = layoutMasonry([Number.NaN, 100], 600, two);
    expect(l.items[0].y).toBe(0);
    expect(l.items[1].column).toBe(1);
  });

  it('balances equal cards evenly', () => {
    const l = layoutMasonry(new Array(9).fill(100), 1000, { columns: 3, gap: 20 });
    const counts = [0, 1, 2].map((c) => l.items.filter((i) => i.column === c).length);
    expect(counts).toEqual([3, 3, 3]);
  });
});
