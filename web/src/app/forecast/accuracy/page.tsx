import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Forecast and accuracy' };

export default function Page() {
  return <PlaceholderPage title="Forecast and accuracy" purpose="The forecast against history with its P10 to P90 band, and backtest accuracy next to seasonal naive." />;
}
