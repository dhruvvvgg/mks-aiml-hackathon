import { expect, test, type Page } from '@playwright/test';
import { settle } from './helpers';

/** Pick an option of a filter combobox by its field label and a text of the option. Filters are multi-select: choosing a
 * value keeps the menu open for the next one, so close it with Escape. */
async function pick(page: Page, label: string, option: string | RegExp) {
  await page.getByRole('combobox', { name: new RegExp(`^${label}:`) }).click();
  await page.getByRole('option', { name: option }).first().click();
  await page.keyboard.press('Escape');
  // wait for the menu to finish closing: it hands focus back to its button as it closes, and a menu opened before that lands
  // would read the returning focus as a click outside and close again
  await expect(page.getByRole('option')).toHaveCount(0);
}

/** (ii) Filters persist across pages through the URL. */
test('filters set in the filter bar survive navigation through the rail', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  await pick(page, 'Family', /^BSS/);
  await pick(page, 'Region', /^Europe/);
  await expect.poll(() => new URL(page.url()).searchParams.get('family')).toBe('BSS');
  await expect.poll(() => new URL(page.url()).searchParams.get('region')).toBe('Europe');

  for (const name of ['Forecast and accuracy', 'Demand explorer', 'Exception list', 'Glossary']) {
    await page.locator('aside').getByRole('link', { name }).first().click();
    await settle(page);
    const url = new URL(page.url());
    expect(url.searchParams.get('family'), name).toBe('BSS');
    expect(url.searchParams.get('region'), name).toBe('Europe');
    await expect(page.getByRole('combobox', { name: /^Family:/ })).toContainText('BSS');
    await expect(page.getByRole('combobox', { name: /^Region:/ })).toContainText('Europe');
    await expect(page.getByRole('combobox', { name: /^Channel:/ })).toContainText('All channels');
  }
});

test('a shared link restores every filter', async ({ page }) => {
  await page.goto('/forecast/accuracy/?family=HYD&region=North%20America&channel=Direct%20OEM&customer=Helios%20Auto%20Parts');
  await settle(page);
  await expect(page.getByRole('combobox', { name: /^Family:/ })).toContainText('HYD');
  await expect(page.getByRole('combobox', { name: /^Region:/ })).toContainText('North America');
  await expect(page.getByRole('combobox', { name: /^Channel:/ })).toContainText('Direct OEM');
  await expect(page.getByRole('combobox', { name: /^Customer:/ })).toContainText('Helios Auto Parts');
  await page.locator('aside').getByRole('link', { name: 'Today' }).first().click();
  await settle(page);
  const q = new URL(page.url()).searchParams;
  expect([q.get('family'), q.get('region'), q.get('channel'), q.get('customer')]).toEqual(['HYD', 'North America', 'Direct OEM', 'Helios Auto Parts']);
});

test('the filter comboboxes are populated from filters.json', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  for (const [label, expected] of [
    ['Family', 7],
    ['SKU', 1],
    ['Region', 6],
    ['Channel', 4],
    ['Customer', 12],
  ] as const) {
    await page.getByRole('combobox', { name: new RegExp(`^${label}:`) }).click();
    const n = await page.getByRole('option').count();
    // all-option plus the values (SKUs are capped by the combobox, so only check there is more than the all-option)
    expect(n, label).toBeGreaterThan(expected);
    await page.keyboard.press('Escape');
  }
});

test('reset clears the URL filters', async ({ page }) => {
  await page.goto('/?family=BSS&region=Europe');
  await settle(page);
  await page.getByRole('button', { name: /Reset/ }).first().click();
  await expect.poll(() => new URL(page.url()).search).toBe('');
});
