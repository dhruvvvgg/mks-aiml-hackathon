/**
 * Lighthouse (desktop preset) on the served production build for three pages, plus the filter-change time.
 * Writes e2e/results/lighthouse.json. Usage: npm run build && node e2e/lighthouse.mjs [lighthouse.md path]
 */
import { chromium } from '@playwright/test';
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { BASE, CHROMIUM, ensureServer } from './server.mjs';

const RUNS = 3;
const TIMING_RUNS = 5;
const PAGES = ['/', '/forecast/accuracy/', '/history/demand-explorer/'];
const results = join(import.meta.dirname, 'results');
mkdirSync(results, { recursive: true });
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];

function lighthouse(path) {
  const out = join(results, 'lh-tmp.json');
  const r = spawnSync('npx', ['lighthouse', BASE + path, '--preset=desktop', '--output=json', `--output-path=${out}`, '--quiet',
    '--only-categories=performance,accessibility,best-practices', `--chrome-path=${CHROMIUM}`, '--chrome-flags=--headless --no-sandbox'], { encoding: 'utf8' });
  if (r.status !== 0) throw new Error(r.stderr);
  const j = JSON.parse(readFileSync(out, 'utf8'));
  rmSync(out);
  const a = j.audits;
  return {
    performance: Math.round(j.categories.performance.score * 100),
    accessibility: Math.round(j.categories.accessibility.score * 100),
    best_practices: Math.round(j.categories['best-practices'].score * 100),
    lcp_ms: Math.round(a['largest-contentful-paint'].numericValue),
    fcp_ms: Math.round(a['first-contentful-paint'].numericValue),
    tbt_ms: Math.round(a['total-blocking-time'].numericValue),
    cls: Number(a['cumulative-layout-shift'].numericValue.toFixed(3)),
    transfer_kb: Math.round(a['total-byte-weight'].numericValue / 1024),
  };
}

const stop = await ensureServer();
const lh = {};
for (const path of PAGES) {
  const runs = Array.from({ length: RUNS }, () => lighthouse(path));
  const mid = [...runs].sort((a, b) => a.performance - b.performance || a.lcp_ms - b.lcp_ms)[Math.floor(RUNS / 2)];
  lh[path] = { median_run: mid, runs };
  console.log(path, mid);
}

/** Filter change: click an option, time until the page's charts report a new render (data-render-seq). */
async function timeFilterChanges(page, path, field, options) {
  await page.goto(BASE + path);
  await page.waitForSelector('main h1');
  await page.waitForLoadState('networkidle');
  await page.waitForSelector('[data-render-seq]');
  const times = [];
  for (const option of options) {
    await page.getByRole('combobox', { name: new RegExp(`^${field}:`) }).click();
    const item = page.getByRole('option', { name: option }).first();
    await item.waitFor();
    const ms = await item.evaluate(
      (el) =>
        new Promise((resolve) => {
          const charts = [...document.querySelectorAll('[data-render-seq]')];
          const before = charts.map((c) => c.getAttribute('data-render-seq'));
          const start = performance.now();
          const check = () => {
            const now = [...document.querySelectorAll('[data-render-seq]')];
            if (now.some((c, i) => c.getAttribute('data-render-seq') !== before[i]) || now.length !== before.length) {
              obs.disconnect();
              resolve(performance.now() - start);
            }
          };
          const obs = new MutationObserver(check);
          obs.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-render-seq'] });
          el.click();
        }),
    );
    times.push(Math.round(ms));
    await page.waitForTimeout(400);
  }
  return times;
}

const browser = await chromium.launch({ executablePath: CHROMIUM, args: ['--no-sandbox'] });
const page = await (await browser.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
const filterTiming = {};
const fams = [/^BSS/, /^CSS/, /^ELA/, /^HYD/, /^PMP/, /^PTC/, /^THM/];
for (const path of ['/', '/history/demand-explorer/']) {
  // cold: each family is chosen for the first time (its series file is fetched when the page needs it)
  const cold = await timeFilterChanges(page, path, 'Family', fams.slice(0, TIMING_RUNS));
  // warm: the same families again, files already cached
  const warm = await timeFilterChanges(page, path, 'Family', fams.slice(0, TIMING_RUNS));
  // region changes within a family
  filterTiming[path] = { family_first_visit_ms: cold, family_cached_ms: warm, median_first_visit_ms: median(cold), median_cached_ms: median(warm) };
  console.log(path, filterTiming[path]);
}
await browser.close();
stop();

const out = { tool: 'lighthouse (desktop preset), headless chromium, local static server, 3 runs per page', lighthouse: lh, filter_change: filterTiming };
writeFileSync(join(results, 'lighthouse.json'), JSON.stringify(out, null, 2) + '\n');
