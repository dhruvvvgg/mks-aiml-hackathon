import { clsx, type ClassValue } from 'clsx';
import { extendTailwindMerge } from 'tailwind-merge';

/**
 * tailwind-merge only knows Tailwind's own font sizes. Our scale (the six steps large-title, title-2, title-3, headline/body, callout, footnote, plus the kpi figure) is
 * declared as `--text-*` tokens in globals.css, so without this the merge reads `text-kpi` or `text-callout` as a
 * text colour and drops it whenever a colour such as `text-ink` sits next to it. That is why KPI figures were
 * rendering at label size.
 */
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      'font-size': [{ text: ['body', 'kpi', 'large-title', 'title-2', 'title-3', 'headline', 'callout', 'footnote'] }],
    },
  },
});

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** The card surface shared by Panel, KpiTile and the loading placeholders: Apple's secondarySystemGroupedBackground on the grouped page, 12 px radius, a hairline ring and a 1 px shadow in the light theme (see --card-ring, --card-shadow), neither in dark. */
export const cardSurface = 'rounded-panel bg-surface shadow-card';

/**
 * The one floating surface: every popover, menu, combobox list, tooltip and the sheets. Solid raised ground, a 12 px radius, a
 * hairline ring and a soft small shadow. Rows inside it sit in an 8 px pad (see menuRow).  Spacing is a 4 px base (see --spacing in globals.css): p-2 is 8 px, min-h-9 is 36 px.
 */
export const popSurface = 'isolate z-50 rounded-pop bg-raised text-ink shadow-float ring-1 ring-hairline outline-none';

/** A row of a menu or list inside popSurface: 36 px high on a pointer (44 on touch), a 6 px corner (12 minus the 8 px pad, rounded down), the hover or highlighted row tinted. */
export const menuRow =
  'interactive relative flex min-h-9 w-full cursor-default select-none items-center gap-2 rounded-pop-row px-2 text-left text-body text-ink outline-none data-[selected=true]:bg-fill-3 hover:bg-fill-3 focus-visible:bg-fill-3 data-[disabled=true]:opacity-50 max-lg:min-h-11';
