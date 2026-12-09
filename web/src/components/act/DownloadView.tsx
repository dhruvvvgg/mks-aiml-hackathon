'use client';

import { useMemo } from 'react';
import { Download } from 'lucide-react';
import { PageFrame } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { Reveal } from '@/components/Reveal';
import { CardGrid } from '@/components/CardGrid';
import { InsetList, ListItem } from '@/components/ui/list';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { config } from '@/config';
import { downloadCsv, toCsv, type CsvValue } from '@/lib/csv';
import { useJson } from '@/lib/data';
import { useFilters, isSet, valueLabel, FILTER_KEYS, FILTER_LABELS } from '@/lib/filters';
import { formatInt, formatUsd } from '@/lib/format';
import { Insights } from '@/components/forecast/insights';
import { Loadable } from '@/components/forecast/Loadable';
import { familiesFor, useMatchedSeries, useSeriesFiles } from '@/components/forecast/series';
import type { Manifest } from '@/components/forecast/data';

const FILES: Array<{ path: string; title: string; what: string }> = [
  { path: 'download/forecast_p10_p50_p90.csv', title: 'Forecast with P10, P50 and P90 (all series)', what: 'One row per product, region and month, with the low, central and high case, series status and revenue at P50.' },
  { path: 'download/submission.csv', title: 'submission.csv', what: 'The forecast in the submission format: date, SKU, region and forecast units.' },
  { path: 'download/exceptions_actions.csv', title: 'Exceptions: planner actions', what: 'Series-level actions with owner, risk type, units and value at risk, and confidence.' },
  { path: 'download/exceptions_list.csv', title: 'Exceptions: every flag', what: 'All exception flags with the reason, detail and units at risk.' },
  { path: 'download/dormant_accounts.csv', title: 'Dormant and lost accounts', what: 'Accounts that stopped ordering, with the P90 value at stake if they return.' },
  { path: 'download/anomaly_register.csv', title: 'Anomaly register', what: 'Every flagged point in the history with type, reason, action, confidence and effect.' },
];

const UNITS = [
  { at: config.format.million, label: 'MB' },
  { at: config.format.thousand, label: 'KB' },
];
function size(bytes: number): string {
  const u = UNITS.find((x) => bytes >= x.at);
  return u ? `${(bytes / u.at).toFixed(1)} ${u.label}` : `${formatInt(bytes)} B`;
}

export function DownloadView() {
  const manifest = useJson<Manifest>('manifest');
  return (
    <PageFrame title="Data download" insight={<Insights view="download" />}>
      <Loadable state={manifest} what="the file list" shape="table">
        {(m) => (
          <CardGrid>
            <Panel
              variant="primary"
              title="Files for the whole forecast"
              description="Exported from the frozen pipeline outputs. Select a file to download it."
              flush
            >
              <InsetList flush label="Download files">
                {FILES.map((f) => {
                  const info = m.files.find((x) => x.path === f.path);
                  return (
                    <ListItem
                      key={f.path}
                      as={FileLink}
                      href={`${config.dataBase}/${f.path}`}
                      wrapSubtitle
                      title={f.title}
                      subtitle={f.what}
                      trailing={
                        <span className="flex items-center gap-3">
                          {info ? <span className="text-footnote">{formatInt(info.rows)} rows, {size(info.bytes)}</span> : null}
                          <Download className="size-4 text-tint" aria-hidden />
                        </span>
                      }
                    />
                  );
                })}
              </InsetList>
            </Panel>
            <FilteredPanel m={m} />
          </CardGrid>
        )}
      </Loadable>
    </PageFrame>
  );
}

/** A file row: the anchor carries the download attribute. */
function FileLink({ href, className, children }: { href: string; className?: string; children?: React.ReactNode }) {
  return (
    <a href={href} download className={className}>
      {children}
    </a>
  );
}

