import { Suspense } from 'react';
import type { Metadata } from 'next';
import { WhatIfView } from '@/components/forecast/WhatIfView';

export const metadata: Metadata = { title: 'What-if and scenarios' };

export default function Page() {
  return (
    <Suspense>
      <WhatIfView />
    </Suspense>
  );
}
