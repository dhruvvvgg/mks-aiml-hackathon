import { Suspense } from 'react';
import type { Metadata } from 'next';
import { ExceptionsView } from '@/components/act/ExceptionsView';

export const metadata: Metadata = { title: 'Exception list' };

export default function Page() {
  return (
    <Suspense>
      <ExceptionsView />
    </Suspense>
  );
}
