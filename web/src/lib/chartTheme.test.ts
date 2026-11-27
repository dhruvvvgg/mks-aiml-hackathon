import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { adaptOption, colors, familyColors, familyPalettes, forecastSeam, heatStyle, isMonthAxis, monthAxisLabel, palettes, resolveColor, resolveTokens, typePalettes, type ThemeName } from './chartTheme';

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

const hue = (hex: string) => {
  const [r, g, b] = [0, 1, 2].map((i) => channel(hex, i) / 255);
  const max = Math.max(r, g, b);
  const min = Math.min(r, g, b);
  if (max === min) return null;
  const d = max - min;
  const h = max === r ? ((g - b) / d) % 6 : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return (h * 60 + 360) % 360;
};

describe.each(['light', 'dark'] as const)('%s family colours', (theme) => {
  it('HYD is not purple (hue outside 250 to 330) and keeps 3:1 on the surface', () => {
    const hyd = familyPalettes[theme].HYD;
    const h = hue(hyd);
    expect(h === null || h < 250 || h > 330, `${hyd} hue ${h}`).toBe(true);
    expect(ratio(hexLum(hyd), hexLum(palettes[theme].surface))).toBeGreaterThanOrEqual(3);
  });
  it('no family colour is purple', () => {
    Object.entries(familyPalettes[theme]).forEach(([f, hex]) => {
      const h = hue(hex);
      expect(h === null || h < 250 || h > 330, `${f} ${hex}`).toBe(true);
    });
  });
});

const lab = (hex: string) => {
  const f = (t: number) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
  const [r, g, b] = [0, 1, 2].map((i) => lin(channel(hex, i)));
  const x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047;
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883;
  return [116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))];
};
const distance = (a: string, b: string) => Math.hypot(...lab(a).map((v, i) => v - lab(b)[i]));
const purple = (hex: string) => {
  const h = hue(hex);
  return h !== null && h >= 250 && h <= 310; // violet and indigo; wine and pink sit above this
};

describe.each(['light', 'dark'] as const)('%s distinct colours', (theme) => {
  it('the seven family colours are far apart and none is near risk red', () => {
    const fam = Object.entries(familyPalettes[theme]);
    fam.forEach(([a, ha]) => {
      expect(distance(ha, palettes[theme].risk), `${a} against risk`).toBeGreaterThanOrEqual(30);
      fam.forEach(([b, hb]) => {
        if (a < b) expect(distance(ha, hb), `${a} against ${b}`).toBeGreaterThanOrEqual(26);
      });
    });
  });
  it('no flagged-point type colour is purple or indigo', () => {
    typePalettes[theme].forEach((hex, i) => expect(purple(hex), `type ${i} ${hex}`).toBe(false));
  });
});

describe('month axis', () => {
  const short = ['2026-11', '2026-12', '2027-01', '2027-02', '2027-03', '2027-04', '2027-05', '2027-06', '2027-07', '2027-08', '2027-09', '2027-10', '2027-11'];
  it('recognises month categories only', () => {
    expect(isMonthAxis(short)).toBe(true);
    expect(isMonthAxis(['0.0% to 20.0%', 'No fixed cycle'])).toBe(false);
  });
  it('a short range labels every sixth month as "Mon YYYY"', () => {
    const f = monthAxisLabel(short).formatter;
    expect(f('2026-11', 0)).toBe('Nov 2026');
    expect(f('2026-12', 1)).toBe('');
    expect(f('2027-05', 6)).toBe('May 2027');
  });
  it('a long range shows the year at each January', () => {
    const long = Array.from({ length: 48 }, (_, i) => `${2023 + Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, '0')}`);
    const f = monthAxisLabel(long).formatter;
    expect(f('2024-01', 12)).toBe('2024');
    expect(f('2024-02', 13)).toBe('');
  });
});

