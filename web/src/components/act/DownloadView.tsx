'use client';

import { useMemo } from 'react';
import { Download } from 'lucide-react';
import { PageFrame } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { Reveal } from '@/components/Reveal';
import { ScrollCue } from '@/components/ScrollCue';
import { Button } from '@/components/ui/button';
import { EmptyState } from '@/components/EmptyState';
import { LoadingState } from '@/components/LoadingState';
import { config } from '@/config';
import { downloadCsv, toCsv, type CsvValue } from '@/lib/csv';
import { useJson } from '@/lib/data';
import { useFilters, FILTER_KEYS, FILTER_LABELS } from '@/lib/filters';
import { formatInt } from '@/lib/format';
import { Insights } from '@/components/forecast/insights';
import { Loadable } from '@/components/forecast/Loadable';
import { Caption } from '@/components/forecast/cells';
import { familiesFor, useMatchedSeries, useSeriesFiles } from '@/components/forecast/series';
import type { Manifest } from '@/components/forecast/data';

const FILES: Array<{ path: string; title: string; what: string }> = [
  { path: 'download/forecast_p10_p50_p90.csv', title: 'Forecast with P10, P50 and P90', what: 'One row per product, region and month, with the low, central and high case, series status and revenue at P50.' },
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
          <>
            <Panel variant="primary" title="Files for the whole forecast" description="Exported from the frozen pipeline outputs. Row counts and sizes come from the export manifest.">
              <ScrollCue>
                <table className="w-full border-collapse text-label tabular-nums">
                  <caption className="sr-only">Download files</caption>
                  <thead className="bg-paper">
                    <tr>
                      <th scope="col" className="sticky left-0 z-10 bg-paper px-2 py-2 text-left font-semibold shadow-[1px_0_0_var(--color-rule)]">File</th>
                      <th scope="col" className="min-w-56 px-2 py-2 text-left font-semibold">What it holds</th>
                      <th scope="col" className="px-2 py-2 text-right font-semibold">Rows</th>
                      <th scope="col" className="px-2 py-2 text-right font-semibold">Size</th>
                      <th scope="col" className="px-2 py-2 text-left font-semibold">Download</th>
                    </tr>
                  </thead>
                  <tbody>
                    {FILES.map((f) => {
                      const info = m.files.find((x) => x.path === f.path);
                      return (
                        <tr key={f.path} className="border-t border-rule align-top">
                          <th scope="row" className="sticky left-0 z-10 bg-surface px-2 py-2 text-left font-semibold shadow-[1px_0_0_var(--color-rule)] max-sm:max-w-40">{f.title}</th>
                          <td className="min-w-56 px-2 py-2 text-ink-2">{f.what}</td>
                          <td className="px-2 py-2 text-right">{info ? formatInt(info.rows) : '-'}</td>
                          <td className="px-2 py-2 text-right">{info ? size(info.bytes) : '-'}</td>
                          <td className="px-2 py-2">
                            <a
                              href={`${config.dataBase}/${f.path}`}
                              download
                              className="inline-flex min-h-10 items-center gap-1 rounded-control border border-rule bg-surface px-3 font-medium text-history hover:bg-accent max-lg:min-h-11"
                            >
                              <Download className="size-4" aria-hidden />
                              {f.path.split('/').pop()}
                            </a>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </ScrollCue>
            </Panel>
            <FilteredPanel m={m} />
          </>
        )}
      </Loadable>
    </PageFrame>
  );
}

function FilteredPanel({ m }: { m: Manifest }) {
  const { filters } = useFilters();
  const files = useSeriesFiles(familiesFor(filters));
  const matched = useMatchedSeries(files.data, filters);
  const active = FILTER_KEYS.filter((k) => filters[k]);

  const counts = useMemo(() => {
    let hist = 0;
    let fc = 0;
    let fcSeries = 0;
    matched.forEach((r) => {
      hist += r.file.hist.demand[r.i].filter((v) => v !== null).length;
      const n = (r.file.fc.series_status[r.i] ?? '').split('').filter((c) => c !== '-').length;
      fc += n;
      if (n > 0) fcSeries += 1; // history-only series have no forecast rows, so they are not forecast series
    });
    return { hist, fc, fcSeries };
  }, [matched]);

  const label = active.length ? active.map((k) => `${FILTER_LABELS[k]}: ${filters[k]}`).join(', ') : 'all series';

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
      description={`Built in your browser from the series files for the current filters (${label}). History runs ${m.history_start} to ${m.history_end}; the forecast runs ${m.forecast_start} to ${m.forecast_end}.`}
    >
      {!files.loading && (files.error || !files.data) ? (
        <EmptyState title="Could not load the series files" hint="Run the export step (make app) so the data files exist, then reload this page." kind="error" />
      ) : (
        <Reveal ready={!files.loading} placeholder={<LoadingState what="series files" shape="table" />}>
          {matched.length === 0 ? (
            <EmptyState title="No series match these filters" hint="Broaden the selection: clear the SKU or customer first, or reset all filters." />
          ) : (
            <div className="grid gap-6 md:grid-cols-2 md:[&>*+*]:border-l md:[&>*+*]:border-rule/70 md:[&>*+*]:pl-6">
              <div className="flex min-w-0 flex-col items-start gap-2">
                <p className="font-semibold">History: recorded shipments and reconstructed demand</p>
                <p className="text-label text-ink-2 tabular-nums">{formatInt(counts.hist)} rows from {formatInt(matched.length)} series, with the data-quality flag of each month.</p>
                <Button variant="default" onClick={history} className="mt-1">
                  <Download aria-hidden />
                  Download history_filtered.csv
                </Button>
              </div>
              <div className="flex min-w-0 flex-col items-start gap-2">
                <p className="font-semibold">Forecast with P10, P50 and P90</p>
                <p className="text-label text-ink-2 tabular-nums">{formatInt(counts.fc)} rows from {formatInt(counts.fcSeries)} series. Row P10 and P90 do not add up across rows.</p>
                <Button variant="default" onClick={forecast} className="mt-1">
                  <Download aria-hidden />
                  Download forecast_filtered.csv
                </Button>
              </div>
            </div>
          )}
        </Reveal>
      )}
      <div className="mt-2">
        <Caption>A channel filter works here because the series files carry the channel of each series.</Caption>
      </div>
    </Panel>
  );
}
