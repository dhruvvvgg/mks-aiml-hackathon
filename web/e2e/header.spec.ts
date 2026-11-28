import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/** The page header: the other sentences are paragraphs under the lede, and the sources are one (i) button beside the title, not a disclosure. */
test.describe('page header', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('the other sentences are further paragraphs of the lede, in its style, across the full content width', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    await expect(page.locator('[data-page-aside], [data-insight-aside]')).toHaveCount(0);
    const paras = page.locator('[data-insight-view] > p');
    expect(await paras.count()).toBeGreaterThan(1);
    const m = await page.evaluate(() => {
      const ps = [...document.querySelectorAll<HTMLElement>('[data-insight-view] > p')];
      const st = ps.map((p) => getComputedStyle(p));
      const lede = (document.querySelector('[data-page-lede]') as HTMLElement).getBoundingClientRect();
      const main = (document.querySelector('main h1') as HTMLElement).getBoundingClientRect();
      return { lh: st.map((x) => x.lineHeight), fs: st.map((x) => x.fontSize), color: st.map((x) => x.color), tops: ps.map((p) => p.getBoundingClientRect().top), ledeW: lede.width, titleLeft: main.left, ledeLeft: lede.left };
    });
    expect(new Set(m.lh).size).toBe(1);
    expect(new Set(m.fs).size).toBe(1);
    expect(new Set(m.color).size).toBe(1);
    // stacked under each other, flush with the title's left edge
    expect(m.tops[1]).toBeGreaterThan(m.tops[0]);
    expect(Math.abs(m.ledeLeft - m.titleLeft)).toBeLessThanOrEqual(1);
  });

  for (const p of PAGES.filter((x) => x.slug !== 'glossary')) {
    test(`${p.slug}: the sources open from an info button beside the title, not from a disclosure`, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      await expect(page.locator('main').getByRole('button', { name: /^Sources$/ })).toHaveCount(0);
      const info = page.locator('header [data-page-sources]').getByRole('button', { name: 'Sources for this page' });
      if ((await page.locator('[data-insight-view]').count()) === 0) return; // a page with no computed sentence has no sources to list
      await expect(info).toHaveCount(1);
      // beside the title: on the title's row, right of the heading
      const h1 = (await page.locator('main h1').first().boundingBox())!;
      const b = (await info.boundingBox())!;
      expect(b.x).toBeGreaterThan(h1.x + h1.width - 1);
      expect(b.y + b.height).toBeGreaterThan(h1.y);
      expect(b.y).toBeLessThan(h1.y + h1.height);
      await info.click();
      const pop = page.getByRole('dialog');
      await expect(pop).toBeVisible();
      await expect(pop).toContainText('Sources');
      expect(await pop.locator('li').count()).toBeGreaterThan(0);
      await page.keyboard.press('Escape');
      await expect(info).toBeFocused();
    });
  }
});
