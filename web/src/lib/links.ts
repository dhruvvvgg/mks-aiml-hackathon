/**
 * Cross-page links. One place for the query contract between pages.
 *   exceptionHref(series)  /act/exceptions/?series=PTC-005%20%7C%20North%20America
 *       The exception list reads `series` (the "SKU | Region" text of actions.json / exception rows) and scrolls to
 *       or highlights that row. Filters are not carried: the series is already specific.
 *   skuHref(path, sku)      path with ?sku=... for pages that read the shared SKU filter
 */

export const ROUTES = {
  exceptions: '/act/exceptions/',
  lifecycleForecast: '/forecast/lifecycle/',
  whatIf: '/forecast/what-if/',
  accuracy: '/forecast/accuracy/',
  p90Exposure: '/forecast/p90-exposure/',
  download: '/act/download/',
} as const;

export function exceptionHref(series?: string): string {
  if (!series) return ROUTES.exceptions;
  return `${ROUTES.exceptions}?${new URLSearchParams({ series }).toString()}`;
}

export function skuHref(path: string, sku: string): string {
  return `${path}?${new URLSearchParams({ sku }).toString()}`;
}
