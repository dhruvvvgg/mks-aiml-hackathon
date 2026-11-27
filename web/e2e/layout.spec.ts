import { expect, test, type Page } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/**
 * The shell never overflows: no sideways scroll on the page or in the sidebar, the toolbar is one row, and a collapsed
 * card is exactly as tall as its header (no leftover background, no reserved height).
 */
const WIDTHS = [1440, 1024, 768, 390] as const;
const ROUTES = ['/', '/history/demand-explorer/', '/forecast/accuracy/', '/act/exceptions/'] as const;
/** The toolbar is h-toolbar (56 px). */
const TOOLBAR_PX = 56;

async function overflow(page: Page) {
  return page.evaluate(() => ({
    doc: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    body: document.body.scrollWidth - document.documentElement.clientWidth,
  }));
}

for (const width of WIDTHS) {
  test.describe(`at ${width}px`, () => {
    test.use({ viewport: { width, height: 900 } });

    for (const route of ROUTES) {
      test(`${route} has no sideways scroll and a one-row toolbar`, async ({ page }) => {
        await page.goto(route);
        await settle(page);
        const o = await overflow(page);
        expect(o.doc, 'document scrolls sideways').toBeLessThanOrEqual(0);
        expect(o.body, 'body scrolls sideways').toBeLessThanOrEqual(0);

        const bar = page.locator('[data-toolbar]');
        await expect(bar).toBeVisible();
        const box = (await bar.boundingBox())!;
        expect(box.height).toBeLessThanOrEqual(TOOLBAR_PX + 2);
        // every control sits inside the bar, on its single row
        const rows = await bar.evaluate((el) => {
          const bar = el.getBoundingClientRect();
          const out: { name: string; top: number; bottom: number; right: number }[] = [];
          el.querySelectorAll<HTMLElement>('button, [role="combobox"], p').forEach((n) => {
            const r = n.getBoundingClientRect();
            if (r.width === 0 || getComputedStyle(n).visibility === 'hidden') return;
            out.push({ name: (n.getAttribute('aria-label') ?? n.textContent ?? '').trim().slice(0, 30), top: r.top - bar.top, bottom: r.bottom - bar.top, right: r.right });
          });
          return { out, scroll: el.scrollWidth - el.clientWidth, barHeight: bar.height };
        });
        expect(rows.scroll, 'toolbar scrolls sideways').toBeLessThanOrEqual(0);
        for (const c of rows.out) {
          expect(c.top, `${c.name} top`).toBeGreaterThanOrEqual(-1);
          expect(c.bottom, `${c.name} bottom`).toBeLessThanOrEqual(rows.barHeight + 1);
          expect(c.right, `${c.name} right edge`).toBeLessThanOrEqual(width + 1);
        }

        // five pop-up buttons when they fit, otherwise one Filters button
        const combos = await page.getByRole('combobox', { name: /^(Family|SKU|Region|Channel|Customer):/ }).count();
        const folded = await page.getByRole('button', { name: /^Filters/ }).count();
        expect(combos === 5 || (combos === 0 && folded === 1), `combos ${combos}, Filters buttons ${folded}`).toBe(true);
      });
    }

    test('the sidebar never scrolls sideways and never clips a label', async ({ page }) => {
      await page.goto('/history/data-health/');
      await settle(page);
      if (width < 768) {
        await page.getByRole('button', { name: 'Open menu' }).click();
        const dialog = page.getByRole('dialog');
        await expect(dialog).toBeVisible();
        const sheet = await dialog.evaluate((el) => {
          const n = el.querySelector<HTMLElement>('.overflow-y-auto')!;
          return { over: n.scrollWidth - n.clientWidth, clipped: [...el.querySelectorAll<HTMLElement>('nav a span.truncate')].filter((s) => s.scrollWidth > s.clientWidth).map((s) => s.textContent) };
        });
        expect(sheet.over).toBeLessThanOrEqual(0);
        expect(sheet.clipped).toEqual([]);
        return;
      }
      const side = await page.locator('aside').evaluate((el) => {
        const n = el.querySelector<HTMLElement>('[data-sidebar-scroll]')!;
        return {
          over: n.scrollWidth - n.clientWidth,
          width: el.getBoundingClientRect().width,
          clipped: [...el.querySelectorAll<HTMLElement>('nav a span.truncate')].filter((s) => getComputedStyle(s).position !== 'absolute' && s.clientWidth > 0 && s.scrollWidth > s.clientWidth).map((s) => s.textContent),
        };
      });
      expect(side.over).toBeLessThanOrEqual(0);
      expect(side.clipped, 'labels cut off').toEqual([]);
      // 240 px from lg, an icon rail below it
      expect(side.width).toBeCloseTo(width >= 1024 ? 240 : 64, 0);
    });
  });
}

