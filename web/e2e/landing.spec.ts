import { expect, test } from '@playwright/test';
import { formatInt, formatMonthLabel, formatPct, formatSignedPct, formatUsd } from '../src/lib/format';
import { readData, settle } from './helpers';

/** (iii) Every headline number on the Today page equals its value in landing.json, formatted the same way. */
test('the Today headline numbers match landing.json', async ({ page }) => {
  const L = readData('landing.json');
  const acc = readData('accuracy.json');
  const l = L.landing;
  const naiveRow = acc.segments.rows.find((r: unknown[]) => r[acc.segments.columns.indexOf('dimension')] === 'all' && r[acc.segments.columns.indexOf('subset')] === 'all origins');
  const naive = naiveRow[acc.segments.columns.indexOf('wape_snaive')];

  await page.goto('/');
  await settle(page);
  const tiles = page.locator('section[aria-label="Headline numbers"] dl').locator('xpath=..');
  await expect(tiles).toHaveCount(4);

  const tile = (label: RegExp) => tiles.filter({ has: page.locator('dt', { hasText: label }) });
  const [lo, hi] = l.range_19m_sum_of_monthly_p10_p90;
  const [from, to] = l.forecast_window;

  const t1 = tile(/Forecast demand/);
  await expect(t1.locator('dd')).toHaveText(formatInt(l.forecast_p50_19m_units));
  await expect(t1).toContainText(`${formatMonthLabel(from)} to ${formatMonthLabel(to)}`);
  await expect(t1).toContainText(`P10 to P90: ${formatInt(lo)} to ${formatInt(hi)}`);

  const t2 = tile(/Next 12 months against the last 12/);
  await expect(t2.locator('dd')).toHaveText(formatSignedPct(l.change_vs_last12_demand));
  await expect(t2).toContainText(`${formatInt(l.forecast_p50_first12m_units)} forecast against ${formatInt(l.history_last12_demand_units)} units of demand`);

  const t3 = tile(/Backtest error/);
  await expect(t3.locator('dd')).toHaveText(formatPct(l.backtest_reliability.row_wape));
  await expect(t3).toContainText(`Seasonal naive: ${formatPct(naive)}`);

  const t4 = tile(/Value at risk/);
  await expect(t4.locator('dd')).toHaveText(formatUsd(L.actions.value_at_risk_exception_headline_usd));
  await expect(t4).toContainText(`${formatInt(L.actions.units_at_risk_exception_headline)} units across ${formatInt(L.actions.series_rows)} flagged series`);

  // the top planner actions: value at risk and units, in file order
  const items = page.locator('ol > li').filter({ has: page.locator('a[href*="exceptions"]') });
  const top = L.top5_decisions_for_tomorrow.slice(0, 5);
  await expect(items).toHaveCount(top.length);
  for (let i = 0; i < top.length; i++) {
    await expect(items.nth(i)).toContainText(top[i].series);
    await expect(items.nth(i)).toContainText(formatUsd(top[i].value_at_risk_usd));
    await expect(items.nth(i)).toContainText(`${formatInt(top[i].units_at_risk)} units`);
  }
});
