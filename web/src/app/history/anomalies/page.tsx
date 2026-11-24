import type { Metadata } from 'next';
import { Suspense } from 'react';
import { AnomalyView } from '@/components/history/AnomalyView';

export const metadata: Metadata = { title: 'Anomaly monitor' };

export default function Page() {
  return (
    <Suspense fallback={null}>
      <AnomalyView />
    </Suspense>
  );
}