test.describe('collapsible cards', () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test('a collapsed card is as tall as its header, and opens again', async ({ page }) => {
    // the drill-down card of the demand explorer is open on load (most collapsible cards start closed)
    await page.goto('/history/demand-explorer/');
    await settle(page);
    const card = page.locator('section[data-panel][data-open]').filter({ has: page.getByRole('heading', { name: /^Drill into|^Customers in this series/ }) });
    const toggle = card.locator('> header button[aria-expanded]').first();
    const openHeight = (await card.boundingBox())!.height;
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'false');
    // the height animates over the motion duration; wait for it to settle
    await expect.poll(async () => (await card.boundingBox())!.height, { timeout: 5000 }).toBeLessThan(openHeight);
    await page.waitForTimeout(400);
    const header = (await card.locator('> header').boundingBox())!;
    const closed = (await card.boundingBox())!;
    expect(Math.abs(closed.height - header.height), `card ${closed.height}, header ${header.height}`).toBeLessThanOrEqual(2);
    await toggle.click();
    await expect(toggle).toHaveAttribute('aria-expanded', 'true');
    await expect.poll(async () => Math.round((await card.boundingBox())!.height), { timeout: 5000 }).toBe(Math.round(openHeight));
  });
});

/** On every page: each collapsible card is exactly its header when closed, and a Masonry card is never taller than its content. */
test.describe('every page, cards at 1440px', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  for (const p of PAGES) {
    test(`${p.slug}: each collapsible card closes to exactly its header`, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      const cards = page.locator('section[data-panel][data-open]');
      const n = await cards.count();
      for (let i = 0; i < n; i++) {
        const card = cards.nth(i);
        const toggle = card.locator('> header button[aria-expanded]').first();
        const name = ((await card.locator('> header h2').first().textContent()) ?? `card ${i}`).trim();
        const settled = async () => {
          const h = async () => Math.round((await card.boundingBox())!.height);
          let last = await h();
          for (let k = 0; k < 20; k++) {
            await page.waitForTimeout(100);
            const now = await h();
            if (now === last && k > 2) return;
            last = now;
          }
        };
        // closed: the card is its header; opened and closed again: the same
        if ((await toggle.getAttribute('aria-expanded')) === 'false') {
          await settled();
          await expectHeaderHeight(card, `${name} (closed on load)`);
          await toggle.click();
          await expect(toggle).toHaveAttribute('aria-expanded', 'true');
          await settled();
          expect((await card.boundingBox())!.height, `${name} opened`).toBeGreaterThan((await card.locator('> header').boundingBox())!.height + 8);
        }
        await toggle.click();
        await expect(toggle).toHaveAttribute('aria-expanded', 'false');
        await settled();
        await expectHeaderHeight(card, `${name} (collapsed)`);
      }
    });

    test(`${p.slug}: no Masonry card is taller than its content`, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      const stretched = await page.evaluate(() => {
        const out: string[] = [];
        document.querySelectorAll<HTMLElement>('[data-masonry]').forEach((m) => {
          if (m.getAttribute('data-ready') !== 'true') out.push('a Masonry was never placed');
          m.querySelectorAll<HTMLElement>(':scope > [data-masonry-item]').forEach((item) => {
            const card = item.firstElementChild as HTMLElement | null;
            if (!card) return;
            const top = card.getBoundingClientRect().top;
            const contentBottom = Math.max(...[...card.children].map((c) => c.getBoundingClientRect().bottom));
            const slack = card.getBoundingClientRect().height - (contentBottom - top);
            const wrap = item.getBoundingClientRect().height - card.getBoundingClientRect().height;
            const name = card.querySelector('h2, h3')?.textContent ?? 'card';
            if (slack > 2) out.push(`${name}: ${slack}px of empty space inside the card`);
            if (Math.abs(wrap) > 1) out.push(`${name}: the cell is ${wrap}px taller than the card`);
          });
        });
        return out;
      });
      expect(stretched).toEqual([]);
    });
  }
});

async function expectHeaderHeight(card: import('@playwright/test').Locator, name: string) {
  const header = (await card.locator('> header').boundingBox())!;
  const closed = (await card.boundingBox())!;
  expect(Math.abs(closed.height - header.height), `${name}: card ${closed.height}px, header ${header.height}px`).toBeLessThanOrEqual(2);
}
