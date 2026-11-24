import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Data download' };

export default function Page() {
  return <PlaceholderPage title="Data download" purpose="CSV files for the filtered history, the forecast, the exceptions and the anomaly register." />;
}
