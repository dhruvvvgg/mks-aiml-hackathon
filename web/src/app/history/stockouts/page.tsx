import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Stockouts and lost sales' };

export default function Page() {
  return <PlaceholderPage title="Stockouts and lost sales" purpose="Estimated lost demand, kept apart from confirmed backorders, by family, month and reason." />;
}
