import type { Metadata } from 'next';
import '@fontsource/barlow/latin-400.css';
import '@fontsource/barlow/latin-500.css';
import '@fontsource/barlow/latin-600.css';
import '@fontsource/barlow-semi-condensed/latin-500.css';
import '@fontsource/barlow-semi-condensed/latin-600.css';
import '@fontsource/barlow-semi-condensed/latin-700.css';
import './globals.css';
import { THEME_INIT_SCRIPT } from '@/lib/themeScript';
import { AppShell } from '@/components/shell/AppShell';

export const metadata: Metadata = {
  title: { default: 'Celeris demand dashboard', template: '%s | Celeris demand dashboard' },
  description: 'Monthly demand planning: cleaned history, the 19-month forecast with P10, P50 and P90, and what to act on.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="font-sans text-body text-ink antialiased">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
