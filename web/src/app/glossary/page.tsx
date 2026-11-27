import type { Metadata } from 'next';
import { PageFrame } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { GLOSSARY } from '@/lib/glossary';

export const metadata: Metadata = { title: 'Glossary' };

export default function GlossaryPage() {
  return (
    <PageFrame title="Glossary" insight={<p className="max-w-[80ch] text-subheadline text-ink-2">Every term used on the other pages, in plain words, one line each.</p>}>
      <Panel title="Terms">
        <dl className="grid gap-x-8 gap-y-5 md:grid-cols-2">
          {GLOSSARY.map((entry) => (
            <div key={entry.term} id={entry.term.toLowerCase().replace(/[^a-z0-9]+/g, '-')} className="min-w-0">
              <dt className="text-body font-semibold text-ink">{entry.term}</dt>
              <dd className="mt-0.5 max-w-prose text-callout text-ink-2">{entry.definition}</dd>
            </div>
          ))}
        </dl>
      </Panel>
    </PageFrame>
  );
}
