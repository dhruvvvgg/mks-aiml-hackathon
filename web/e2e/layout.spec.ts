import { expect, test, type Page } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/**
 * The shell never overflows: no sideways scroll on the page or in the sidebar, the toolbar is one row, a collapsed card is
 * exactly as tall as its header (no leftover background, no reserved height), the sidebar fits a short window without
 * scrolling, and sibling cards sit in aligned rows: flush tops and bottoms, and each card's content block (legend, body and footer) is vertically centred in the space under its header.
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

/** The sidebar never scrolls and never shows a scrollbar: brand, every section, Help and the theme button are all inside the window. */
for (const [w, h] of [
  [1440, 800],
  [1366, 768],
  [1280, 700],
] as const) {
  test.describe(`the sidebar at ${w} x ${h}`, () => {
    test.use({ viewport: { width: w, height: h } });
    test('fits without scrolling: every item, Glossary and the theme button are in view', async ({ page }) => {
      await page.goto('/history/data-health/');
      await settle(page);
      const side = await page.locator('aside').evaluate((el) => {
        const list = el.querySelector<HTMLElement>('[data-sidebar-scroll]')!;
        const inner = el.firstElementChild as HTMLElement;
        const links = [...el.querySelectorAll<HTMLElement>('nav a')].map((a) => ({ name: a.textContent?.trim() ?? '', top: a.getBoundingClientRect().top, bottom: a.getBoundingClientRect().bottom }));
        const brand = el.querySelector<HTMLElement>('span.truncate')!.getBoundingClientRect();
        const theme = [...el.querySelectorAll<HTMLElement>('button')].find((b) => (b.getAttribute('aria-label') ?? '').startsWith('Theme: '))!.getBoundingClientRect();
        const scrollers = [el, inner, list, ...el.querySelectorAll<HTMLElement>('*')].filter((n) => /(auto|scroll)/.test(getComputedStyle(n).overflowY) && n.scrollHeight > n.clientHeight);
        return {
          asideOver: el.scrollHeight - el.clientHeight,
          listOver: list.scrollHeight - list.clientHeight,
          scrollers: scrollers.length,
          links,
          brandTop: brand.top,
          themeBottom: theme.bottom,
          themeTop: theme.top,
        };
      });
      expect(side.asideOver, 'the sidebar scrolls').toBeLessThanOrEqual(0);
      expect(side.listOver, 'the section list scrolls').toBeLessThanOrEqual(0);
      expect(side.scrollers, 'something in the sidebar can scroll').toBe(0);
      expect(side.links.map((l) => l.name), 'every nav item is in the sidebar').toEqual(expect.arrayContaining(['Today', 'Data health', 'Exception list', 'Data download', 'Glossary']));
      expect(side.links.length).toBe(14);
      for (const l of side.links) {
        expect(l.top, `${l.name} top`).toBeGreaterThanOrEqual(0);
        expect(l.bottom, `${l.name} bottom`).toBeLessThanOrEqual(h);
      }
      expect(side.brandTop).toBeGreaterThanOrEqual(0);
      expect(side.themeBottom).toBeLessThanOrEqual(h);
      expect(side.themeTop).toBeGreaterThan(side.links[side.links.length - 1].bottom);
    });
  });
}

/** Today on a laptop: the first chart is in view without scrolling (the header is two columns, the tiles compact, no aside card). */
test.describe('Today at 1366 x 768', () => {
  test.use({ viewport: { width: 1366, height: 768 } });
  test('the top of the first chart is above the fold, and the page has no aside card', async ({ page }) => {
    await page.goto('/');
    await settle(page);
    const plot = page.getByTestId('timeline-chart').locator('[role="img"]').first();
    const box = (await plot.boundingBox())!;
    expect(box.y, 'the chart plot starts above the fold, under the toolbar').toBeLessThanOrEqual(768 - TOOLBAR_PX);
    // the whole 320 px plot fits as well
    expect(box.y + box.height).toBeLessThanOrEqual(768);
    // the other computed sentences sit beside the title as plain text, not in a card
    const aside = page.locator('[data-insight-aside]');
    await expect(aside).toBeVisible();
    expect(await aside.evaluate((el) => getComputedStyle(el).boxShadow)).toBe('none');
    expect(await aside.evaluate((el) => getComputedStyle(el).backgroundColor)).toBe('rgba(0, 0, 0, 0)');
    // compact tiles
    const tile = (await page.locator('.kpi-tile').first().boundingBox())!;
    expect(tile.height).toBeLessThan(92);
  });
});

/** KPI tiles follow the card rule: the label row is pinned to the top, and the figure with its detail is one block centred in the rest of the tile. */
test.describe('KPI tiles', () => {
  test.use({ viewport: { width: 1440, height: 900 } });
  test('the figure block is centred under the label row', async ({ page }) => {
    await page.goto('/history/data-health/');
    await settle(page);
    const problems = await page.evaluate(() => {
      const out: string[] = [];
      document.querySelectorAll<HTMLElement>('.kpi-tile').forEach((t) => {
        const label = t.querySelector('dt');
        const figure = t.querySelector('dd');
        const detail = t.querySelector<HTMLElement>('p');
        if (!label || !figure) return;
        const lastBottom = (detail ?? figure).getBoundingClientRect().bottom;
        const above = figure.getBoundingClientRect().top - label.getBoundingClientRect().bottom;
        const below = t.getBoundingClientRect().bottom - parseFloat(getComputedStyle(t).paddingBottom) - lastBottom;
        if (Math.abs(above - below) > 2) out.push(`${label.textContent}: ${above.toFixed(1)}px above the block, ${below.toFixed(1)}px below`);
      });
      return out;
    });
    expect(problems).toEqual([]);
  });
});

