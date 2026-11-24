import { PageHeader } from '@/components/PageHeader';
import type { ContextBarProps } from '@/components/shell/ContextBar';

interface PageFrameProps {
  title: string;
  /** Ignored: the AppShell renders the context bar from useSelection() for every page. Kept so old callers compile. */
  context?: Omit<ContextBarProps, 'filters'>;
  /** The insight sentence slot (usually <Insight view="..." />). */
  insight?: React.ReactNode;
  children: React.ReactNode;
}

/** Page title with insight, then the page body. The context bar sits above it, in the AppShell. */
export function PageFrame({ title, insight, children }: PageFrameProps) {
  return (
    <div className="flex flex-col gap-4 p-4">
      <PageHeader title={title}>{insight}</PageHeader>
      {children}
    </div>
  );
}
