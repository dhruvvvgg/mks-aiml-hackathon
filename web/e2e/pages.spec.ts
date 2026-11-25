import { expect, test } from '@playwright/test';
import combos from './filter-combos.json';
import { PAGES } from './pages';
import { queryString, settle, watchErrors } from './helpers';

/** (i) Every page loads with no console errors, for the default filters and 20 fixed filter combinations. */
for (const combo of combos) {
  test.describe(`filters: ${combo.id}`, () => {
    for (const p of PAGES) {
      test(`${p.slug} loads cleanly`, async ({ page }) => {
        const errors = watchErrors(page);
        await page.goto(p.path + queryString(combo.filters as Record<string, string>));
        await settle(page);
        await expect(page.locator('main h1').first()).toBeVisible();
        await expect(page.locator('main')).not.toContainText(/undefined|NaN|\[object Object\]/);
        expect(errors, errors.join('\n')).toEqual([]);
      });
    }
  });
}

test('the fixture has the default plus 20 combinations', () => {
  expect(combos.filter((c) => c.kind !== 'default')).toHaveLength(20);
  expect(PAGES).toHaveLength(14);
});
