import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/**
 * The state of a chart before anyone touches it. ECharts appends an empty, unstyled tooltip element to every chart at start-up and only
 * styles and hides it on the first hover; the shared tooltip rule (a ring and a shadow, globals.css) used to draw on that empty box, a
 * stray 2 px line along the bottom edge of every chart that vanished after the first hover. A chart must look the same before and after
 * a hover, and its canvas must be exactly as large as its container.
 */
test.describe('charts before any hover', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  for (const p of PAGES) {
    test(`${p.slug}: no empty tooltip draws a line, and every canvas fills its box`, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      const problems = await page.evaluate(() => {
        const out: string[] = [];
        document.querySelectorAll<HTMLElement>('.chart-tooltip').forEach((t) => {
          const cs = getComputedStyle(t);
          const shown = cs.display !== 'none' && cs.visibility !== 'hidden' && t.textContent !== '';
          if (!shown && cs.boxShadow !== 'none') out.push(`an empty tooltip draws a shadow or ring (${cs.boxShadow.slice(0, 60)})`);
        });
        document.querySelectorAll<HTMLElement>('[role="img"][data-chart-box]').forEach((box) => {
          const canvas = box.querySelector('canvas');
          if (!canvas) return;
          const b = box.getBoundingClientRect();
          const c = canvas.getBoundingClientRect();
          const name = box.getAttribute('aria-label') ?? 'chart';
          if (Math.abs(c.width - b.width) > 1 || Math.abs(c.height - b.height) > 1) out.push(`${name}: canvas ${c.width}x${c.height}, box ${b.width}x${b.height}`);
          if (box.querySelector('[data-skeleton]')) out.push(`${name}: the loading frame is still there`);
        });
        return out;
      });
      expect(problems).toEqual([]);
    });
  }

  test('a hover changes nothing at the edges of the chart: the strip under the plot is the card colour before and after', async ({ page }) => {
    await page.goto('/history/demand-explorer/');
    await settle(page);
    const card = page.locator('section[data-panel]').filter({ has: page.getByRole('heading', { name: 'Order cycle' }) });
    await card.scrollIntoViewIfNeeded();
    const box = (await card.locator('[role="img"][data-chart-box]').boundingBox())!;
    // the two rows of pixels at the bottom edge of the chart box, read from a screenshot, across its middle
    const strip = async () => {
      const png = await page.screenshot({ clip: { x: box.x + 8, y: box.y + box.height - 2, width: box.width - 16, height: 4 } });
      return png.toString('base64');
    };
    const before = await strip();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.move(box.x + box.width / 2 + 2, box.y + box.height / 2 + 2);
    await page.mouse.move(2, 2);
    await page.waitForTimeout(300);
    expect(await strip()).toBe(before);
  });
});