test.describe('the toolbar carries the context', () => {
  test('wide: scope, months, series, rows, reliability and the data notes sit to the right of the filters, in the bar', async ({ page }) => {
    await page.setViewportSize({ width: 2000, height: 900 });
    await page.goto('/');
    await settle(page);
    const bar = page.locator('[data-toolbar]');
    const strip = bar.getByRole('group', { name: 'Context for this view' });
    await expect(strip).toBeVisible();
    await expect(strip).toContainText('All data, no filters');
    await expect(strip).toContainText('Series');
    await expect(strip).toContainText('Rows');
    await expect(strip).toContainText(/firm reading|Indicative only/i);
    // right of the filters, on the bar's one row
    const last = (await page.getByRole('combobox', { name: /^Customer:/ }).boundingBox())!;
    const s = (await strip.boundingBox())!;
    expect(s.x).toBeGreaterThan(last.x + last.width);
    expect((await bar.boundingBox())!.height).toBeLessThanOrEqual(TOOLBAR_PX + 2);
    // and there is no separate context row under the bar any more
    await expect(page.locator('main').getByRole('region', { name: 'Context for this view' })).toHaveCount(0);
  });
  test('narrow: the same facts sit behind one "i" button with a popover', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.goto('/');
    await settle(page);
    const info = page.locator('[data-toolbar]').getByRole('button', { name: /^Context for this view/ });
    await expect(info).toBeVisible();
    await info.click();
    const pop = page.getByRole('dialog');
    await expect(pop).toContainText('All data, no filters');
    await expect(pop).toContainText('Months');
    await expect(pop).toContainText('Rows');
    await page.keyboard.press('Escape');
    await expect(info).toBeFocused();
  });
});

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

/** On every page: each collapsible card is exactly its header when closed, and the cards of a grid row are aligned. */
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

    test(`${p.slug}: cards in one grid row share top and bottom, and each content block is centred under its header`, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      const problems = await page.evaluate(() => {
        const out: string[] = [];
        document.querySelectorAll<HTMLElement>('[data-card-grid]').forEach((grid) => {
          const cards = [...grid.children].filter((c): c is HTMLElement => c instanceof HTMLElement && c.getBoundingClientRect().height > 0);
          // group the cards into visual rows by their top edge
          const rows: HTMLElement[][] = [];
          cards.forEach((c) => {
            const top = c.getBoundingClientRect().top;
            const row = rows.find((r) => Math.abs(r[0].getBoundingClientRect().top - top) <= 1);
            if (row) row.push(c);
            else rows.push([c]);
          });
          rows.forEach((row) => {
            const names = row.map((c) => c.querySelector('h2, h3')?.textContent ?? 'card').join(' | ');
            const tops = row.map((c) => c.getBoundingClientRect().top);
            const bottoms = row.map((c) => c.getBoundingClientRect().bottom);
            if (Math.max(...tops) - Math.min(...tops) > 1) out.push(`tops differ in the row ${names}`);
            if (Math.max(...bottoms) - Math.min(...bottoms) > 1) out.push(`bottoms differ in the row ${names}: ${bottoms.map(Math.round).join(', ')}`);
          });
          // the cards of a row fill it: the right edge of the last card is the grid's
          const right = Math.max(...cards.map((c) => c.getBoundingClientRect().right));
          if (Math.abs(right - grid.getBoundingClientRect().right) > 1) out.push('the grid has an empty right side');
        });
        // the title row is pinned to the top; everything under it (legend, body, footer) is one block, centred in the rest of the card:
        // the gap between the header and the block equals the gap between the block and the card's bottom edge, within 2 px
        document.querySelectorAll<HTMLElement>('[data-card-grid] > [data-panel]').forEach((card) => {
          const header = card.querySelector<HTMLElement>(':scope > header');
          const block = card.querySelector<HTMLElement>('[data-panel-block]');
          if (!header || !block || block.getBoundingClientRect().height === 0) return;
          const name = card.querySelector('h2')?.textContent ?? 'card';
          const above = block.getBoundingClientRect().top - header.getBoundingClientRect().bottom;
          const below = card.getBoundingClientRect().bottom - block.getBoundingClientRect().bottom;
          if (Math.abs(above - below) > 2) out.push(`${name}: the gap above the content block is ${above.toFixed(1)}px, below it ${below.toFixed(1)}px`);
          // the legend and the footer belong to the block: nothing of the card's content sits outside it
          card.querySelectorAll<HTMLElement>('[data-panel-legend], [data-panel-footer]').forEach((n) => {
            if (!block.contains(n)) out.push(`${name}: the legend or footer floats outside the content block`);
          });
        });
        return out;
      });
      expect(problems).toEqual([]);
    });
  }
});

async function expectHeaderHeight(card: import('@playwright/test').Locator, name: string) {
  const header = (await card.locator('> header').boundingBox())!;
  const closed = (await card.boundingBox())!;
  expect(Math.abs(closed.height - header.height), `${name}: card ${closed.height}px, header ${header.height}px`).toBeLessThanOrEqual(2);
}
