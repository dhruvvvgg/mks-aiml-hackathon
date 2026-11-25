import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { colors, familyColors, familyPalettes, heatStyle, palettes, resolveColor, resolveTokens, typePalettes, type ThemeName } from './chartTheme';

const css = readFileSync(new URL('../app/globals.css', import.meta.url), 'utf8');

/** Custom properties declared in the first block that starts with `selector {`. */
function vars(selector: string): Record<string, string> {
  const at = css.indexOf(`${selector} {`);
  expect(at).toBeGreaterThanOrEqual(0);
  const body = css.slice(css.indexOf('{', at) + 1, css.indexOf('}', at));
  const out: Record<string, string> = {};
  for (const m of body.matchAll(/(--[a-z0-9-]+):\s*([^;]+);/g)) out[m[1]] = m[2].trim();
  return out;
}

const kebab = (k: string) => `--${k.replace(/([A-Z]|\d+)/g, (m) => `-${m.toLowerCase()}`)}`;
const blocks: Record<ThemeName, Record<string, string>> = {
  light: vars(':root'),
  dark: vars(":root[data-theme='dark']"),
};
const system = vars(":root:not([data-theme='light'])");

const channel = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
const lin = (v: number) => ((v / 255) <= 0.04045 ? v / 255 / 12.92 : ((v / 255 + 0.055) / 1.055) ** 2.4);
const lum = (rgb: number[]) => 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
const ratio = (a: number, b: number) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
const hexLum = (h: string) => lum([0, 1, 2].map((i) => channel(h, i)));

describe.each(['light', 'dark'] as const)('%s theme', (theme) => {
  it('chartTheme.ts and globals.css hold the same values', () => {
    const css = blocks[theme];
    (Object.keys(palettes[theme]) as (keyof (typeof palettes)['light'])[]).forEach((k) => {
      expect(css[kebab(k)]?.toLowerCase(), k).toBe(palettes[theme][k].toLowerCase());
    });
    Object.entries(familyPalettes[theme]).forEach(([f, v]) => expect(css[`--fam-${f.toLowerCase()}`]?.toLowerCase(), f).toBe(v.toLowerCase()));
    typePalettes[theme].forEach((v, i) => expect(css[`--type-${i}`]?.toLowerCase(), `type ${i}`).toBe(v.toLowerCase()));
  });

  it('families and flagged-point types reach 3:1 on the surface', () => {
    const surface = hexLum(palettes[theme].surface);
    [...Object.values(familyPalettes[theme]), ...typePalettes[theme]].forEach((h) => expect(ratio(hexLum(h), surface), h).toBeGreaterThanOrEqual(3));
  });

  it('text tokens reach 4.5:1 on paper and surface', () => {
    const p = palettes[theme];
    [p.ink, p.ink2].forEach((h) => [p.paper, p.surface].forEach((bg) => expect(ratio(hexLum(h), hexLum(bg)), `${h} on ${bg}`).toBeGreaterThanOrEqual(4.5)));
  });

  it('heat cells reach 4.5:1 text contrast at every strength', () => {
    const p = palettes[theme];
    [colors.history, colors.risk].forEach((c) => {
      for (let i = 0; i <= 100; i += 1) {
        const h = heatStyle(c, i / 100, theme);
        const m = /color-mix\(in srgb, (#[0-9A-Fa-f]{6}) (\d+)%, (#[0-9A-Fa-f]{6})\)/.exec(h.background);
        expect(m, h.background).not.toBeNull();
        const s = Number(m![2]) / 100;
        const bg = [0, 1, 2].map((k) => Math.round(channel(m![1], k) * s + channel(m![3], k) * (1 - s))); // the browser stores whole channels
        expect(m![3].toLowerCase()).toBe(p.surface.toLowerCase());
        expect(ratio(lum(bg), hexLum(h.color))).toBeGreaterThanOrEqual(4.5);
      }
    });
  });
});

it('the system dark block matches the explicit dark block', () => {
  expect(system).toEqual(blocks.dark);
});

describe('resolveTokens', () => {
  it('swaps variable references for the theme colour and leaves other values alone', () => {
    const pattern = { image: {}, repeat: 'repeat' };
    const option = { color: colors.history, nested: [{ c: colors.risk, n: 3 }], border: `1px solid ${colors.rule}`, p: pattern, f: familyColors.BSS };
    const dark = resolveTokens(option, 'dark');
    expect(dark.color).toBe(palettes.dark.history);
    expect(dark.nested[0]).toEqual({ c: palettes.dark.risk, n: 3 });
    expect(dark.border).toBe(`1px solid ${palettes.dark.rule}`);
    expect(dark.p).toBe(pattern);
    expect(dark.f).toBe(familyPalettes.dark.BSS);
    expect(resolveColor(colors.history, 'light')).toBe(palettes.light.history);
  });
  it('returns the same object when nothing needs resolving', () => {
    const plain = { a: [1, 2, 3], b: 'x' };
    expect(resolveTokens(plain, 'dark')).toBe(plain);
  });
});
