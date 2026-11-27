'use client';

import Link from 'next/link';
import { config } from '@/config';
import { Panel } from '@/components/Panel';
import { Disclosure } from '@/components/ui/disclosure';
import { InsetList, ListItem } from '@/components/ui/list';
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

const FIRST_SHOWN = config.windows.eventsShown;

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
  const row = (e: EventItem) => {
    const away = forecastStart ? monthsBetween(forecastStart, e.date) : null;
    return (
      <ListItem
        key={e.key}
        as={Link}
        href={e.href}
        leading={<span className="w-16 text-left text-footnote font-semibold tabular-nums text-ink-2">{formatMonthLabel(e.date)}</span>}
        title={e.title}
        subtitle={e.detail ? `${e.kind} · ${e.detail}` : e.kind}
        trailing={away != null && away >= 0 ? <span className="text-footnote">{away === 0 ? 'first forecast month' : `in ${formatMonths(away)}`}</span> : undefined}
      />
    );
  };
  const rest = items.slice(FIRST_SHOWN);
  return (
    <Panel
      className={className}
      title="Upcoming events"
      description={forecastStart ? `Inside the forecast window, counted from ${formatMonthLabel(forecastStart)}.` : 'Inside the forecast window.'}
      bodyClassName="px-0 pb-0"
    >
      <InsetList flush label="Upcoming events">
        {items.slice(0, FIRST_SHOWN).map(row)}
      </InsetList>
      {rest.length > 0 ? (
        <Disclosure className="border-t border-rule px-2.5" bodyClassName="-mx-2.5" summary={`${rest.length} more events`} buttonClassName="min-h-11 text-callout">
          <InsetList flush label="More upcoming events">
            {rest.map(row)}
          </InsetList>
        </Disclosure>
      ) : null}
    </Panel>
  );
}
