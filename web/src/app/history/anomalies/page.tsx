import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Anomaly monitor' };

export default function Page() {
  return <PlaceholderPage title="Anomaly monitor" purpose="Flagged points on the time series with their type, reason and action." />;
}
