import { expect, test } from '@playwright/test';
import { settle } from './helpers';

const attr = (page: import('@playwright/test').Page) => page.evaluate(() => document.documentElement.getAttribute('data-theme'));
const bg = (page: import('@playwright/test').Page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);

test.describe('theme toggle (desktop)', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('steps System, Light, Dark; the choice survives a reload', async ({ page }) => {
    await page.goto('/');
    await settle(page);
    const toggle = page.getByRole('button', { name: /^Theme: / }).first();
    await expect(toggle).toHaveAccessibleName('Theme: System. Switch to Light.');
    expect(await attr(page)).toBeNull();
    await toggle.click();
    await expect(toggle).toHaveAccessibleName('Theme: Light. Switch to Dark.');
    expect(await attr(page)).toBe('light');
    // colours cross-fade for 180 ms, so wait for the final value
    await expect.poll(() => bg(page)).toBe('rgb(244, 246, 248)');
    await toggle.click();
    expect(await attr(page)).toBe('dark');
    await expect.poll(() => bg(page)).toBe('rgb(13, 24, 33)');
    await page.reload();
    await settle(page);
    expect(await attr(page)).toBe('dark');
    await page.getByRole('button', { name: /^Theme: / }).first().click();
    expect(await attr(page)).toBeNull();
    expect(await page.evaluate(() => localStorage.getItem('celeris-theme'))).toBeNull();
  });

  test('the saved theme is applied before first paint (no flash)', async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem('celeris-theme', 'dark'));
    await page.goto('/');
    expect(await attr(page)).toBe('dark');
    await expect.poll(() => bg(page)).toBe('rgb(13, 24, 33)');
  });

  test('charts repaint when the theme changes', async ({ page }) => {
    await page.goto('/history/demand-explorer/');
    await settle(page);
    const chart = page.locator('[data-render-seq]').first();
    const before = Number(await chart.getAttribute('data-render-seq'));
    await page.getByRole('button', { name: /^Theme: / }).first().click();
    await page.getByRole('button', { name: /^Theme: / }).first().click();
    await expect.poll(async () => Number(await chart.getAttribute('data-render-seq'))).toBeGreaterThan(before);
    // the first canvas pixel sampled from a dark chart is not the light surface
    const light = await page.evaluate(() => {
      const c = document.querySelector('[data-render-seq] canvas') as HTMLCanvasElement | null;
      return c ? Array.from(c.getContext('2d')!.getImageData(2, 2, 1, 1).data) : null;
    });
    expect(light === null || light[3] === 0 || light[0] < 128).toBe(true);
  });

  test('the logo square is gone and the product name stays', async ({ page }) => {
    await page.goto('/');
    const rail = page.locator('aside');
    await expect(rail.getByText('Celeris', { exact: true })).toBeVisible();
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
    await toggle.click();
    expect(await attr(page)).toBe('light');
  });
});
