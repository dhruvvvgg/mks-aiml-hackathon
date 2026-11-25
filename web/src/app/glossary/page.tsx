import type { Metadata } from 'next';
import { PageFrame } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { GLOSSARY } from '@/lib/glossary';

export const metadata: Metadata = { title: 'Glossary' };

export default function GlossaryPage() {
  return (
    <PageFrame title="Glossary">
      <Panel variant="plain" title="Plain-words definitions" description="Every term used on the other pages, in one line each.">
        <dl className="grid gap-x-6 gap-y-3 md:grid-cols-2">
          {GLOSSARY.map((entry) => (
            <div key={entry.term} id={entry.term.toLowerCase().replace(/[^a-z0-9]+/g, '-')} className="min-w-0">
              <dt className="font-semibold text-ink">{entry.term}</dt>
              <dd className="max-w-prose text-ink-2">{entry.definition}</dd>
            </div>
          ))}
        </dl>
      </Panel>
    </PageFrame>
  );
}
