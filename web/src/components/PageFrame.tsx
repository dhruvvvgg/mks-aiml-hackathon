import { Suspense } from 'react';
import { ContextBar, ContextBarLive, type ContextBarProps } from '@/components/shell/ContextBar';
import { PageHeader } from '@/components/PageHeader';

interface PageFrameProps {
  title: string;
  /** Context bar data; omitted fields show as not loaded yet. */
  context?: Omit<ContextBarProps, 'filters'>;
  /** The insight sentence slot. */
  insight?: React.ReactNode;
  children: React.ReactNode;
}

/** Context bar, page title with insight, then the page body. Every page uses this. */
export function PageFrame({ title, context, insight, children }: PageFrameProps) {
  return (
    <>
      <Suspense fallback={<ContextBar filters={{}} {...context} />}>
        <ContextBarLive {...context} />
      </Suspense>
      <div className="flex flex-col gap-4 p-4">
        <PageHeader title={title}>{insight}</PageHeader>
        {children}
      </div>
    </>
  );
}
