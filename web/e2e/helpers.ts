import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { ConsoleMessage, Page } from '@playwright/test';

const DATA = join(__dirname, '..', 'public', 'data');
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const readData = <T = any>(file: string): T => JSON.parse(readFileSync(join(DATA, file), 'utf8')) as T;
export const manifest = () => readData<{ history_end: string; forecast_start: string }>('manifest.json');

/** Collect console errors, page errors, failed requests and HTTP errors. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on('console', (m: ConsoleMessage) => {
    if (m.type() === 'error') errors.push(`console: ${m.text()} @ ${m.location().url}`);
  });
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('requestfailed', (r) => errors.push(`requestfailed: ${r.url()}`));
  page.on('response', (r) => {
    if (r.status() >= 400) errors.push(`http ${r.status()}: ${r.url()}`);
  });
  return errors;
}

export function queryString(filters: Record<string, string>): string {
  const q = new URLSearchParams(filters).toString();
  return q ? `?${q}` : '';
}

/** Wait until the page has rendered: a heading, no "Loading" status, network idle and every chart drawn. */
export async function settle(page: Page) {
  await page.waitForSelector('main h1', { timeout: 30_000 });
  await page.waitForLoadState('networkidle');
  await page.waitForFunction(
    () => ![...document.querySelectorAll('[role="status"]')].some((n) => /^Loading/.test(n.textContent ?? '')),
    undefined,
    { timeout: 30_000 },
  );
  await page.waitForFunction(
    () => [...document.querySelectorAll('[role="img"][aria-label]')].every((c) => c.querySelector('canvas, svg') !== null),
    undefined,
    { timeout: 30_000 },
  );
}
