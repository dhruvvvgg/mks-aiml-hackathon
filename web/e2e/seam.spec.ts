import { expect, test } from '@playwright/test';
import combos from './filter-combos.json';
import { PAGES } from './pages';
import { manifest, queryString, settle } from './helpers';

/** (iv) On every combined chart the last history month and the first forecast month are the manifest's (2026-10 and 2026-11 in this export). */
const SEAM_COMBOS = combos.filter((c) => ['default', 'family-BSS', 'family-THM', 'single-sku', 'single-customer', 'family-region', 'thin-four-series'].includes(c.id));

for (const combo of SEAM_COMBOS) {
  test.describe(`seam: ${combo.id}`, () => {
    for (const p of PAGES) {
      test(p.slug, async ({ page }) => {
        const m = manifest();
        await page.goto(p.path + queryString(combo.filters as Record<string, string>));
        await settle(page);
        const charts = page.locator('[data-testid="timeline-chart"], [data-testid="series-chart"], [data-testid="timeline-lines"]');
        const n = await charts.count();
        for (let i = 0; i < n; i++) {
          const c = charts.nth(i);
          const end = await c.getAttribute('data-history-end');
          const start = await c.getAttribute('data-forecast-start');
          if (end) expect(end, `${p.slug} chart ${i}: last history month`).toBe(m.history_end);
          if (start) expect(start, `${p.slug} chart ${i}: first forecast month`).toBe(m.forecast_start);
          const ok = await c.getAttribute('data-seam-ok');
          if (ok != null) expect(ok).toBe('true');
        }
      });
    }
  });
}

test('the manifest seam is 2026-10 / 2026-11 and the default charts exist', async ({ page }) => {
  const m = manifest();
  expect(m.history_end).toBe('2026-10');
  expect(m.forecast_start).toBe('2026-11');
  const seen: Record<string, number> = {};
  for (const p of PAGES) {
    await page.goto(p.path);
    await settle(page);
    seen[p.slug] = await page.locator('[data-testid="timeline-chart"][data-history-end]:not([data-history-end=""]), [data-testid="series-chart"]:not([data-history-end=""]), [data-testid="timeline-lines"]:not([data-history-end=""])').count();
  }
  // the combined charts are on the Today page, the demand explorer, the anomaly monitor and forecast and accuracy
  for (const slug of ['today', 'history-demand-explorer', 'history-anomalies', 'forecast-accuracy']) {
    expect(seen[slug], slug).toBeGreaterThan(0);
  }
});
