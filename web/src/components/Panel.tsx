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
   * Under the title (footnote, secondaryLabel): what the card shows, 90 characters at most. It wraps to a second line when the card
   * is narrow and is never cut or ellipsised; the cards of a row share the header's height, so their bodies still line up.
   * Anything longer goes in `hint`.
   */
  description?: string;
  /** The card's one info button, in the header's actions slot: the longer explanation, the source, how to read it. At most one Hint per card, never in the body. */
  hint?: React.ReactNode;
  /** Right side of the header, left of the Hint: a segmented control, a download button. Controls here are 28 to 36 px high. */
  actions?: React.ReactNode;
  /** A row above the body (24 px, left aligned): a legend, or the toggles that act as one. <EChart> draws its own legend; use this slot only when the page draws <ChartLegend> itself. */
  legend?: React.ReactNode;
  /** A caption under the body, after a hairline, 1 to 2 lines (footnote): the sentence that reads the chart. It belongs to the content block: it follows the body, never floats to the card's edge. */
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
  /** A card whose body is a list or table that runs edge to edge: no side or vertical padding in the body region (the content brings its own row padding). */
  flush?: boolean;
  className?: string;
  /** Classes for the body region (the area under the header), for example `px-0 py-2` for a flush list. The block inside it is laid out by the card; style the content itself in the children. */
  bodyClassName?: string;
  children: React.ReactNode;
}

/**
 * One card anatomy for the whole app (16 px padding on all four sides, 12 px radius):
 *
 *   +-------------------------------------------------+
 *   | Title (14/20 semibold)           [actions] [(i)] |  header: a two-column grid that never wraps, 28 px high at least
 *   | Description (12/16, secondaryLabel)             |  up to two lines, 90 characters; the rest goes in the (i) popover
 *   |                                                 |
 *   |   legend slot (24 px)                           |  <- one block, centred vertically in the space under the header:
 *   |   body: chart, list or table                    |     the free space above it equals the free space below it
 *   |   hairline, footer (12/16, 1 to 2 lines)        |
 *   |                                                 |
 *   +-------------------------------------------------+
 *
 * Only the title row (title, description, actions and the info button) is pinned to the top. Everything under it (legend, body
 * and footer) is ONE block (`data-panel-block`), centred in the region that fills the rest of the card (`data-panel-body`, a
 * flex column with `justify-center`): the legend stays attached to its chart and the footer to its content, and the spare height of a
 * card that is taller than its content is split equally above and below. A block that holds a chart in fill mode
 * (`data-fill`, see <EChart>) or a list that distributes its rows grows to the whole region instead, so nothing is left empty.
 *
 * Inside a <CardGrid> the card is a subgrid of the row it sits in, so it is as tall as its row and the headers of the row share
 * one height. Alone on a page the card is as tall as its content.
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
  flush = false,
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
    <div data-panel-body="" className={cn('flex min-w-0 flex-1 flex-col justify-center', flush ? 'p-0' : 'px-4 py-4', bodyClassName)}>
      {showBody ? (
        <div data-panel-block="" className="flex min-w-0 flex-col">
          {legend ? <div data-panel-legend="" className="mb-2 flex min-h-6 items-center">{legend}</div> : null}
          {children}
          {footer ? (
            <p data-panel-footer="" className="mt-3 border-t border-rule pt-3 text-footnote text-ink-2">
              {footer}
            </p>
          ) : null}
        </div>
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
          collapsible && !open ? 'pb-4' : flush ? 'pb-2' : 'pb-0',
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
            <p data-panel-description="" className={cn('text-footnote text-ink-2', collapsible && 'pl-5')}>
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
