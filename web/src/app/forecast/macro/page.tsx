import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Macro lead and lag' };

export default function Page() {
  return <PlaceholderPage title="Macro lead and lag" purpose="How outside indicators move relative to demand. Correlation for monitoring, not part of the forecast level." />;
}
