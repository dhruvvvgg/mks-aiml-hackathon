import { clsx, type ClassValue } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

/**
 * tailwind-merge only knows Tailwind's own font sizes. Our scale (caption, label, body, section, heading, title, kpi) is
 * declared as `--text-*` tokens in globals.css, so without this the merge reads `text-kpi` or `text-label` as a
 * text colour and drops it whenever a colour such as `text-ink` sits next to it. That is why KPI figures were
 * rendering at label size.
 */
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      'font-size': [{ text: ['caption', 'label', 'body', 'section', 'heading', 'title', 'kpi'] }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
