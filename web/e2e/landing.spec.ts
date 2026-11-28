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
  /** The detail text no longer sits on the tile: it is the first thing in the tile's (i) popover. */
  const popover = async (t: ReturnType<typeof tile>) => {
    // a popover closed with Escape fades out; wait until it is gone so only the new one is a dialog
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await t.getByRole('button', { name: /^What is / }).click();
    return page.getByRole('dialog');
  };
  const [lo, hi] = l.range_19m_sum_of_monthly_p10_p90;
  const [from, to] = l.forecast_window;

  const t1 = tile(/Forecast demand/);
  await expect(t1.locator('dd .kpi-figure')).toHaveText(formatInt(l.forecast_p50_19m_units));
  {
    const pop = await popover(t1);
    await expect(pop).toContainText(`${formatMonthLabel(from)} to ${formatMonthLabel(to)}`);
    await page.keyboard.press('Escape');
  }
  {
    const pop = await popover(t1);
    await expect(pop).toContainText(`P10 to P90: ${formatInt(lo)} to ${formatInt(hi)}`);
    await page.keyboard.press('Escape');
  }

  const t2 = tile(/Next 12 months against the last 12/);
  await expect(t2.locator('dd')).toHaveText(formatSignedPct(l.change_vs_last12_demand));
  {
    const pop = await popover(t2);
    await expect(pop).toContainText(`${formatInt(l.forecast_p50_first12m_units)} forecast against ${formatInt(l.history_last12_demand_units)} units of demand`);
    await page.keyboard.press('Escape');
  }

  const t3 = tile(/Backtest error/);
  await expect(t3.locator('dd')).toHaveText(formatPct(l.backtest_reliability.row_wape));
  {
    const pop = await popover(t3);
    await expect(pop).toContainText(`Seasonal naive: ${formatPct(naive)}`);
    await page.keyboard.press('Escape');
  }

  const t4 = tile(/Value at risk/);
  await expect(t4.locator('dd')).toHaveText(formatUsd(L.actions.value_at_risk_exception_headline_usd));
  {
    const pop = await popover(t4);
    await expect(pop).toContainText(`${formatInt(L.actions.units_at_risk_exception_headline)} units across ${formatInt(L.actions.series_rows)} flagged series`);
    await page.keyboard.press('Escape');
  }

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

