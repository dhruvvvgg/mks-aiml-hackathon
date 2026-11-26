import { PageFrame } from '@/components/PageFrame';
import { Panel } from '@/components/Panel';
import { EmptyState } from '@/components/EmptyState';

interface PlaceholderPageProps {
  title: string;
  /** What this page will show once data is loaded. */
  purpose: string;
}

export function PlaceholderPage({ title, purpose }: PlaceholderPageProps) {
  return (
    <PageFrame title={title}>
      <Panel title={title} description={purpose}>
        <EmptyState
          title="Data not loaded yet"
          hint="Run the export step (make app) so the data files exist, then reload this page. Until then this view has nothing to draw."
        />
      </Panel>
    </PageFrame>
  );
}
