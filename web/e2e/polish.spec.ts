import { expect, test } from '@playwright/test';
import { settle } from './helpers';

/** Card descriptions, the flagged-points list, the launch-pair card and the end-of-life caption. */
test.describe('card text and lists', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('no card description is cut off: none is ellipsised or clipped, and at most two lines', async ({ page }) => {
    for (const path of ['/history/lifecycle/', '/forecast/lifecycle/', '/history/anomalies/', '/']) {
      await page.goto(path);
      await settle(page);
      const bad = await page.evaluate(() =>
        [...document.querySelectorAll<HTMLElement>('[data-panel-description]')]
          .map((p) => {
            const cs = getComputedStyle(p);
            const line = parseFloat(cs.lineHeight);
            return { text: p.textContent, ellipsis: cs.textOverflow === 'ellipsis', clipped: p.scrollWidth > p.clientWidth || p.scrollHeight > p.clientHeight + 1, lines: Math.round(p.getBoundingClientRect().height / line) };
          })
          .filter((d) => d.ellipsis || d.clipped || d.lines > 2),
      );
      expect(bad, path).toEqual([]);
    }
  });

  test('cards in one row reserve the same description height: their content blocks start level', async ({ page }) => {
    await page.goto('/forecast/lifecycle/');
    await settle(page);
    const tops = await page.evaluate(() => {
      const grid = [...document.querySelectorAll<HTMLElement>('[data-card-grid][data-cols="three"]')].find((g) => g.querySelector('h2')?.textContent === 'End-of-life run-downs')!;
      return [...grid.children].map((c) => c.querySelector('header')!.getBoundingClientRect().height);
    });
    expect(Math.max(...tops) - Math.min(...tops)).toBeLessThanOrEqual(1);
  });

  test('Largest flagged points: uniform rows, formatted changes, sentence case', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    const card = page.locator('section[data-panel]').filter({ has: page.getByRole('heading', { name: 'Largest flagged points' }) });
    const m = await card.evaluate((el) => {
      const rows = [...el.querySelectorAll<HTMLElement>('ol > li')];
      const box = (n: Element) => n.getBoundingClientRect();
      const desc = box(el.querySelector('[data-panel-description]')!);
      const card = box(el);
      const firstText = box(rows[0].querySelector('span.text-body')!);
      const lastText = box(rows[rows.length - 1].querySelector('span.text-footnote')!);
      return {
        heights: rows.map((r) => Math.round(box(r).height)),
        ranks: rows.map((r) => Math.round(box(r.firstElementChild!.firstElementChild!).left)),
        titles: rows.map((r) => Math.round(box(r.querySelector('span.text-body')!).left)),
        values: rows.map((r) => Math.round(box(r.querySelector('span.tabular-nums')!).right)),
        text: rows.map((r) => r.textContent ?? ''),
        titleText: rows.map((r) => r.querySelector('span.text-body')?.textContent ?? ''),
        above: firstText.top - desc.bottom,
        below: card.bottom - lastText.bottom,
      };
    });
    expect(new Set(m.heights).size, `row heights ${m.heights}`).toBe(1);
    expect(new Set(m.ranks).size).toBe(1);
    expect(new Set(m.titles).size).toBe(1);
    expect(new Set(m.values).size).toBe(1);
    expect(Math.abs(m.above - m.below), 'space between the description and the first row, and between the last row and the card edge').toBeLessThanOrEqual(1);
    for (const t of m.text) expect(t).not.toMatch(/\d\.0\b|->/);
    expect(m.text.join(' ')).toMatch(/\d,\d{3} → \d/);
    for (const t of m.titleText) expect(t.charAt(0)).toBe(t.charAt(0).toUpperCase());
  });

  test('the launch-pair card: the full pair shows, the markers and the legend never collide, the two lines differ in colour', async ({ page }) => {
    await page.goto('/history/lifecycle/');
    await settle(page);
    const card = page.locator('section[data-panel]').filter({ has: page.getByRole('heading', { name: 'A launch that replaced another SKU' }) });
    await card.scrollIntoViewIfNeeded();
    const select = card.locator('select');
    await expect(select).toHaveCount(1);
    const m = await select.evaluate((el: HTMLSelectElement) => {
      const cs = getComputedStyle(el);
      const c = document.createElement('canvas').getContext('2d')!;
      c.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      const widest = Math.max(...[...el.options].map((o) => c.measureText(o.text).width));
      const r = el.getBoundingClientRect();
      const panel = el.closest('section')!.getBoundingClientRect();
      return { room: r.width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), widest, right: r.right, panelRight: panel.right };
    });
    expect(m.room, 'the select is wide enough for its longest option').toBeGreaterThanOrEqual(m.widest + 24);
    expect(m.right).toBeLessThanOrEqual(m.panelRight);
    // the predecessor and the successor are drawn in two clearly different colours (read from the legend's swatches)
    const colours = await card.locator('[data-chart-legend] li span[aria-hidden]').evaluateAll((els) => els.map((e) => getComputedStyle(e).backgroundColor));
    expect(colours).toHaveLength(2);
    expect(colours[0]).not.toBe(colours[1]);
    // the Pair row sits above the legend, on its own row
    const rows = await card.evaluate((el) => ({ select: el.querySelector('select')!.getBoundingClientRect().bottom, legend: el.querySelector('[data-chart-legend]')!.getBoundingClientRect().top }));
    expect(rows.legend).toBeGreaterThanOrEqual(rows.select);
  });

  test('End-of-life run-downs has a short caption under its chart, with no figure in it', async ({ page }) => {
    await page.goto('/forecast/lifecycle/');
    await settle(page);
    const card = page.locator('[data-card-grid] > section[data-panel]').filter({ has: page.getByRole('heading', { name: 'End-of-life run-downs' }) });
    const foot = card.locator('[data-panel-footer]');
    await expect(foot).toHaveCount(1);
    const text = (await foot.textContent())!;
    expect(text).toMatch(/dashed/i);
    expect(text).not.toMatch(/\b\d+([.,]\d+)?\b/);
    const m = await card.evaluate((el) => {
      const chart = el.querySelector('[data-chart-box]')!.getBoundingClientRect();
      const f = el.querySelector('[data-panel-footer]')!.getBoundingClientRect();
      return { chartBottom: chart.bottom, footTop: f.top };
    });
    expect(m.footTop).toBeGreaterThanOrEqual(m.chartBottom);
  });
});