/** With ?family=BSS the tiles follow the family slice: monthly/family.json, accuracy.json (segments) and actions.json. */
test('the Today tiles follow the family filter (BSS)', async ({ page }) => {
  const fam = readData('monthly/family.json');
  const acc = readData('accuracy.json');
  const actions = readData('actions.json').actions;
  const g = fam.groups.BSS;
  const nH = fam.n_history;
  const sum = (a: (number | null)[]) => a.reduce<number>((s, v) => s + (v ?? 0), 0);
  const p50 = sum(g.p50.slice(nH));
  const lo = sum(g.p10.slice(nH));
  const hi = sum(g.p90.slice(nH));
  const next12 = sum(g.p50.slice(nH, nH + 12));
  const last12 = sum(g.demand.slice(nH - 12, nH));
  const seg = acc.segments.rows.find(
    (r: unknown[]) => r[acc.segments.columns.indexOf('dimension')] === 'Family_Code' && r[acc.segments.columns.indexOf('segment')] === 'BSS' && r[acc.segments.columns.indexOf('subset')] === 'all origins',
  );
  const wape = seg[acc.segments.columns.indexOf('wape_final')];
  const naive = seg[acc.segments.columns.indexOf('wape_snaive')];
  const col = (c: string) => actions.columns.indexOf(c);
  const bss = actions.rows.filter((r: unknown[]) => r[col('row_type')] === 'series' && r[col('Family_Code')] === 'BSS');
  const usd = bss.reduce((s: number, r: number[]) => s + r[col('value_at_risk_usd')], 0);
  const units = bss.reduce((s: number, r: number[]) => s + r[col('units_at_risk')], 0);

  await page.goto('/?family=BSS');
  await settle(page);
  const tiles = page.locator('section[aria-label="Headline numbers"] dl').locator('xpath=..');
  const tile = (label: RegExp) => tiles.filter({ has: page.locator('dt', { hasText: label }) });
  const popover = async (t: ReturnType<typeof tile>) => {
    // a popover closed with Escape fades out; wait until it is gone so only the new one is a dialog
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await t.getByRole('button', { name: /^What is / }).click();
    return page.getByRole('dialog');
  };

  const t1 = tile(/Forecast demand/);
  await expect(t1.locator('dd .kpi-figure')).toHaveText(formatInt(p50));
  {
    const pop = await popover(t1);
    await expect(pop).toContainText(`P10 to P90: ${formatInt(lo)} to ${formatInt(hi)}`);
    await page.keyboard.press('Escape');
  }
  const t2 = tile(/Next 12 months against the last 12/);
  await expect(t2.locator('dd')).toHaveText(formatSignedPct(next12 / last12 - 1));
  {
    const pop = await popover(t2);
    await expect(pop).toContainText(`${formatInt(next12)} forecast against ${formatInt(last12)} units of demand`);
    await page.keyboard.press('Escape');
  }
  const t3 = tile(/Backtest error/);
  await expect(t3.locator('dd')).toHaveText(formatPct(wape));
  {
    const pop = await popover(t3);
    await expect(pop).toContainText(`Seasonal naive: ${formatPct(naive)}`);
    await page.keyboard.press('Escape');
  }
  await expect(t3).not.toContainText('Portfolio, filter not applied');
  const t4 = tile(/Value at risk/);
  await expect(t4.locator('dd')).toHaveText(formatUsd(usd));
  {
    const pop = await popover(t4);
    await expect(pop).toContainText(`${formatInt(units)} units across ${formatInt(bss.length)} flagged series`);
    await page.keyboard.press('Escape');
  }
});

/** A filter with no slice for a tile keeps the portfolio value and says so. */
test('the channel filter keeps the portfolio value at risk and tags it', async ({ page }) => {
  const L = readData('landing.json');
  const ch = readData('filters.json');
  const channel: string = ch.channels[0];
  await page.goto(`/?channel=${encodeURIComponent(channel)}`);
  await settle(page);
  const t4 = page.locator('section[aria-label="Headline numbers"] dl').locator('xpath=..').filter({ has: page.locator('dt', { hasText: /Value at risk/ }) });
  await expect(t4.locator('dd')).toHaveText(formatUsd(L.actions.value_at_risk_exception_headline_usd));
  await expect(t4).toContainText('Portfolio, filter not applied');
});

/** Lifecycle: the status tiles are mutually exclusive per series and add up to the forecast series; download counts forecast series. */
test('lifecycle status tiles are exclusive and sum to the forecast series', async ({ page }) => {
  const life = readData('lifecycle.json');
  const ex = life.series_status_exclusive;
  const total = ex.rows.reduce((s: number, r: [string, number, number]) => s + r[2], 0);
  await page.goto('/forecast/lifecycle/');
  await settle(page);
  let shown = 0;
  for (const [name, , series] of ex.rows as [string, number, number][]) {
    const t = page.locator('dl').locator('xpath=..').filter({ has: page.locator('dt', { hasText: `Series with status: ${name}` }) });
    await expect(t.locator('dd')).toHaveText(formatInt(series));
    shown += series;
  }
  expect(shown).toBe(total);
  await expect(page.getByText(`add up to the ${formatInt(total)} forecast series`)).toBeVisible();
});

test('download counts the series that have forecast rows', async ({ page }) => {
  const life = readData('lifecycle.json');
  const total = life.series_status_exclusive.rows.reduce((s: number, r: [string, number, number]) => s + r[2], 0);
  const rows = life.series_status_exclusive.rows.reduce((s: number, r: [string, number, number]) => s + r[1], 0);
  await page.goto('/act/download/');
  await settle(page);
  await expect(page.getByText(`${formatInt(rows)} rows from ${formatInt(total)} series`)).toBeVisible();
});
