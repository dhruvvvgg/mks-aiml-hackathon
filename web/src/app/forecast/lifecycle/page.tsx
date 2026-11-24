import { Suspense } from 'react';
import type { Metadata } from 'next';
import { LifecycleView } from '@/components/forecast/LifecycleView';

export const metadata: Metadata = { title: 'Lifecycle: forecast side' };

export default function Page() {
  return (
    <Suspense>
      <LifecycleView />
    </Suspense>
  );
}
