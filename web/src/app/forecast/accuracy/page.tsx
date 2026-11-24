import { Suspense } from 'react';
import type { Metadata } from 'next';
import { AccuracyView } from '@/components/forecast/AccuracyView';

export const metadata: Metadata = { title: 'Forecast and accuracy' };

export default function Page() {
  return (
    <Suspense>
      <AccuracyView />
    </Suspense>
  );
}
