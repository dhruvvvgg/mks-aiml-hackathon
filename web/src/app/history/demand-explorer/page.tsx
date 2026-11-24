import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Demand explorer' };

export default function Page() {
  return <PlaceholderPage title="Demand explorer" purpose="Drill down from family to SKU, region and customer: seasonality, zero months and lifecycle." />;
}
