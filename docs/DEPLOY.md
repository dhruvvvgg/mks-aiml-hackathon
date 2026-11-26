# Deploy

The dashboard is a static site. It needs no server and no environment variables. The exported data is committed in `web/public/data/`, so the host does not run Python.

## Vercel

Import the repository in Vercel (New Project), pick branch `build/main` or the branch you merge to, then set:

| Setting | Value |
|---|---|
| Root Directory | `web` |
| Framework Preset | Other (no framework: the site is plain static files) |
| Install Command | `npm ci --include=dev` |
| Build Command | `npm run build` |
| Output Directory | `out` |
| Node.js Version | 22.x (`web/package.json` `engines`: `>=20.9.0`; built locally on 22.23.5) |
| Environment Variables | none |

Notes:

- `next build` writes the static site to `web/out/` because `web/next.config.mjs` sets `output: 'export'`. Use the Other preset with output `out`. With the Next.js preset the deploy fails looking for `routes-manifest.json`, because a static export has no server routes.
- Vercel installs with production settings, so a plain `npm ci` drops dev packages, TypeScript among them, and the build then cannot resolve the `@/` paths in `tsconfig.json`. Keep `--include=dev` on the install. Locally `npm ci && npm run build` inside `web/` is enough. Versions are pinned in `web/package.json` and `web/package-lock.json`.
- Fonts are self-hosted (`@fontsource`), so the build makes no font requests.

## URLs

Routes end with a slash (`trailingSlash: true`). Filters are query parameters on any route.

| URL | Page |
|---|---|
| `/` | Today |
| `/history/data-health/`, `/history/demand-explorer/`, `/history/anomalies/`, `/history/stockouts/`, `/history/lifecycle/` | History |
| `/forecast/accuracy/`, `/forecast/lifecycle/`, `/forecast/p90-exposure/`, `/forecast/what-if/`, `/forecast/macro/` | Forecast |
| `/act/exceptions/`, `/act/download/` | Act |
| `/glossary/` | Glossary |
| `/data/*.json`, `/data/download/*.csv` | exported data |

Example with filters: `/?family=PTC&region=Asia%20Pacific`. Example exception link: `/act/exceptions/?series=PTC-005%20%7C%20Asia%20Pacific`.

## Run it locally

From the repository root, with Python 3.13 and Node 20.9 or newer:

```bash
make app         # export the data, npm ci, then the dev server (next dev)
make app-build   # export the data, npm ci, then the production build in web/out
```

Both targets are in the `Makefile`. `make app` serves on the Next.js default, http://localhost:3000.

To serve the production build the way the tests do:

```bash
cd web
npm ci && npm run build
npm run serve    # serve out -l 4173, then open http://localhost:4173
```

## Export the data again

Only needed when the frozen outputs change (which needs a new freeze, see `docs/FREEZE.md`):

```bash
PYTHONPATH=src python3 -m export_web
```

It rewrites `web/public/data/` and `web/public/data/manifest.json`. Commit the result, then redeploy. Check it with:

```bash
PYTHONPATH=src python3 -m pytest -q tests/test_export_web.py tests/test_freeze.py
```

## Checks before a deploy

```bash
cd web
npm ci
npm run typecheck
npm test               # Vitest
npm run check:numbers
npm run build
npm run test:e2e       # Playwright, serves web/out on port 4173
```

Playwright needs a Chromium; set `CHROMIUM_PATH` if it is not at `/opt/pw-browsers/chromium` (`web/playwright.config.ts`). See [DASHBOARD.md](DASHBOARD.md) for what each check covers.
