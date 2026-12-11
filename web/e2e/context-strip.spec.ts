import { expect, test } from '@playwright/test';
import { settle } from './helpers';

/**
 * The context strip in the toolbar must show the whole Rows figure. Where there is room it is written out on one line; with
 * less room it folds into the "i" button and the figure is in that button's popover. Either way no digit may be cut off.
 */
for (const width of [1280, 1366, 1440, 1536, 1920]) {
  test(`the Rows figure in the context strip is fully visible at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    await settle(page);
    const bar = page.locator('[data-toolbar]');
    const strip = bar.getByRole('group', { name: 'Context for this view' });
    if (await strip.count()) {
      // written out: the Rows stat ends inside the line that holds it, so nothing is hidden by the line's overflow
      const fits = await strip.evaluate((g) => {
        const rows = [...g.querySelectorAll('span.whitespace-nowrap')].find((s) => /^Rows\b/.test((s as HTMLElement).innerText.trim()));
        if (!rows) return { found: false, inside: false, text: '' };
        const line = rows.parentElement!.getBoundingClientRect();
        const r = rows.getBoundingClientRect();
        return { found: true, inside: r.left >= line.left - 0.5 && r.right <= line.right + 0.5, text: (rows as HTMLElement).innerText };
      });
      expect(fits.found, 'Rows stat present').toBe(true);
      expect(fits.inside, `Rows stat "${fits.text}" fully inside its line`).toBe(true);
      expect(fits.text).toMatch(/^Rows\s+[\d,]+$/);
    } else {
      // folded: the popover lists Rows with its whole value
      await bar.getByRole('button', { name: /^Context for this view/ }).click();
      const dialog = page.getByRole('dialog');
      const value = dialog.locator('dt', { hasText: /^Rows$/ }).locator('xpath=following-sibling::dd[1]');
      await expect(value).toBeVisible();
      await expect(value).toHaveText(/^[\d,]+$/);
      const clipped = await value.evaluate((el) => el.scrollWidth > el.clientWidth + 1);
      expect(clipped, 'Rows value not cut in the popover').toBe(false);
    }
  });
}
