import { existsSync } from 'node:fs';
import { defineConfig } from '@playwright/test';

/** The production build (out/) served statically. Run `npm run build` first. */
const PORT = 4173;
const CHROMIUM_FALLBACK = '/opt/pw-browsers/chromium';
const executablePath = process.env.CHROMIUM_PATH ?? (existsSync(CHROMIUM_FALLBACK) ? CHROMIUM_FALLBACK : undefined);

export default defineConfig({
  testDir: 'e2e',
  testMatch: /.*\.spec\.ts/,
  fullyParallel: true,
  workers: 4,
  timeout: 90_000,
  reporter: [['list']],
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: 'off',
    launchOptions: { executablePath, args: ['--no-sandbox'] },
  },
  webServer: {
    command: 'npm run serve',
    url: `http://localhost:${PORT}/`,
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
