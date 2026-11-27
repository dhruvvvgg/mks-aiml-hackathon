'use client';

import { useEffect, useId, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Hint } from '@/components/Hint';
import { Collapse } from '@/components/ui/collapse';
import { config } from '@/config';
import { cardSurface, cn } from '@/lib/utils';

type PanelVariant = 'primary' | 'default';

interface PanelProps {
  title: string;
  /**
   * One line under the title (footnote, secondaryLabel): what the card shows, 90 characters at most. It never wraps (it ends in an
   * ellipsis and keeps its full text in `title`); anything longer goes in `hint`.
   */
  description?: string;
  /** The card's one info button, in the header's actions slot: the longer explanation, the source, how to read it. At most one Hint per card, never in the body. */
  hint?: React.ReactNode;
  /** Right side of the header, left of the Hint: a segmented control, a download button. Controls here are 28 to 36 px high. */
  actions?: React.ReactNode;
  /** A row above the body (24 px, left aligned): a legend, or the toggles that act as one. <EChart> draws its own legend; use this slot only when the page draws <ChartLegend> itself. */
  legend?: React.ReactNode;
  /** A caption under the body, after a hairline, 1 to 2 lines (footnote): the sentence that reads the chart. It sits at the bottom edge of the card. */
  footer?: React.ReactNode;
  /**
   * default: a card, secondarySystemGroupedBackground on the grouped page.
   * primary: the card of the one chart or table the page exists for: the same card with a 16 px title (one per page).
   */
  variant?: PanelVariant;
  /** The header gets a disclosure triangle; closed, the whole card shrinks to its header row. */
  collapsible?: boolean;
  /** With `collapsible`: open on first render (default true). */
  defaultOpen?: boolean;
  /** With `collapsible`: controlled open state; pass `onOpenChange` too. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  /**
   * With `collapsible`: keep the body in the DOM while closed (default true; a chart re-measures itself when the card
   * opens). Pass false for a heavy body, such as a long table: it is unmounted once the card has closed and mounted again on open.
   */
  keepMounted?: boolean;
  className?: string;
  /** Classes for the body wrapper, for example `flex flex-col gap-3`. */
  bodyClassName?: string;
  children: React.ReactNode;
}

/**
 * One card anatomy for the whole app (16 px padding on all four sides, 12 px radius):
 *
 *   +-------------------------------------------------+
 *   | Title (14/20 semibold)           [actions] [(i)] |  header: a two-column grid that never wraps, 28 px high at least
 *   | One-line description (12/16, secondaryLabel)    |  one line, 90 characters; the rest goes in the (i) popover
 *   | 12 px                                           |
 *   | legend slot (24 px)                             |  optional, always above the plot
 *   | body: chart, list or table, TOP aligned         |
 *   | 12 px, hairline, footer (12/16, 1 to 2 lines)   |  optional, at the bottom edge of the card
 *   +-------------------------------------------------+
 *
 * Inside a <CardGrid> the card is a subgrid of the row it sits in, so it is as tall as its row, the headers of the row share one
 * height, and the body (`data-panel-body`) starts at the top: spare height is left at the bottom, and the footer sits on the bottom
 * edge. Alone on a page the card is as tall as its content.
 *
 * Collapsible: the whole header row is the button (a stretched hit area; the actions stay clickable above it). Only a closed card
 * tints on hover (the header, with the card's radius); an open card never does, so a click does not leave a second surface stacked on the
 * body. Keyboard focus outlines the row. The chevron sits left of the title. Closed, the whole card, background included, shrinks to the
 * header row: the body's height animates to nothing (see <Collapse>) and the header carries the card's bottom padding. Collapsible cards sit
 * outside a <CardGrid>, in a row of their own.
 */
export function Panel({
  title,
  description,
  hint,
  actions,
  legend,
  footer,
  variant = 'default',
  collapsible = false,
  defaultOpen = true,
  open: controlledOpen,
  onOpenChange,
  keepMounted = true,
  className,
  bodyClassName,
  children,
}: PanelProps) {
  const id = useId();
  const bodyId = useId();
  const [openState, setOpenState] = useState(defaultOpen);
  const expanded = controlledOpen ?? openState;
  const open = !collapsible || expanded;
  const primary = variant === 'primary';
  const toggle = () => {
    onOpenChange?.(!expanded);
    if (controlledOpen === undefined) setOpenState(!expanded);
  };

  // A body that is not kept mounted stays until its closing animation has finished.
  const [mounted, setMounted] = useState(open);
  useEffect(() => {
    if (open) {
      setMounted(true);
      return;
    }
    const t = setTimeout(() => setMounted(false), config.motion.baseMs);
    return () => clearTimeout(t);
  }, [open]);
  const showBody = keepMounted || open || mounted;

  const body = (
    <div data-panel-body="" className={cn('flex min-w-0 flex-col justify-start px-4 pb-4', bodyClassName)}>
      {showBody ? (
        <>
          {legend ? <div data-panel-legend="" className="mb-2 flex min-h-6 items-center">{legend}</div> : null}
          {children}
          {footer ? (
            <div className="mt-auto pt-3">
              <p data-panel-footer="" className="border-t border-rule pt-3 text-footnote text-ink-2">
                {footer}
              </p>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
  return (
    <section
      aria-labelledby={id}
      data-panel={variant}
      data-open={collapsible ? open : undefined}
      className={cn('group/panel isolate min-w-0', cardSurface, className)}
    >
      <header
        className={cn(
          'relative grid grid-cols-[minmax(0,1fr)_auto] items-start gap-x-3 px-4 pt-4 transition-[padding-bottom] duration-[var(--dur-base)] ease-[var(--ease-standard)]',
          collapsible && !open ? 'pb-4' : 'pb-3',
          collapsible && 'interactive rounded-panel has-[[data-panel-toggle]:focus-visible]:outline-2 has-[[data-panel-toggle]:focus-visible]:-outline-offset-2 has-[[data-panel-toggle]:focus-visible]:outline-focus group-data-[open=false]/panel:hover:bg-fill-3',
        )}
      >
        <div className="min-w-0">
          <h2 id={id} className={cn('min-h-7 tracking-[-0.01em]', primary ? 'text-title-3 font-semibold' : 'text-headline font-semibold')}>
            {collapsible ? (
              <button
                type="button"
                data-panel-toggle=""
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={toggle}
                className="flex min-h-7 items-center gap-1 text-left outline-none after:absolute after:inset-0 after:rounded-panel after:content-['']"
              >
                <ChevronRight className={cn('turn size-4 shrink-0 text-ink-2', open && 'rotate-90')} aria-hidden />
                <span className="min-w-0 truncate">{title}</span>
              </button>
            ) : (
              <span className="flex min-h-7 items-center">{title}</span>
            )}
          </h2>
          {description ? (
            <p title={description} className={cn('truncate text-footnote text-ink-2', collapsible && 'pl-5')}>
              {description}
            </p>
          ) : null}
        </div>
        {actions || hint ? (
          <div data-panel-actions="" className="relative z-10 flex min-h-7 items-center gap-2">
            {actions}
            {hint ? <Hint label={title}>{hint}</Hint> : null}
          </div>
        ) : null}
      </header>
      {collapsible ? (
        <Collapse open={open} id={bodyId} innerClassName="flex flex-col">
          {body}
        </Collapse>
      ) : (
        body
      )}
    </section>
  );
}
