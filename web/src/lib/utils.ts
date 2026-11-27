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

/** The card surface shared by Panel, KpiTile and the loading placeholders: Apple's secondarySystemGroupedBackground on the grouped page, 12 px radius, a hairline ring in the light theme (see --card-ring) and no shadow. */
export const cardSurface = 'rounded-panel bg-surface shadow-card';

/**
 * The one floating surface: every popover, menu, combobox list, tooltip and the sheets. Solid raised ground, a 12 px radius, a
 * hairline ring and a soft small shadow. Rows inside it sit in a 7 px pad (see menuRow). The root font size is 14 px, so a Tailwind step of 0.25rem is 3.5 px: p-2 is 7 px and min-h-10 is 35 px.
 */
export const popSurface = 'isolate z-50 rounded-pop bg-raised text-ink shadow-float ring-1 ring-hairline outline-none';

/** A row of a menu or list inside popSurface: 35 px high on a pointer (42 on touch), a 6 px corner (12 minus the pad), the hover or highlighted row tinted. */
export const menuRow =
  'interactive relative flex min-h-10 w-full cursor-default select-none items-center gap-2 rounded-pop-row px-2 text-left text-body text-ink outline-none data-[selected=true]:bg-fill-3 hover:bg-fill-3 focus-visible:bg-fill-3 data-[disabled=true]:opacity-50 max-lg:min-h-12';
