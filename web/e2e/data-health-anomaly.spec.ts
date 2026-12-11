import { expect, test } from '@playwright/test';
import { readData, settle } from './helpers';

interface Table {
  columns: string[];
  rows: unknown[][];
}

test.describe('data health: issues by source file', () => {
  test('one row per input file, and the chart leaves out table sizes', async ({ page }) => {
    const health = readData<{ by_file: Table; issues: Table; total_rules: Record<string, string> }>('data_health.json');
    await page.goto('/history/data-health/');
    await settle(page);
    const box = page.getByTestId('issues-by-file');
    await expect(box).toBeVisible();
    await expect(box.getByRole('columnheader', { name: /Source file/ })).toBeVisible();
    await expect(box.getByRole('columnheader', { name: /Issues found/ })).toBeVisible();
    await expect(box.getByRole('columnheader', { name: /Rows affected/ })).toBeVisible();
    await expect(box.getByRole('columnheader', { name: /Issue types/ })).toBeVisible();
    await expect(box.getByRole('columnheader', { name: /Rows changed/ })).toBeVisible();
    const files = health.by_file.rows.map((r) => String(r[0]));
    const body = box.locator('tbody tr');
    await expect(body).toHaveCount(files.length);
    for (const f of files) await expect(box.getByRole('cell', { name: f, exact: true })).toBeVisible();
    // the size rows of the report are named as left out, not drawn
    for (const name of Object.values(health.total_rules)) await expect(page.getByText(name).first()).toBeVisible();
  });
});

test.describe('anomaly monitor: error or event, reason and action', () => {
  test('the ranked table has the three columns and the top chart is drawn', async ({ page }) => {
    await page.goto('/history/anomalies/');
    await settle(page);
    const chart = page.getByTestId('top30-chart');
    await expect(chart).toBeVisible();
    await expect(chart.getByRole('img')).toBeVisible();
    for (const name of ['Error or event', 'Reason', 'Action']) {
      await expect(page.getByRole('columnheader', { name: new RegExp(name) }).first()).toBeVisible();
    }
  });
});
