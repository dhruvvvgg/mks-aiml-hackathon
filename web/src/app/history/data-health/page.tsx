import type { Metadata } from 'next';
import { Suspense } from 'react';
import { DataHealthView } from '@/components/history/DataHealthView';

export const metadata: Metadata = { title: 'Data health' };

export default function Page() {
  return (
    <Suspense fallback={null}>
      <DataHealthView />
    </Suspense>
  );
}
