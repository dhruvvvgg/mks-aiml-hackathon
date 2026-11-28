import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/** The page header: the right-hand text spans the whole header from the title's top, and the sources are one (i) button beside the title, not a disclosure. */
test.describe('page header', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('the aside spans the whole header: its top is the title top, its bottom the lede block bottom', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    const aside = page.locator('[data-insight-aside] > p').first();
    await expect(aside).toBeVisible();
    const m = await page.evaluate(() => {
      const r = (sel: string) => (document.querySelector(sel) as HTMLElement).getBoundingClientRect();
      const title = r('main h1');
      const left = r('[data-page-lede]');
      const right = r('[data-page-aside]');
      const block = r('[data-insight-aside]');
      const lede = r('[data-insight-view] > p');
      const first = r('[data-insight-aside] > p');
      return { title: title.top, left: left.bottom, right: right.bottom, rightTop: right.top, blockTop: block.top, blockBottom: block.bottom, ledeTop: lede.top, firstTop: first.top };
    });
    expect(Math.abs(m.rightTop - m.title), `aside top ${m.rightTop}, title top ${m.title}`).toBeLessThanOrEqual(2);
    expect(Math.abs(m.blockTop - m.title), `aside text block top ${m.blockTop}, title top ${m.title}`).toBeLessThanOrEqual(2);
    expect(Math.abs(m.firstTop - m.title), `first aside line top ${m.firstTop}`).toBeLessThanOrEqual(2);
    // equal-height blocks: the right column ends where the left one does (never lower)
    expect(m.right, `aside bottom ${m.right}, left column bottom ${m.left}`).toBeLessThanOrEqual(m.left + 1);
    expect(Math.abs(m.right - m.left)).toBeLessThanOrEqual(1);
    expect(m.blockBottom).toBeLessThanOrEqual(m.left + 1);
    // the lede still sits under the title
    expect(m.ledeTop).toBeGreaterThan(m.title);
  });

  test('the aside and the lede share a type size and a line height', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    const m = await page.evaluate(() => {
      const ls = getComputedStyle(document.querySelector('[data-insight-view] > p') as HTMLElement);
      const as = getComputedStyle(document.querySelector('[data-insight-aside] > p') as HTMLElement);
      return { lh: ls.lineHeight, ah: as.lineHeight, lf: ls.fontSize, af: as.fontSize };
    });
    expect(m.lh).toBe(m.ah);
    expect(m.lf).toBe(m.af);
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
