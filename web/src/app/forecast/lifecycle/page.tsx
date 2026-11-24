import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Lifecycle: forecast side' };

export default function Page() {
  return <PlaceholderPage title="Lifecycle: forecast side" purpose="Planned run-downs and launches with their forecast bands." />;
}
