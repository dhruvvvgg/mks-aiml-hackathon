import { expect, test } from '@playwright/test';
import { settle } from './helpers';

const attr = (page: import('@playwright/test').Page) => page.evaluate(() => document.documentElement.getAttribute('data-theme'));
const bg = (page: import('@playwright/test').Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);

/** The theme is one pop-up button: open it, then choose a row (System, Light or Dark) of the menu. */
async function choose(page: import('@playwright/test').Page, name: 'System' | 'Light' | 'Dark', within?: import('@playwright/test').Locator) {
  await (within ?? page).getByRole('button', { name: /^Theme: / }).first().click();
  await page.getByRole('menuitemradio', { name }).click();
  await expect(page.getByRole('menu')).toHaveCount(0);
}

test.describe('theme toggle (desktop)', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('one menu offers System, Light and Dark with a check on the current one; the choice survives a reload', async ({ page }) => {
    await page.goto('/');
    await settle(page);
    const toggle = page.getByRole('button', { name: /^Theme: / }).first();
    await expect(toggle).toHaveAccessibleName('Theme: System');
    expect(await attr(page)).toBeNull();
    // one press opens the menu, with all three choices and the current one checked
    await toggle.click();
    await expect(page.getByRole('menuitemradio')).toHaveText(['System', 'Light', 'Dark']);
    await expect(page.getByRole('menuitemradio', { name: 'System' })).toHaveAttribute('aria-checked', 'true');
    await expect(page.getByRole('menuitemradio', { name: 'Light' })).toHaveAttribute('aria-checked', 'false');
    // one more press chooses
    await page.getByRole('menuitemradio', { name: 'Light' }).click();
    await expect(toggle).toHaveAccessibleName('Theme: Light');
    expect(await attr(page)).toBe('light');
    // colours cross-fade for 220 ms, so wait for the final value
    await expect.poll(() => bg(page)).toBe('rgb(245, 245, 247)');
    await choose(page, 'Dark');
    expect(await attr(page)).toBe('dark');
    await expect.poll(() => bg(page)).toBe('rgb(0, 0, 0)');
    await page.reload();
    await settle(page);
    expect(await attr(page)).toBe('dark');
    await choose(page, 'System');
    expect(await attr(page)).toBeNull();
    expect(await page.evaluate(() => localStorage.getItem('celeris-theme'))).toBeNull();
  });

  test('the menu opens with the current choice focused and moves with the arrow keys', async ({ page }) => {
    await page.goto('/');
    await settle(page);
    await page.getByRole('button', { name: /^Theme: / }).first().click();
    await expect(page.getByRole('menuitemradio', { name: 'System' })).toBeFocused();
    await page.keyboard.press('ArrowDown');
    await expect(page.getByRole('menuitemradio', { name: 'Light' })).toBeFocused();
    await page.keyboard.press('Enter');
    expect(await attr(page)).toBe('light');
    await page.getByRole('button', { name: /^Theme: / }).first().click();
    await page.keyboard.press('Escape');
    await expect(page.getByRole('menu')).toHaveCount(0);
    await expect(page.getByRole('button', { name: /^Theme: / }).first()).toBeFocused();
  });

  test('the saved theme is applied before first paint (no flash)', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('celeris-theme', 'dark'));
    await page.goto('/');
    expect(await attr(page)).toBe('dark');
    await expect.poll(() => bg(page)).toBe('rgb(0, 0, 0)');
  });

  test('charts repaint when the theme changes', async ({ page }) => {
    await page.goto('/history/demand-explorer/');
    await settle(page);
    const chart = page.locator('[data-render-seq]').first();
    const before = Number(await chart.getAttribute('data-render-seq'));
    await choose(page, 'Dark');
    await choose(page, 'Light');
    await expect.poll(async () => Number(await chart.getAttribute('data-render-seq'))).toBeGreaterThan(before);
    // the first canvas pixel sampled from a dark chart is not the light surface
    const light = await page.evaluate(() => {
      const c = document.querySelector('[data-render-seq] canvas') as HTMLCanvasElement | null;
      return c ? Array.from(c.getContext('2d')!.getImageData(2, 2, 1, 1).data) : null;
    });
    expect(light === null || light[3] === 0 || light[0] < 128).toBe(true);
  });

  test('the logo square is gone and the product name is one line', async ({ page }) => {
    await page.goto('/');
    const rail = page.locator('aside');
    await expect(rail.getByText('Celeris', { exact: true })).toBeVisible();
    await expect(rail.getByText('Demand Plan', { exact: true })).toBeVisible();
    // "Celeris Demand Plan" is a single line: both words sit on one baseline
    const tops = await rail.evaluate((el) => [...el.querySelectorAll<HTMLElement>('span')].filter((s) => ['Celeris', 'Demand Plan'].includes(s.textContent ?? '') && s.children.length === 0).map((s) => Math.round(s.getBoundingClientRect().top)));
    expect(tops).toHaveLength(2);
    expect(tops[0]).toBe(tops[1]);
    await expect(rail.locator('span[aria-hidden="true"]', { hasText: /^C$/ })).toHaveCount(0);
  });
});

test.describe('theme toggle (phone)', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('the header carries the toggle', async ({ page }) => {
    await page.goto('/');
    await settle(page);
    const toggle = page.locator('header').getByRole('button', { name: /^Theme: / });
    await expect(toggle).toBeVisible();
    await choose(page, 'Light', page.locator('header'));
    expect(await attr(page)).toBe('light');
  });
});
