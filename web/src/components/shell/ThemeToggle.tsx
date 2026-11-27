'use client';

import { Monitor, Moon, Sun } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import { useThemePreference, type ThemePreference } from '@/lib/theme';
import { config } from '@/config';

const ORDER: ThemePreference[] = ['system', 'light', 'dark'];
const NAME: Record<ThemePreference, string> = { system: 'System', light: 'Light', dark: 'Dark' };
const ICON = { system: Monitor, light: Sun, dark: Moon } as const;

/**
 * One button that steps through System, Light and Dark. Its icon and label show the current choice; its accessible
 * name also says what the next press selects.
 *   sidebar  the footer row of the sidebar: icon and label from lg, an icon with a tooltip on the md to lg rail
 *   sheet    the same row, always with its label, at the foot of the phone menu
 *   bar      an icon button in the toolbar, for phones
 */
export function ThemeToggle({ variant, className }: { variant: 'sidebar' | 'sheet' | 'bar'; className?: string }) {
  const [pref, setPref] = useThemePreference();
  const next = ORDER[(ORDER.indexOf(pref) + 1) % ORDER.length];
  const Icon = ICON[pref];
  const label = `Theme: ${NAME[pref]}. Switch to ${NAME[next]}.`;
  if (variant === 'bar') {
    return (
      <Button variant="plain" size="icon" className={className} aria-label={label} title={label} onClick={() => setPref(next)}>
        <Icon aria-hidden />
      </Button>
    );
  }
  const rail = variant === 'sidebar';
  const button = (
    <button
      type="button"
      aria-label={label}
      title={rail ? undefined : label}
      onClick={() => setPref(next)}
      className={cn(
        'interactive flex min-h-9 w-full items-center gap-2.5 rounded-control px-2.5 text-callout font-medium text-ink-2 hover:bg-sidebar-hover hover:text-ink focus-visible:outline-2 focus-visible:outline-focus',
        variant === 'sheet' && 'min-h-11',
        rail && 'max-lg:justify-center max-lg:px-0',
        className,
      )}
    >
      <Icon className="size-[18px] shrink-0" strokeWidth={config.icon.stroke} aria-hidden />
      <span className={cn('truncate', rail && 'max-lg:sr-only')}>Theme: {NAME[pref]}</span>
    </button>
  );
  return rail ? (
    <Tooltip label={`Theme: ${NAME[pref]}`} className="lg:hidden">
      {button}
    </Tooltip>
  ) : (
    button
  );
}
