import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Lifecycle: history side' };

export default function Page() {
  return <PlaceholderPage title="Lifecycle: history side" purpose="Launches and end-of-life run-downs as they happened." />;
}
