import { Suspense } from 'react';
import type { Metadata } from 'next';
import { MacroView } from '@/components/forecast/MacroView';

export const metadata: Metadata = { title: 'Macro lead and lag' };

export default function Page() {
  return (
    <Suspense>
      <MacroView />
    </Suspense>
  );
}
