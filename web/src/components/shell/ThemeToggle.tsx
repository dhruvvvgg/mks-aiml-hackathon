'use client';

import { ChevronsUpDown, Monitor, Moon, Sun } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Menu, MenuItem } from '@/components/ui/menu';
import { Tooltip } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';
import { useThemePreference, type ThemePreference } from '@/lib/theme';
import { config } from '@/config';

const ORDER: ThemePreference[] = ['system', 'light', 'dark'];
const NAME: Record<ThemePreference, string> = { system: 'System', light: 'Light', dark: 'Dark' };
const ICON = { system: Monitor, light: Sun, dark: Moon } as const;

/**
 * One pop-up button for the theme: it shows the current choice, and opens a menu of System, Light and Dark, each with its icon
 * and a check on the current one. One press to open and one to choose. The button's accessible name is "Theme: Light" (the
 * current choice); the menu items are menuitemradio rows.
 *   sidebar  the footer row of the sidebar: icon and label from lg, an icon with a tooltip on the md to lg rail; the menu opens upward
 *   sheet    the same row, always with its label, at the foot of the phone menu
 *   bar      an icon button in the toolbar, for phones
 */
export function ThemeToggle({ variant, className }: { variant: 'sidebar' | 'sheet' | 'bar'; className?: string }) {
  const [pref, setPref] = useThemePreference();
  const Icon = ICON[pref];
  const label = `Theme: ${NAME[pref]}`;
  const items = ORDER.map((p) => {
    const I = ICON[p];
    return (
      <MenuItem key={p} checked={p === pref} icon={<I aria-hidden />} onSelect={() => setPref(p)}>
        {NAME[p]}
      </MenuItem>
    );
  });
  if (variant === 'bar') {
    return (
      <Menu
        label="Theme"
        align="end"
        trigger={
          <Button variant="plain" size="icon" className={className} aria-label={label}>
            <Icon aria-hidden />
          </Button>
        }
      >
        {items}
      </Menu>
    );
  }
  const rail = variant === 'sidebar';
  const button = (
    <button
      type="button"
      aria-label={label}
      className={cn(
        'interactive flex min-h-7 w-full items-center gap-3 rounded-control px-3 text-callout font-medium text-ink-2 hover:bg-sidebar-hover hover:text-ink focus-visible:outline-2 focus-visible:outline-focus aria-expanded:bg-sidebar-hover aria-expanded:text-ink max-lg:min-h-9',
        variant === 'sheet' && 'min-h-11',
        rail && 'max-lg:justify-center max-lg:px-0 [@media(max-height:760px)]:min-h-6',
        className,
      )}
    >
      <Icon className="size-4 shrink-0" strokeWidth={config.icon.stroke} aria-hidden />
      <span className={cn('min-w-0 flex-1 truncate text-left', rail && 'max-lg:sr-only')}>Theme: {NAME[pref]}</span>
      <ChevronsUpDown className={cn('size-4 shrink-0 text-ink-3', rail && 'max-lg:hidden')} aria-hidden />
    </button>
  );
  return (
    <Menu
      label="Theme"
      side="top"
      align="start"
      trigger={
        rail ? (
          <Tooltip label={label} className="lg:hidden">
            {button}
          </Tooltip>
        ) : (
          button
        )
      }
    >
      {items}
    </Menu>
  );
}