function FilteredPanel({ m }: { m: Manifest }) {
  const { filters } = useFilters();
  const files = useSeriesFiles(familiesFor(filters));
  const matched = useMatchedSeries(files.data, filters);
  const active = FILTER_KEYS.filter((k) => isSet(filters, k));

  const counts = useMemo(() => {
    let hist = 0;
    let fc = 0;
    let fcSeries = 0;
    let histUnits = 0;
    let fcUnits = 0;
    let fcRevenue = 0;
    matched.forEach((r) => {
      r.file.hist.demand[r.i].forEach((v) => {
        if (v === null) return;
        hist += 1;
        histUnits += v;
      });
      const st = r.file.fc.series_status[r.i] ?? '';
      const n = st.split('').filter((c) => c !== '-').length;
      fc += n;
      if (n > 0) fcSeries += 1; // history-only series have no forecast rows, so they are not forecast series
      r.file.fc_months.forEach((_, k) => {
        if (st[k] === '-' || st[k] === undefined) return;
        fcUnits += r.file.fc.p50[r.i][k] ?? 0;
        fcRevenue += r.file.fc.revenue_p50_usd[r.i][k] ?? 0;
      });
    });
    return { hist, fc, fcSeries, histUnits, fcUnits, fcRevenue };
  }, [matched]);

  const label = active.length ? active.map((k) => `${FILTER_LABELS[k]}: ${valueLabel(filters, k)}`).join(', ') : 'all series';

  const history = () => {
    const header = ['Date', 'SKU_ID', 'Region', 'Family_Code', 'Customer_Name', 'Sales_Channel', 'Powertrain_Application', 'Demand_Reconstructed', 'Units_Shipped', 'Demand_Flag'];
    const rows: CsvValue[][] = [];
    matched.forEach((r) => {
      const d = r.file.hist.demand[r.i];
      const u = r.file.hist.units_sold[r.i];
      const flags = r.file.hist.demand_flag[r.i] ?? '';
      d.forEach((v, k) => {
        if (v === null) return;
        const fl = flags[k];
        rows.push([r.file.hist_months[k], r.sku, r.region, r.family, r.customer, r.channel, r.powertrain, v, u[k], fl && fl !== '-' ? r.file.legend.demand_flag[Number(fl)] : '']);
      });
    });
    downloadCsv('history_filtered.csv', toCsv(header, rows));
  };
  const forecast = () => {
    const header = ['Date', 'SKU_ID', 'Region', 'Family_Code', 'Customer_Name', 'Sales_Channel', 'Powertrain_Application', 'P10', 'P50', 'P90', 'series_status', 'revenue_p50_usd'];
    const rows: CsvValue[][] = [];
    matched.forEach((r) => {
      const st = r.file.fc.series_status[r.i] ?? '';
      r.file.fc_months.forEach((month, k) => {
        if (st[k] === '-' || st[k] === undefined) return;
        rows.push([month, r.sku, r.region, r.family, r.customer, r.channel, r.powertrain, r.file.fc.p10[r.i][k], r.file.fc.p50[r.i][k], r.file.fc.p90[r.i][k], r.file.legend.series_status[Number(st[k])], r.file.fc.revenue_p50_usd[r.i][k]]);
      });
    });
    downloadCsv('forecast_filtered.csv', toCsv(header, rows));
  };

  return (
    <Panel
      title="Filtered history and forecast"
      description={`Built in your browser for the current filters (${label}).`}
      hint={`History runs ${m.history_start} to ${m.history_end}; the forecast runs ${m.forecast_start} to ${m.forecast_end}.`}
    >
      {!files.loading && (files.error || !files.data) ? (
        <EmptyState title="Could not load the series files" hint="Run the export step (make app) so the data files exist, then reload this page." kind="error" />
      ) : (
        <Reveal ready={!files.loading} placeholder={<LoadingState what="series files" shape="table" />}>
          {matched.length === 0 ? (
            <EmptyState title="No series match these filters" hint="Broaden the selection: clear the SKU or customer first, or reset all filters." />
          ) : (
            <div data-fill="" className="flex grow flex-col justify-between gap-5">
              <dl className="grid grid-cols-3 gap-3 text-callout">
                {[
                  { k: 'Series in selection', v: formatInt(matched.length), d: `${formatInt(counts.fcSeries)} with a forecast` },
                  { k: 'History demand', v: formatInt(counts.histUnits), d: `units, ${m.history_start} to ${m.history_end}` },
                  { k: 'Forecast P50', v: formatInt(counts.fcUnits), d: `units, ${formatUsd(counts.fcRevenue)}` },
                ].map((x) => (
                  <div key={x.k} className="flex min-w-0 flex-col rounded-group bg-fill-4 p-3">
                    <dt className="text-footnote text-ink-2">{x.k}</dt>
                    <dd className="truncate text-headline font-semibold tabular-nums" title={x.v}>{x.v}</dd>
                    <dd className="truncate text-footnote tabular-nums text-ink-2" title={x.d}>{x.d}</dd>
                  </div>
                ))}
              </dl>
              <div className="flex min-w-0 flex-col items-start gap-2">
                <h3 className="text-headline font-semibold">History: recorded shipments and reconstructed demand</h3>
                <p className="text-callout text-ink-2 tabular-nums">{formatInt(counts.hist)} rows from {formatInt(matched.length)} series, with the data-quality flag of each month.</p>
                <Button variant="bordered" onClick={history} className="mt-1">
                  <Download aria-hidden />
                  Download history_filtered.csv
                </Button>
              </div>
              <div className="flex min-w-0 flex-col items-start gap-2">
                <h3 className="text-headline font-semibold">Forecast with P10, P50 and P90 (current filters)</h3>
                <p className="text-callout text-ink-2 tabular-nums">{formatInt(counts.fc)} rows from {formatInt(counts.fcSeries)} series. Row P10 and P90 do not add up across rows.</p>
                <Button variant="bordered" onClick={forecast} className="mt-1">
                  <Download aria-hidden />
                  Download forecast_filtered.csv
                </Button>
              </div>
            </div>
          )}
        </Reveal>
      )}
      <p className="mt-4 text-footnote text-ink-2">A channel filter works here because the series files carry the channel of each series.</p>
    </Panel>
  );
}
