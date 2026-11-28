import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/** The page header: the right-hand text starts level with the lede, and the sources are one (i) button beside the title, not a disclosure. */
test.describe('page header', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('the aside text and the lede start on the same line and share a baseline grid', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    const lede = page.locator('[data-insight-view] > p').first();
    const aside = page.locator('[data-insight-aside] > p').first();
    await expect(aside).toBeVisible();
    const m = await page.evaluate(() => {
      const l = document.querySelector('[data-insight-view] > p') as HTMLElement;
      const a = document.querySelector('[data-insight-aside] > p') as HTMLElement;
      const ls = getComputedStyle(l);
      const as = getComputedStyle(a);
      return { lt: l.getBoundingClientRect().top, at: a.getBoundingClientRect().top, lh: ls.lineHeight, ah: as.lineHeight, lf: ls.fontSize, af: as.fontSize };
    });
    expect(Math.abs(m.lt - m.at), `lede top ${m.lt}, aside top ${m.at}`).toBeLessThanOrEqual(1);
    expect(m.lh).toBe(m.ah);
    expect(m.lf).toBe(m.af);
    await expect(lede).toBeVisible();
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
