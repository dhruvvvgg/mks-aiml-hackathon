'use client';

import { useMemo } from 'react';
import { BarCompare } from '@/components/forecast/BarCompare';
import { Panel } from '@/components/Panel';
import { config } from '@/config';
import { colors } from '@/lib/chartTheme';
import { formatInt, formatMonthLabel } from '@/lib/format';

export interface Top30Basis {
  impact_field: string;
  impact_rule: string;
  scope: string;
}

export interface Top30Row {
  rank: number;
  id: string;
  type: string;
  date: string | null;
  sku: string | null;
  region: string | null;
  impact: number;
  detail: string | null;
}

const NAME = 'Units changed';

/** The largest unit corrections by units changed, one horizontal bar each, labelled "SKU, Region, Month". Whole portfolio: the filters do not narrow it. */
export function Top30Chart({ rows, basis }: { rows: Top30Row[]; basis: Top30Basis | null }) {
  const categories = useMemo(() => rows.map((r) => [r.sku, r.region, r.date ? formatMonthLabel(r.date) : null].filter(Boolean).join(', ')), [rows]);
  const series = useMemo(() => [{ name: NAME, data: rows.map((r) => r.impact), color: colors.history }], [rows]);
  // one bar per row at the standard row height; the standard size stops at the bar-list maximum, so the plot's floor is raised here
  const plot = rows.length * config.chart.barRow + config.chart.barPad;
  return (
    <Panel
      variant="primary"
      title={`${formatInt(rows.length)} largest unit corrections by impact`}
      description={`Unit corrections only, largest first, measured as ${basis?.impact_rule ?? 'units changed'}. Real events and restated duplicates have no impact in units and are ranked in the list below.`}
      hint={basis ? <p>Ranked by {basis.impact_field}, the same field as the ranked list below. Covers {basis.scope}. Whole portfolio: the filters do not narrow this chart.</p> : undefined}
    >
      <div data-testid="top30-chart" style={{ ['--bars-h' as string]: `${plot}px` }} className="flex flex-col [&_[data-chart-box]]:min-h-(--bars-h)">
        <BarCompare
          horizontal
          categories={categories}
          series={series}
          format={formatInt}
          size={{ bars: rows.length }}
          label={`The ${formatInt(rows.length)} largest unit corrections by units changed, labelled by SKU, region and month`}
        />
      </div>
    </Panel>
  );
}
