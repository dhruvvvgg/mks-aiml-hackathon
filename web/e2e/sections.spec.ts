import { expect, test, type Page } from '@playwright/test';
import { settle } from './helpers';

/** The long pages carry a sticky in-page section menu; the short ones (Today, Data download, Glossary) do not. */
const LONG = [
  '/history/data-health/',
  '/history/demand-explorer/',
  '/history/anomalies/',
  '/history/stockouts/',
  '/history/lifecycle/',
  '/forecast/accuracy/',
  '/forecast/lifecycle/',
  '/forecast/p90-exposure/',
  '/forecast/what-if/',
  '/forecast/macro/',
  '/act/exceptions/',
] as const;
const SHORT = ['/', '/act/download/', '/glossary/'] as const;
/** The toolbar is h-toolbar (56 px). */
const TOOLBAR_PX = 56;

const menu = (page: Page) => page.getByRole('navigation', { name: 'On this page' });

/** Wait until the page has stopped scrolling (a smooth scroll takes a few frames). */
async function stillScroll(page: Page) {
  let last = -1;
  await expect
    .poll(async () => {
      const y = await page.evaluate(() => Math.round(window.scrollY));
      const same = y === last;
      last = y;
      return same;
    })
    .toBe(true);
}

test.describe('the section menu at 1440 x 900', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  for (const route of LONG) {
    test(`${route} has a menu whose links all point at a section with a heading`, async ({ page }) => {
      await page.goto(route);
      await settle(page);
      const nav = menu(page);
      await expect(nav).toBeVisible();
      const links = nav.getByRole('link');
      expect(await links.count()).toBeGreaterThanOrEqual(3);
      const hrefs = await links.evaluateAll((as) => as.map((a) => a.getAttribute('href') ?? ''));
      for (const href of hrefs) {
        const id = href.slice(1);
        const target = page.locator(`section[id="${id}"]`);
        await expect(target, href).toHaveCount(1);
        await expect(target.getByRole('heading').first(), `${href} has a heading`).toBeVisible();
      }
    });
  }

  for (const route of SHORT) {
    test(`${route} has no menu`, async ({ page }) => {
      await page.goto(route);
      await settle(page);
      await expect(menu(page)).toHaveCount(0);
    });
  }

  test('the menu sticks under the toolbar once the header has scrolled away, and follows the section being read', async ({ page }) => {
    await page.goto('/history/data-health/');
    await settle(page);
    const nav = menu(page);
    // at the top it sits in the flow, below the page header
    expect((await nav.boundingBox())!.y).toBeGreaterThan(TOOLBAR_PX + 40);
    await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    await stillScroll(page);
    const box = (await nav.boundingBox())!;
    expect(Math.abs(box.y - TOOLBAR_PX), 'the menu is flush under the 56 px toolbar').toBeLessThanOrEqual(1);
    expect(await nav.evaluate((el) => getComputedStyle(el).position)).toBe('sticky');
    // solid ground, no translucency
    expect(await nav.evaluate((el) => getComputedStyle(el).backgroundColor)).toMatch(/^rgb\(/);
    // the last section is the current one at the foot of the page
    const links = nav.getByRole('link');
    const last = links.last();
    await expect(last).toHaveAttribute('aria-current', 'location');
  });

  test('a link scrolls smoothly to its section, which stops below the menu, and writes the hash', async ({ page }) => {
    await page.goto('/forecast/macro/');
    await settle(page);
    const nav = menu(page);
    await nav.getByRole('link', { name: 'Stability' }).click();
    await stillScroll(page);
    expect(new URL(page.url()).hash).toBe('#stability');
    const heading = page.locator('#stability').getByRole('heading', { level: 2 }).first();
    const h = (await heading.boundingBox())!;
    const bar = (await nav.boundingBox())!;
    expect(h.y, 'the heading is not hidden under the menu').toBeGreaterThanOrEqual(bar.y + bar.height - 1);
    expect(h.y, 'the heading is in view').toBeLessThan(400);
    await expect(nav.getByRole('link', { name: 'Stability' })).toHaveAttribute('aria-current', 'location');
    // and a shared link with the hash opens on that section
    await page.goto('/forecast/macro/#tables');
    await settle(page);
    await expect.poll(async () => page.evaluate(() => Math.round(window.scrollY))).toBeGreaterThan(300);
  });
});

test.describe('the section menu at 390 px', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  for (const route of ['/forecast/accuracy/', '/act/exceptions/', '/history/lifecycle/'] as const) {
    test(`${route} never scrolls the page sideways; the menu scrolls inside its own row`, async ({ page }) => {
      await page.goto(route);
      await settle(page);
      const nav = menu(page);
      await expect(nav).toBeVisible();
      const o = await page.evaluate(() => ({ doc: document.documentElement.scrollWidth - document.documentElement.clientWidth, body: document.body.scrollWidth - document.documentElement.clientWidth }));
      expect(o.doc).toBeLessThanOrEqual(0);
      expect(o.body).toBeLessThanOrEqual(0);
      const row = await nav.locator('ul').evaluate((el) => ({ over: el.scrollWidth - el.clientWidth, overflowX: getComputedStyle(el).overflowX }));
      expect(row.overflowX).toBe('auto');
      // the pills are touch sized
      const first = (await nav.getByRole('link').first().boundingBox())!;
      expect(first.height).toBeGreaterThanOrEqual(44);
      // when the row holds more than fits, the same edge shadow as a wide table says so
      if (row.over > 2) await expect(page.getByTestId('section-nav-fade')).toBeVisible();
    });
  }
});
