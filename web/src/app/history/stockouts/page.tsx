import type { Metadata } from 'next';
import { Suspense } from 'react';
import { StockoutsView } from '@/components/history/StockoutsView';

export const metadata: Metadata = { title: 'Stockouts and lost sales' };

export default function Page() {
  return (
    <Suspense fallback={null}>
      <StockoutsView />
    </Suspense>
  );
}
