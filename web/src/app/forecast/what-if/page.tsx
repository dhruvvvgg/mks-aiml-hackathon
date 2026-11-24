import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'What-if and scenarios' };

export default function Page() {
  return <PlaceholderPage title="What-if and scenarios" purpose="Stored scenarios, each with the one assumption it changes and its effect on units." />;
}
