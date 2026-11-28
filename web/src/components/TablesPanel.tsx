'use client';

import { useState } from 'react';
import { Panel } from '@/components/Panel';
import { Segmented } from '@/components/ui/segmented';

export interface TableChoice {
  id: string;
  /** The segmented control's label: one or two words. */
  label: string;
  /** The card's title while this table is shown. */
  title: string;
  description?: string;
  hint?: React.ReactNode;
  /** Built only while this table is the chosen one. */
  render: () => React.ReactNode;
}

/**
 * The one "Tables" card of a page: a segmented control in the card's actions (a native pop-up select on a phone) shows one table at a time, so a page holds
 * its supporting tables in one place instead of a stack of disclosures. Every table stays reachable; only the chosen one is drawn.
 */
export function TablesPanel({ tables, label = 'Table' }: { tables: readonly TableChoice[]; label?: string }) {
  const [id, setId] = useState(tables[0]?.id ?? '');
  const current = tables.find((t) => t.id === id) ?? tables[0];
  if (!current) return null;
  return (
    <Panel
      title={current.title}
      description={current.description}
      hint={current.hint}
      actions={tables.length > 1 ? <Segmented compact="lg" label={label} value={current.id} options={tables.map((t) => ({ value: t.id, label: t.label }))} onChange={setId} /> : undefined}
    >
      <div key={current.id} data-tables-panel={current.id} className="min-w-0">
        {current.render()}
      </div>
    </Panel>
  );
}
