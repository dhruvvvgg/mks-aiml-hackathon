'use client';

import { Monitor, Moon, Sun } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';
import { useThemePreference, type ThemePreference } from '@/lib/theme';

const ORDER: ThemePreference[] = ['system', 'light', 'dark'];
const NAME: Record<ThemePreference, string> = { system: 'System', light: 'Light', dark: 'Dark' };
const ICON = { system: Monitor, light: Sun, dark: Moon } as const;

/**
 * One button that steps through System, Light and Dark. Its icon and label show the current choice; its accessible
 * name also says what the next press selects. `rail` is the left rail's footer row, `bar` the mobile header's icon.
 */
export function ThemeToggle({ variant }: { variant: 'rail' | 'bar' }) {
  const [pref, setPref] = useThemePreference();
  const next = ORDER[(ORDER.indexOf(pref) + 1) % ORDER.length];
  const Icon = ICON[pref];
  const label = `Theme: ${NAME[pref]}. Switch to ${NAME[next]}.`;
  if (variant === 'bar') {
    return (
      <Button variant="ghost" size="icon" className="ml-auto" aria-label={label} title={label} onClick={() => setPref(next)}>
        <Icon aria-hidden />
      </Button>
    );
  }
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={() => setPref(next)}
      className={cn(
        'flex min-h-10 w-full items-center gap-2 rounded-control px-2 text-body text-ink-2 transition-colors duration-150 ease-out hover:bg-accent hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-xl:justify-center',
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="truncate max-xl:sr-only">Theme: {NAME[pref]}</span>
    </button>
  );
}
