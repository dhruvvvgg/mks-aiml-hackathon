import { expect, test } from '@playwright/test';
import { readData, settle } from './helpers';

/** Live-demo polish: value at risk "Not applicable", the portfolio pill on the accuracy tiles, the open mix panel and full bar-chart labels. */

const tile = (page: import('@playwright/test').Page, label: RegExp) =>
  page.locator('dl').locator('xpath=..').filter({ has: page.locator('dt', { hasText: label }) }).first();

test.describe('value at risk is not applicable where no flagged series match', () => {
  test('an SKU with no exception row shows "Not applicable", not $0', async ({ page }) => {
    const a = readData('actions.json').actions;
    const flagged = new Set<string>(a.rows.filter((r: unknown[]) => r[a.columns.indexOf('row_type')] === 'series').map((r: string[]) => r[a.columns.indexOf('series')].split(' | ')[0]));
    const sku = ['PTC-001', 'PTC-002', 'PTC-003', 'PTC-004'].find((s) => !flagged.has(s));
    expect(sku, 'a PTC SKU with no exception row').toBeTruthy();
    await page.goto(`/?sku=${sku}`);
    await settle(page);
    const t = tile(page, /^Value at risk/);
    await expect(t.locator('dd .kpi-figure')).toHaveText('Not applicable');
    await expect(t).toContainText('No flagged series here');
    await expect(t).not.toContainText('$0');
  });

  test('an SKU with an exception row still shows its dollars', async ({ page }) => {
    await page.goto('/?sku=PTC-005');
    await settle(page);
    await expect(tile(page, /^Value at risk/).locator('dd .kpi-figure')).toHaveText(/^\$/);
  });
});

test('the forecast and accuracy tiles carry the portfolio pill under a filter, and none without one', async ({ page }) => {
  await page.goto('/forecast/accuracy/');
  await settle(page);
  const tiles = page.locator('#forecast .kpi-tile');
  await expect(tiles).toHaveCount(4);
  await expect(page.locator('#forecast .kpi-tile', { hasText: 'Portfolio, filter not applied' })).toHaveCount(0);
  await page.goto('/forecast/accuracy/?family=PTC&region=North%20America');
  await settle(page);
  await expect(page.locator('#forecast .kpi-tile', { hasText: 'Portfolio, filter not applied' })).toHaveCount(4);
  await expect(page.locator('#forecast .kpi-tile dt', { hasText: 'SKU-region-month' }).first()).toBeVisible();
});

test('the Today mix panel is open on load', async ({ page }) => {
  await page.goto('/');
  await settle(page);
  const toggle = page.getByRole('button', { name: /^Mix by family, region and channel/ });
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect(page.getByRole('table', { name: /^By family:/ })).toBeVisible();
});

test('a horizontal bar chart draws every category label', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto('/act/exceptions/');
  await settle(page);
  const chart = page.getByRole('img', { name: /value at risk by risk type/i }).first();
  await expect(chart).toBeVisible();
  const a = readData('actions.json').actions;
  const types = new Set<string>(a.rows.filter((r: unknown[]) => r[a.columns.indexOf('row_type')] === 'series').map((r: string[]) => r[a.columns.indexOf('risk_type')]));
  // the plot reports the text it drew (data-drawn-text): every risk type has its label, none was dropped by the overlap rule
  const drawn = (await chart.getAttribute('data-drawn-text')) ?? '';
  const flat = drawn.replace(/[\s|]+/g, '').toLowerCase();
  for (const type of types) expect(flat, `label for ${type}`).toContain(type.replace(/\s+/g, '').toLowerCase());
});

test('the upswing scenario explains why it adds no units', async ({ page }) => {
  const q = readData('scenarios.json').upswing.summary;
  await page.goto('/forecast/what-if/');
  await settle(page);
  const note = page.getByTestId('upswing-zero-note');
  if (q.months_with_uplift === 0) {
    await expect(note).toBeVisible();
    await expect(note).toContainText('already above the upswing target');
    await expect(note).toContainText('adds no units');
  } else {
    await expect(note).toHaveCount(0);
  }
});

test('the top 30 chart says it ranks unit corrections only', async ({ page }) => {
  await page.goto('/history/anomalies/');
  await settle(page);
  await expect(page.getByRole('heading', { name: /largest unit corrections by impact/ })).toBeVisible();
  await expect(page.getByText(/Unit corrections only/).first()).toBeVisible();
});

test('the stockouts money tile names its unit basis', async ({ page }) => {
  const u = readData('stockouts.json').validation.lost_demand_units;
  const units = Math.round(u.listed_months_unmet_in_month + u.estimated_unlisted_months).toLocaleString('en-US');
  await page.goto('/history/stockouts/');
  await settle(page);
  await expect(page.getByText('Unmet demand at list price').first()).toBeVisible();
  // the tile's detail and footnote sit in its info popover
  await page.getByRole('button', { name: /^What is Unmet demand at list price/ }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText(`${units} units unmet in their month, including units shipped later`);
  await expect(dialog).toContainText('larger than the value of the');
});
