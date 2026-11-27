import { clsx, type ClassValue } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

/**
 * tailwind-merge only knows Tailwind's own font sizes. Our scale (Apple's text styles large-title to caption-2, and the older caption, label, body, section, heading, title, kpi) is
 * declared as `--text-*` tokens in globals.css, so without this the merge reads `text-kpi` or `text-label` as a
 * text colour and drops it whenever a colour such as `text-ink` sits next to it. That is why KPI figures were
 * rendering at label size.
 */
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      'font-size': [{ text: ['caption', 'label', 'body', 'section', 'heading', 'title', 'kpi', 'large-title', 'title-1', 'title-2', 'title-3', 'headline', 'callout', 'subheadline', 'footnote', 'caption-1', 'caption-2'] }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** The card surface shared by Panel, KpiTile and the loading placeholders: Apple's secondarySystemGroupedBackground on the grouped page, 12 px radius, no border and no shadow. */
export const cardSurface = 'rounded-panel bg-surface';
