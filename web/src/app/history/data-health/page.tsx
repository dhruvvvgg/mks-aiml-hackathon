import type { Metadata } from 'next';
import { PlaceholderPage } from '@/components/PlaceholderPage';

export const metadata: Metadata = { title: 'Data health' };

export default function Page() {
  return <PlaceholderPage title="Data health" purpose="Issues by type and source file, rows affected, and units before and after cleaning." />;
}
