import { PageHeader } from '@/components/PageHeader';
import type { ContextBarProps } from '@/components/shell/ContextBar';
import { cn } from '@/lib/utils';

interface PageFrameProps {
  title: string;
  /** Ignored: the AppShell renders the context bar from useSelection() for every page. Kept so old callers compile. */
  context?: Omit<ContextBarProps, 'filters'>;
  /** The insight sentence slot (usually <Insight view="..." />): the lede, then its sources behind a disclosure. */
  insight?: React.ReactNode;
  /** One quiet line under the lede, e.g. which filters do not narrow this page. */
  note?: React.ReactNode;
  children: React.ReactNode;
}

/**
 * Every page: the header (title, lede, sources), then its body 24 px below it (page margins 24 px, 16 px on a phone), in a column that stops at a readable
 * width on very wide screens and sits centred. The context bar sits above it, in the AppShell. The body's blocks (KPI row, panels, grids)
 * are 24 px apart, and a titled <Section> sits a little further below the block before it (see <Section> and <PageGrid>). Use <Masonry> for a set of cards of different heights.
 */
export function PageFrame({ title, insight, note, children }: PageFrameProps) {
  return (
    <div className="mx-auto flex w-full max-w-page flex-col gap-6 p-4 lg:p-6">
      <PageHeader title={title}>
        {insight}
        {note}
      </PageHeader>
      {children}
    </div>
  );
}

interface SectionProps {
  /** A heading for a distinct group on a page; leave out for the page's main block. */
  title?: string;
  /** One line under the heading. */
  description?: string;
  /** Right of the heading: a toggle, a link. */
  actions?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

/** A group of cards 20 px apart. A section with a heading sits 28 px below what comes before it (the page's 24 px gap plus 4 px). */
export function Section({ title, description, actions, className, children }: SectionProps) {
  return (
    <section className={cn('flex min-w-0 flex-col gap-5', title && 'mt-1', className)}>
      {title ? (
        <header className="flex flex-wrap items-end justify-between gap-x-3 gap-y-2">
          <div className="min-w-0">
            <h2 className="text-title-2 font-semibold">{title}</h2>
            {description ? <p className="mt-0.5 max-w-[90ch] text-subheadline text-ink-2">{description}</p> : null}
          </div>
          {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      {children}
    </section>
  );
}

/**
 * The 12-column page grid, from the xl breakpoint; one column below. Cards keep their own height (items-start), so a
 * short card never stretches to a tall neighbour. Give a card `xl:col-span-N` and let the spans of a row add up to 12.
 */
export function PageGrid({ className, children }: { className?: string; children: React.ReactNode }) {
  return <div className={cn('grid grid-cols-1 items-start gap-5 xl:grid-cols-12', className)}>{children}</div>;
}
