import { spawn } from 'node:child_process';
import { existsSync } from 'node:fs';

export const BASE = 'http://localhost:4173';
export const CHROMIUM = process.env.CHROMIUM_PATH ?? (existsSync('/opt/pw-browsers/chromium') ? '/opt/pw-browsers/chromium' : undefined);

const up = async () => {
  try {
    return (await fetch(BASE + '/')).ok;
  } catch {
    return false;
  }
};

/** Start `serve out` if nothing listens on 4173. Returns a stop function. */
export async function ensureServer() {
  if (await up()) return () => {};
  const child = spawn('npx', ['serve', 'out', '-l', '4173', '--no-clipboard'], { stdio: 'ignore', detached: false });
  for (let i = 0; i < 60 && !(await up()); i++) await new Promise((r) => setTimeout(r, 500));
  if (!(await up())) throw new Error('static server did not start; run `npm run build` first');
  return () => child.kill();
}
