/**
 * The placement maths of <Masonry>, kept free of React and the DOM so it can be tested on numbers.
 *
 * Cards are placed in source order, each into the column that is shortest at that moment (the leftmost on a tie), so the
 * columns balance by placement. A card is never stretched: it keeps the height it was measured at, every column starts
 * at y = 0, and a column simply ends where its last card ends.
 */

export interface MasonryPreset {
  readonly name: string;
  /** The narrowest Masonry width, px, this preset applies to. */
  readonly minWidth: number;
  readonly columns: number;
  /** px between cards, across and down. */
  readonly gap: number;
}

export interface Placement {
  column: number;
  /** px from the left edge and the top edge of the Masonry. */
  x: number;
  y: number;
  /** The card's width: the column's width. */
  width: number;
}

export interface MasonryLayout {
  columns: number;
  gap: number;
  columnWidth: number;
  items: Placement[];
  /** The Masonry's own height: the end of its tallest column. */
  height: number;
}

/** The preset for a width: the one with the largest minWidth that is not wider than it (presets may come in any order). */
export function pickPreset<P extends MasonryPreset>(width: number, presets: readonly P[]): P {
  let best = presets[0];
  for (const p of presets) if (p.minWidth <= width && p.minWidth >= best.minWidth) best = p;
  return best;
}

/** Places cards of the given heights, in order, into `preset.columns` columns across `width` px. */
export function layoutMasonry(heights: readonly number[], width: number, preset: Pick<MasonryPreset, 'columns' | 'gap'>): MasonryLayout {
  const { columns, gap } = preset;
  const columnWidth = Math.max(0, Math.floor((width - gap * (columns - 1)) / columns));
  const ends = new Array<number>(columns).fill(0);
  const items = heights.map((raw): Placement => {
    const h = Number.isFinite(raw) && raw > 0 ? raw : 0;
    let column = 0;
    for (let c = 1; c < columns; c += 1) if (ends[c] < ends[column]) column = c;
    const y = ends[column];
    ends[column] = y + h + gap;
    return { column, x: column * (columnWidth + gap), y, width: columnWidth };
  });
  const tallest = Math.max(...ends);
  return { columns, gap, columnWidth, items, height: heights.length === 0 ? 0 : Math.max(0, tallest - gap) };
}
