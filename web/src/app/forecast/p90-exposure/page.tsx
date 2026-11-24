import { Suspense } from 'react';
import type { Metadata } from 'next';
import { P90View } from '@/components/forecast/P90View';

export const metadata: Metadata = { title: 'P90 demand exposure' };

export default function Page() {
  return (
    <Suspense>
      <P90View />
    </Suspense>
  );
}
