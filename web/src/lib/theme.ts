import { useSyncExternalStore } from 'react';
import type { ThemeName } from '@/lib/chartTheme';
import { THEME_STORAGE_KEY } from '@/lib/themeScript';
import { config } from '@/config';

/** What the reader chose: follow the system, or force one theme. */
export type ThemePreference = 'system' | 'light' | 'dark';

const DARK_QUERY = '(prefers-color-scheme: dark)';
const CHANGE_EVENT = 'celeris-theme-change';

function readStored(): ThemePreference {
  try {
    const v = localStorage.getItem(THEME_STORAGE_KEY);
    if (v === 'light' || v === 'dark') return v;
  } catch {
    /* storage blocked: behave as System */
  }
  return 'system';
}

let preference: ThemePreference | null = null;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

function subscribePreference(cb: () => void) {
  listeners.add(cb);
  const onStorage = (e: StorageEvent) => {
    if (e.key !== THEME_STORAGE_KEY) return;
    preference = readStored();
    applyPreference(preference);
    notify();
  };
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(cb);
    window.removeEventListener('storage', onStorage);
  };
}

let switchTimer: ReturnType<typeof setTimeout> | undefined;

/** Sets data-theme. The root carries `theme-switching` for one fade only, so colours cross-fade and nothing else ever animates. */
function applyPreference(p: ThemePreference) {
  const root = document.documentElement;
  root.classList.add('theme-switching');
  clearTimeout(switchTimer);
  switchTimer = setTimeout(() => root.classList.remove('theme-switching'), config.motion.themeSwitchMs);
  if (p === 'system') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', p);
}

/** The reader's saved choice, and a setter that saves it and applies it at once. */
export function useThemePreference(): [ThemePreference, (p: ThemePreference) => void] {
  const value = useSyncExternalStore(
    subscribePreference,
    () => (preference ??= readStored()),
    () => 'system' as ThemePreference,
  );
  const set = (p: ThemePreference) => {
    preference = p;
    try {
      if (p === 'system') localStorage.removeItem(THEME_STORAGE_KEY);
      else localStorage.setItem(THEME_STORAGE_KEY, p);
    } catch {
      /* the choice still applies for this visit */
    }
    applyPreference(p);
    notify();
  };
  return [value, set];
}

function subscribeActive(cb: () => void) {
  const observer = new MutationObserver(cb);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  const media = window.matchMedia(DARK_QUERY);
  media.addEventListener('change', cb);
  return () => {
    observer.disconnect();
    media.removeEventListener('change', cb);
  };
}

function activeTheme(): ThemeName {
  const attr = document.documentElement.getAttribute('data-theme');
  if (attr === 'light' || attr === 'dark') return attr;
  return window.matchMedia(DARK_QUERY).matches ? 'dark' : 'light';
}

/** The theme in effect now (the data-theme attribute, else the system setting); re-renders on either change. */
export function useActiveTheme(): ThemeName {
  return useSyncExternalStore(subscribeActive, activeTheme, () => 'light');
}
