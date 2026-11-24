import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'P90 demand exposure' };

export default function Page() {
  return <PlaceholderPage title="P90 demand exposure" purpose="What covering the high case would take. This is not a procurement plan." />;
}
