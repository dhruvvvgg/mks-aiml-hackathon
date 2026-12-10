import { ChevronRight } from 'lucide-react';
import { cn } from '@/lib/utils';

/**
 * Apple's inset grouped list: rows on a secondarySystemGroupedBackground card with a 12 px radius, hairline separators
 * that start where the text starts, and no borders. Use <ListItem> rows inside it.
 *
 *   <InsetList label="Top actions">
 *     <ListItem leading={<PackageX />} title="BSS-204" subtitle="Europe, Direct OEM" trailing="$41,200" href="/act/exceptions/" />
 *   </InsetList>
 */
export function InsetList({ label, className, ordered = false, flush = false, fill = true, children }: { label?: string; className?: string; /** A ranked list: renders an <ol>. */ ordered?: boolean; /** Inside a card that is already a grouped surface: no second background or corners, and no side padding in the card body (use <Panel flush>). */ flush?: boolean; /** Spare height in a stretched card is shared by the rows (each row grows, its content stays centred), so the list fills the card evenly. Default on; it changes nothing when the card is no taller than the list. */ fill?: boolean; children: React.ReactNode }) {
  const List = ordered ? 'ol' : 'ul';
  return (
    <List aria-label={label} data-fill={fill ? '' : undefined} className={cn('m-0 flex list-none flex-col overflow-hidden p-0', fill && 'grow', flush ? 'rounded-none' : 'rounded-panel bg-surface', className)}>
      {children}
    </List>
  );
}

interface ListItemProps {
  /** An icon or small figure before the title; kept 16 to 20 px. */
  leading?: React.ReactNode;
  title: React.ReactNode;
  /** One line under the title, in secondaryLabel. */
  subtitle?: React.ReactNode;
  /** The value at the end of the row: a figure, a status. Numbers read in tabular figures. */
  trailing?: React.ReactNode;
  /** The row navigates: it renders as a link with a disclosure chevron. */
  href?: string;
  /** The row acts: it renders as a button with a disclosure chevron when `chevron` is set. */
  onClick?: () => void;
  /** Let the subtitle run to two lines (a file description) instead of one. */
  wrapSubtitle?: boolean;
  /** Let the title and the subtitle wrap in full (an action or event description) instead of cutting them with an ellipsis. */
  wrap?: boolean;
  /** Force the chevron on or off; by default it shows when the row navigates. */
  chevron?: boolean;
  /** Anchor element override, for example next/link: pass a component that takes href and className. */
  as?: React.ElementType;
  className?: string;
}

const row = 'interactive relative flex min-h-11 w-full flex-1 items-center gap-3 px-4 py-2 text-left';
// the hairline is inset by the row padding, so it does not touch the card edge, as in a grouped table
const separator = "after:absolute after:inset-x-4 after:bottom-0 after:border-b after:border-rule last:after:hidden";

export function ListItem({ leading, title, subtitle, trailing, href, onClick, chevron, wrapSubtitle, wrap, as, className }: ListItemProps) {
  const navigates = Boolean(href) || Boolean(onClick);
  const showChevron = chevron ?? Boolean(href);
  const content = (
    <>
      {leading ? <span className="flex min-w-5 shrink-0 items-center justify-center text-tint [&_svg]:size-5">{leading}</span> : null}
      <span className="flex min-w-0 flex-1 flex-col">
        <span title={typeof title === 'string' ? title : undefined} className={cn('text-body text-ink', wrap ? 'break-words' : 'truncate')}>{title}</span>
        {subtitle ? <span title={typeof subtitle === 'string' ? subtitle : undefined} className={cn('text-footnote text-ink-2', wrap ? 'break-words' : wrapSubtitle ? 'line-clamp-2' : 'truncate')}>{subtitle}</span> : null}
      </span>
      {trailing ? <span className="shrink-0 text-right text-body tabular-nums text-ink-2">{trailing}</span> : null}
      {showChevron ? <ChevronRight className="size-4 shrink-0 text-ink-3" aria-hidden /> : null}
    </>
  );
  const Link = as ?? 'a';
  return (
    <li className={cn('relative flex grow list-none flex-col', separator, className)}>
      {href ? (
        <Link href={href} className={cn(row, 'hover:bg-fill-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus')}>
          {content}
        </Link>
      ) : onClick ? (
        <button type="button" onClick={onClick} className={cn(row, 'hover:bg-fill-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus')}>
          {content}
        </button>
      ) : (
        <div className={cn(row, !navigates && 'cursor-default')}>{content}</div>
      )}
    </li>
  );
}
