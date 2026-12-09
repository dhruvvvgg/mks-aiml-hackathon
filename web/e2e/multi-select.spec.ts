import { expect, test } from '@playwright/test';
import { readData, settle } from './helpers';

type ContextRow = { dimension: string; key: string; series: number };
const contextRows = (): ContextRow[] => {
  const t = readData('filter_context.json').table as { columns: string[]; rows: unknown[][] };
  return t.rows.map((r) => Object.fromEntries(t.columns.map((c, i) => [c, r[i]])) as ContextRow);
};
const familySeries = (code: string) => contextRows().find((r) => r.dimension === 'Family_Code' && r.key === code)!.series;

test('a filter takes several values: the menu stays open, the URL repeats the key and the button shows the count', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  const family = page.getByRole('combobox', { name: /^Family:/ });
  await family.click();
  await page.getByRole('option', { name: /^BSS/ }).first().click();
  // still open after the first pick
  await expect(page.getByRole('option', { name: /^CSS/ }).first()).toBeVisible();
  await page.getByRole('option', { name: /^CSS/ }).first().click();
  await page.keyboard.press('Escape');
  await expect.poll(() => new URL(page.url()).searchParams.getAll('family')).toEqual(['BSS', 'CSS']);
  await expect(family).toContainText('BSS +1');
  await expect(family).toHaveAttribute('aria-label', /BSS.*CSS/);
});

test('a two-family selection counts the series of both families', async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 900 });
  await page.goto('/?family=BSS&family=CSS');
  await settle(page);
  const expected = familySeries('BSS') + familySeries('CSS');
  const strip = page.locator('[data-toolbar]').getByRole('group', { name: 'Context for this view' });
  await expect(strip).toContainText('Family BSS, CSS');
  await expect(strip).toContainText(`Series ${expected.toLocaleString('en-US')}`);
});

test('choosing "All" clears every value of that filter', async ({ page }) => {
  await page.goto('/?family=BSS&family=CSS&region=Europe');
  await settle(page);
  await page.getByRole('combobox', { name: /^Family:/ }).click();
  await page.getByRole('option', { name: 'All families' }).click();
  await expect.poll(() => new URL(page.url()).searchParams.getAll('family')).toEqual([]);
  expect(new URL(page.url()).searchParams.get('region')).toBe('Europe');
});

test('the search field in a filter menu shows no focus outline when the menu opens', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  await page.getByRole('combobox', { name: /^SKU:/ }).click();
  const input = page.getByRole('combobox', { name: /^Search sku/i }).or(page.getByPlaceholder(/Search sku/i)).first();
  await expect(input).toBeFocused();
  const outlines = await input.evaluate((el) => [getComputedStyle(el).outlineStyle, getComputedStyle(el.parentElement!).outlineStyle]);
  expect(outlines).toEqual(['none', 'none']);
});

test('two quick picks in one open menu keep both values', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  await page.getByRole('combobox', { name: /^Region:/ }).click();
  // no wait between the clicks: the second must build on the first even before the URL has updated
  await page.getByRole('option', { name: /^Europe/ }).first().click({ noWaitAfter: true });
  await page.getByRole('option', { name: /^India/ }).first().click();
  await page.keyboard.press('Escape');
  await expect.poll(() => new URL(page.url()).searchParams.getAll('region').sort()).toEqual(['Europe', 'India']);
});
