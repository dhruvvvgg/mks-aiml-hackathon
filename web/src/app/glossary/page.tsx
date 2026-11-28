import type { Metadata } from 'next';
import { GlossaryList } from '@/components/GlossaryList';
import { PageFrame } from '@/components/PageFrame';

export const metadata: Metadata = { title: 'Glossary' };

export default function GlossaryPage() {
  return (
    <PageFrame title="Glossary" insight={<p className="max-w-[80ch] text-footnote text-ink-2">Every term used on the other pages, in plain words, one line each.</p>}>
      <GlossaryList />
    </PageFrame>
  );
}
