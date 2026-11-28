import { PageHeader } from '@/components/PageHeader';
import { SectionNav, type SectionLink } from '@/components/SectionNav';
import { cn } from '@/lib/utils';

interface PageFrameProps {
  title: string;
  /** Ignored: the toolbar shows the context (scope, months, series, rows, reliability, data notes) from useSelection() on every page. Kept so old callers compile. */
  context?: unknown;
  /** The insight sentence slot (usually <Insight view="..." />): the lede, then its sources behind a disclosure. */
  insight?: React.ReactNode;
  /** One quiet line under the lede, e.g. which filters do not narrow this page. */
  note?: React.ReactNode;
  /**
   * The sections of a long page (three or more, or taller than about two screens), in page order: a sticky menu under the toolbar links to each
   * <Section id>. Leave it out on a short page. Sections that are not drawn yet (data still loading) are left out of the menu.
   */
  sections?: readonly SectionLink[];
  children: React.ReactNode;
}

/**
 * Every page: the header (title, lede, sources; the full content width, see <PageHeader>), then its body 24 px below it (page margins 24 px, 16 px on a phone), in a column that stops at a readable
 * width on very wide screens and sits centred. The toolbar above carries the context. The body's blocks (KPI row, panels, grids)
 * are 24 px apart, and a titled <Section> sits a little further below the block before it (see <Section>). Use <CardGrid> for sibling cards: they share rows, tops and bottoms flush.
 */
export function PageFrame({ title, insight, note, sections, children }: PageFrameProps) {
  return (
    <div className="mx-auto flex w-full max-w-page flex-col gap-6 p-4 lg:p-6">
      <PageHeader title={title}>
        {insight}
        {note}
      </PageHeader>
      {sections ? <SectionNav sections={sections} /> : null}
      {children}
    </div>
  );
}

interface SectionProps {
  /** The anchor of the section (the in-page menu, the URL hash). Needs a title: the heading names the section. */
  id?: string;
  /** A heading for a distinct group on a page; leave out for the page's main block. */
  title?: string;
  /** One line under the heading. */
  description?: string;
  /** Right of the heading: a toggle, a link. */
  actions?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

/** A group of cards 16 px apart. A section with a heading sits 28 px below what comes before it (the page's 24 px gap plus 4 px). */
export function Section({ id, title, description, actions, className, children }: SectionProps) {
  const headingId = id ? `${id}-heading` : undefined;
  return (
    <section id={id} data-section={id ? '' : undefined} aria-labelledby={title ? headingId : undefined} className={cn('flex min-w-0 flex-col gap-4', title && 'mt-1', className)}>
      {title ? (
        <header className="flex flex-wrap items-end justify-between gap-x-3 gap-y-2">
          <div className="min-w-0">
            <h2 id={headingId} className="text-title-2 font-semibold">{title}</h2>
            {description ? <p className="mt-0.5 max-w-[90ch] text-footnote text-ink-2">{description}</p> : null}
          </div>
          {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      {children}
    </section>
  );
}
