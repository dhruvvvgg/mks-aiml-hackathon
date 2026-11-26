'use client';

import Link from 'next/link';
import { Panel } from '@/components/Panel';
import { formatMonthLabel, formatMonths } from '@/lib/format';
import type { LandingFile } from '@/lib/dataTypes';
import { ROUTES, skuHref } from '@/lib/links';
import { monthsBetween } from '@/lib/months';

/**
 * Today: launches, end-of-life dates, list-price rises and customer shutdowns (the Orion retooling) inside the
 * forecast window. Dates come from landing.json (the same upcoming list as lifecycle.json); holidays are left out.
 */

interface EventItem {
  key: string;
  date: string;
  kind: string;
  title: string;
  detail?: string;
  href: string;
}

const HOLIDAY = 'Holiday';

export function buildEvents(upcoming: LandingFile['landing']['upcoming'], skuNames: Record<string, string>): EventItem[] {
  const name = (sku: string) => (skuNames[sku] ? `${sku} ${skuNames[sku]}` : sku);
  const items: EventItem[] = [
    ...upcoming.launches.map((l) => ({
      key: `launch-${l.SKU_ID}`,
      date: l.Launch_Date,
      kind: 'Launch',
      title: name(l.SKU_ID),
      detail: l.Replaces_SKU ? `Replaces ${l.Replaces_SKU}` : undefined,
      href: skuHref(ROUTES.lifecycleForecast, l.SKU_ID),
    })),
    ...upcoming.eols.map((e) => ({
      key: `eol-${e.SKU_ID}`,
      date: e.EOL_Date,
      kind: 'End of life',
      title: name(e.SKU_ID),
      detail: e.Lifecycle_Status,
      href: skuHref(ROUTES.lifecycleForecast, e.SKU_ID),
    })),
    ...upcoming.price_rises.map((p) => ({
      key: p.Event_ID,
      date: p.Start_Date,
      kind: 'Price rise',
      title: p.Description,
      href: ROUTES.whatIf,
    })),
    ...upcoming.events
      .filter((e) => e.Event_Type !== HOLIDAY)
      .map((e) => ({
        key: e.Event_ID,
        date: e.Start_Date,
        kind: e.Event_Type === 'Customer Event' ? 'Customer shutdown' : e.Event_Type,
        title: e.Description,
        detail: e.End_Date !== e.Start_Date ? `${formatMonthLabel(e.Start_Date)} to ${formatMonthLabel(e.End_Date)}` : undefined,
        href: ROUTES.whatIf,
      })),
  ];
  return items.sort((a, b) => a.date.localeCompare(b.date));
}

export function UpcomingEvents({
  upcoming,
  skuNames,
  forecastStart,
  className,
}: {
  className?: string;
  upcoming: LandingFile['landing']['upcoming'];
  skuNames: Record<string, string>;
  forecastStart: string | null;
}) {
  const items = buildEvents(upcoming, skuNames);
  return (
    <Panel
      className={className}
      title="Upcoming events"
      description={forecastStart ? `Inside the forecast window, counted from ${formatMonthLabel(forecastStart)}.` : 'Inside the forecast window.'}
    >
      <ul className="flex flex-col divide-y divide-rule">
        {items.map((e) => {
          const away = forecastStart ? monthsBetween(forecastStart, e.date) : null;
          return (
            <li key={e.key} className="first:pt-0 last:pb-0">
              <Link
                href={e.href}
                className="-mx-2 flex min-h-11 flex-col gap-0.5 rounded-control px-2 py-2 interactive hover:bg-accent"
              >
                <span className="flex flex-wrap items-baseline justify-between gap-x-2 text-label">
                  <span className="font-semibold text-ink">
                    {formatMonthLabel(e.date)} <span className="font-normal text-ink-2">· {e.kind}</span>
                  </span>
                  {away != null && away >= 0 ? <span className="tabular-nums text-ink-2">{away === 0 ? 'first forecast month' : `in ${formatMonths(away)}`}</span> : null}
                </span>
                <span className="text-label text-ink">
                  {e.title}
                  {e.detail ? <span className="text-ink-2"> · {e.detail}</span> : null}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
