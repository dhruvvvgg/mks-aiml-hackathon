import type { Metadata } from 'next';
import { Suspense } from 'react';
import { LifecycleView } from '@/components/history/LifecycleView';

export const metadata: Metadata = { title: 'Lifecycle: history side' };

export default function Page() {
  return (
    <Suspense fallback={null}>
      <LifecycleView />
    </Suspense>
  );
}
