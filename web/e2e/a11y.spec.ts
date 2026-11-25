import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/** (v) axe on every page: no serious or critical violations, at desktop and phone width, in both themes. */
for (const theme of ['light', 'dark'] as const) {
  for (const [name, size] of [['1440', { width: 1440, height: 900 }], ['390', { width: 390, height: 844 }]] as const) {
    test.describe(`axe at ${name}${theme === 'dark' ? ' in dark theme' : ''}`, () => {
      test.use({ viewport: size });
      test.beforeEach(async ({ page }) => {
        // dark is chosen the way a reader does: the saved theme choice, which the head script applies before paint
        if (theme === 'dark') await page.addInitScript(() => localStorage.setItem('celeris-theme', 'dark'));
      });
      for (const p of PAGES) {
        test(p.slug, async ({ page }) => {
          await page.goto(p.path);
          await settle(page);
          expect(await page.evaluate(() => document.documentElement.getAttribute('data-theme'))).toBe(theme === 'dark' ? 'dark' : null);
          const res = await new AxeBuilder({ page }).analyze();
          const bad = res.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
          const text = bad.map((v) => `${v.impact} ${v.id}: ${v.help}\n${v.nodes.slice(0, 4).map((n) => '  ' + n.target.join(' ') + ' :: ' + (n.failureSummary ?? '').split('\n').slice(0, 3).join(' | ')).join('\n')}`).join('\n');
          expect(text).toBe('');
        });
      }
    });
  }
}

/** The system setting alone (no saved choice) also gives the dark theme. */
test.describe('axe with the system set to dark', () => {
  test.use({ viewport: { width: 1440, height: 900 }, colorScheme: 'dark' });
  for (const p of PAGES.slice(0, 3)) {
    test(p.slug, async ({ page }) => {
      await page.goto(p.path);
      await settle(page);
      const res = await new AxeBuilder({ page }).analyze();
      expect(res.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical').map((v) => v.id)).toEqual([]);
    });
  }
});
