import { Suspense } from 'react';
import type { Metadata } from 'next';
import { DownloadView } from '@/components/act/DownloadView';

export const metadata: Metadata = { title: 'Data download' };

export default function Page() {
  return (
    <Suspense>
      <DownloadView />
    </Suspense>
  );
}
