import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Exception list' };

export default function Page() {
  return <PlaceholderPage title="Exception list" purpose="Series-level actions with owner, risk type, units, value at risk and confidence." />;
}