describe('adaptOption', () => {
  const line = (name: string, data: (number | null)[], extra = {}) => ({ type: 'line', name, data, lineStyle: { color: colors.history }, ...extra });
  const months = ['2026-09', '2026-10', '2026-11', '2026-12'];
  it('keeps a compact legend row above the plot instead of labelling line ends in a right gutter', () => {
    const opt = { legend: { data: ['A', 'B'] }, grid: { top: 64 }, xAxis: { type: 'category', data: months }, series: [line('A', [1, 2, null, null]), line('B', [null, null, 3, 4])] };
    const { option } = adaptOption(opt, 800, 300) as { option: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(option.legend.show).not.toBe(false);
    expect(option.series[0].endLabel).toBeUndefined();
    expect(option.series[1].endLabel).toBeUndefined();
    // the plot starts right under one legend row, and runs close to the right edge
    expect(option.grid.top).toBeLessThan(64);
    expect(option.grid.right).toBeLessThanOrEqual(24);
  });
  it('gives a wrapping legend more room above the plot', () => {
    const names = ['A long series name', 'Another long series name', 'A third long series name', 'A fourth long series name'];
    const opt = { legend: { data: names }, grid: { top: 40 }, xAxis: { type: 'category', data: months }, series: names.map((n) => line(n, [1, 2, 3, 4])) };
    const narrow = adaptOption(opt, 300, 300) as { option: any; extra: number }; // eslint-disable-line @typescript-eslint/no-explicit-any
    const wide = adaptOption(opt, 1200, 300) as { option: any; extra: number }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(narrow.option.grid.top).toBeGreaterThan(wide.option.grid.top);
    expect(narrow.extra).toBeGreaterThan(0);
    expect(wide.option.legend.show).not.toBe(false);
  });
  it('never rotates category labels: it wraps them inside their slot', () => {
    const cats = ['0.0% to 20.0%', '20.0% to 40.0%', 'No fixed cycle', 'Every two months'];
    const opt = { xAxis: { type: 'category', data: cats, axisLabel: { rotate: 45 } }, series: [{ type: 'bar', data: [1, 2, 3, 4] }] };
    const { option } = adaptOption(opt, 300, 200) as { option: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(option.xAxis.axisLabel.rotate).toBe(0);
    expect(option.xAxis.axisLabel.overflow).toBe('break');
    expect(option.xAxis.axisLabel.width).toBeGreaterThan(0);
    expect(option.xAxis.triggerEvent).toBe(true);
  });
  it('keeps the month axis clear of a clipped last label', () => {
    const opt = { grid: { right: 8 }, xAxis: { type: 'category', data: months }, series: [line('A', [1, 2, 3, 4])] };
    const { option } = adaptOption(opt, 900, 300) as { option: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(option.grid.right).toBeGreaterThanOrEqual(20);
    expect(option.grid.right).toBeLessThanOrEqual(24);
  });
  it('drops the seam label when the hatched field is too narrow for it, and keeps the line and hatch', () => {
    const many = Array.from({ length: 48 }, (_, i) => `${2023 + Math.floor(i / 12)}-${String((i % 12) + 1).padStart(2, '0')}`);
    const opt = { xAxis: { type: 'category', data: many }, series: [{ type: 'line', data: many.map(() => 1), ...forecastSeam('2026-11', '2026-12') }] };
    const { option } = adaptOption(opt, 390, 300) as { option: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(option.series[0].markArea.label.show).toBe(false);
    expect(option.series[0].markLine).toBeDefined();
    const wide = adaptOption({ ...opt, series: [{ type: 'line', data: many.map(() => 1), ...forecastSeam('2026-01', '2026-12') }] }, 1200, 300) as { option: any }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(wide.option.series[0].markArea.label.show).toBe(true);
  });
  it('wraps long horizontal-bar labels and gives each wrapped row room', () => {
    const cats = ['product manager at the customer', 'Sales', 'Ops'];
    const opt = { grid: { top: 16 }, xAxis: { type: 'value' }, yAxis: { type: 'category', data: cats }, series: [{ type: 'bar', data: [3, 2, 1] }] };
    const { option, extra } = adaptOption(opt, 390, 100) as { option: any; extra: number }; // eslint-disable-line @typescript-eslint/no-explicit-any
    expect(option.yAxis.axisLabel.overflow).toBe('break');
    expect(extra).toBeGreaterThan(0);
  });
  it('sets the seam label horizontally inside the hatched field, not along the line', () => {
    const seam = forecastSeam('2026-11', '2028-05');
    expect(seam.markLine.label.show).toBe(false);
    expect(seam.markArea.label.show).toBe(true);
    expect(seam.markArea.label.formatter).toBe('Forecast starts');
    expect(seam.markArea.label.position).toBe('insideTopLeft');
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
