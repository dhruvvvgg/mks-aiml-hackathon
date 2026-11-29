import { expect, test } from '@playwright/test';
import { formatInt, formatMonthLabel, formatSignedPct } from '../src/lib/format';
import { readData, settle } from './helpers';

/** D88: the macro path scenario is a P50 delta only, labelled as conditional, with its numbers from scenarios.json. */
test('the macro path scenario shows the stored P50 delta, its label and the decision link, and no interval', async ({ page }) => {
  const m = readData('scenarios.json').macro_path;
  const q = m.summary;
  await page.goto('/forecast/what-if/');
  await settle(page);
  const panel = page.getByTestId('macro-path-scenario');
  await expect(page.getByRole('heading', { name: 'Macro path scenario' })).toBeVisible();
  await expect(panel).toContainText(formatInt(q.delta_units));
  await expect(panel).toContainText(formatSignedPct(q.delta_pct));
  await expect(panel).toContainText(formatInt(q.peak_delta_units));
  await expect(panel).toContainText(formatMonthLabel(q.peak_month));
  await expect(page.getByTestId('macro-path-note')).toContainText(m.note);
  const link = page.getByTestId('macro-path-decision');
  await expect(link).toHaveText(`${m.decision} in DECISIONS.md`);
  await expect(link).toHaveAttribute('href', /docs\/DECISIONS\.md$/);
  await expect(panel).not.toContainText(/P10|P90/);
});
