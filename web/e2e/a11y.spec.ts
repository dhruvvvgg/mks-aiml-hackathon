import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { PAGES } from './pages';
import { settle } from './helpers';

/** (v) axe on every page: no serious or critical violations, at desktop and phone width. */
for (const [name, size] of [['1440', { width: 1440, height: 900 }], ['390', { width: 390, height: 844 }]] as const) {
  test.describe(`axe at ${name}`, () => {
    test.use({ viewport: size });
    for (const p of PAGES) {
      test(p.slug, async ({ page }) => {
        await page.goto(p.path);
        await settle(page);
        const res = await new AxeBuilder({ page }).analyze();
        const bad = res.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical');
        const text = bad.map((v) => `${v.impact} ${v.id}: ${v.help}\n${v.nodes.slice(0, 4).map((n) => '  ' + n.target.join(' ') + ' :: ' + (n.failureSummary ?? '').split('\n').slice(0, 3).join(' | ')).join('\n')}`).join('\n');
        expect(text).toBe('');
      });
    }
  });
}
