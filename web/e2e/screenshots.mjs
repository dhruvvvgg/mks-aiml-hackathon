/** Full-page screenshots of every page at 1440 and 390 px into ../docs/screenshots/<page>-<width>.png and, in the dark theme, <page>-<width>-dark.png (production build). */
import { chromium } from '@playwright/test';
import { spawnSync } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { BASE, CHROMIUM, ensureServer } from './server.mjs';

const PAGES = [
  ['today', '/'], ['history-data-health', '/history/data-health/'], ['history-demand-explorer', '/history/demand-explorer/'],
  ['history-anomalies', '/history/anomalies/'], ['history-stockouts', '/history/stockouts/'], ['history-lifecycle', '/history/lifecycle/'],
  ['forecast-accuracy', '/forecast/accuracy/'], ['forecast-lifecycle', '/forecast/lifecycle/'], ['forecast-p90-exposure', '/forecast/p90-exposure/'],
  ['forecast-what-if', '/forecast/what-if/'], ['forecast-macro', '/forecast/macro/'], ['act-exceptions', '/act/exceptions/'],
  ['act-download', '/act/download/'], ['glossary', '/glossary/'],
];
const WIDTHS = [[1440, 900], [390, 844]];
const THEMES = [['light', ''], ['dark', '-dark']];
const out = join(import.meta.dirname, '..', '..', 'docs', 'screenshots');
mkdirSync(out, { recursive: true });

const stop = await ensureServer();
const browser = await chromium.launch({ executablePath: CHROMIUM, args: ['--no-sandbox'] });
for (const [width, height] of WIDTHS) for (const [scheme, suffix] of THEMES) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 1, colorScheme: scheme });
  for (const [slug, path] of PAGES) {
    const page = await ctx.newPage();
    await page.goto(BASE + path);
    await page.waitForSelector('main h1');
    await page.waitForLoadState('networkidle');
    await page.waitForFunction(() => ![...document.querySelectorAll('[role="status"]')].some((n) => /^Loading/.test(n.textContent ?? '')));
    await page.waitForTimeout(800); // chart animation
    await page.screenshot({ path: join(out, `${slug}-${width}${suffix}.png`), fullPage: true });
    console.log(`${slug}-${width}${suffix}.png`);
    await page.close();
  }
  await ctx.close();
}
await browser.close();
stop();
// optional: shrink the PNGs when Python with Pillow is available
spawnSync('python3', [join(import.meta.dirname, 'shrink_png.py'), out], { stdio: 'inherit' });
