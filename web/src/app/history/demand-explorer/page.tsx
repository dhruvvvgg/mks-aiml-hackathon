import type { Metadata } from 'next';
import { Suspense } from 'react';
import { DemandExplorerView } from '@/components/history/DemandExplorerView';

export const metadata: Metadata = { title: 'Demand explorer' };

export default function Page() {
  return (
    <Suspense fallback={null}>
      <DemandExplorerView />
    </Suspense>
  );
}
