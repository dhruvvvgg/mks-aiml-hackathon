'use client';

import { useEffect, useId, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Collapse } from '@/components/ui/collapse';
import { config } from '@/config';
import { cardSurface, cn } from '@/lib/utils';

type PanelVariant = 'primary' | 'default' | 'plain';

interface PanelProps {
  title: string;
  /** One plain line under the title (subheadline, secondaryLabel), e.g. what the chart shows. */
  description?: string;
  /** Right side of the header: a segmented control, a download button, a Hint. */
  actions?: React.ReactNode;
  /**
   * default: an Apple card, secondarySystemGroupedBackground on the grouped page.
   * primary: the card of the one chart or table the page exists for: the same card with a larger title.
   * plain: no card, only a hairline above the title; for long reference tables and logs, which sit on the page.
   */
  variant?: PanelVariant;
  /**
   * Stretch to the height of the grid area or flex row the panel is in. Not for <Masonry>, which never stretches
   * a card; a collapsed panel never fills. Rarely the right choice.
   */
  fill?: boolean;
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

const variantClass: Record<PanelVariant, string> = {
  primary: cardSurface,
  default: cardSurface,
  plain: 'border-t border-rule [--panel-bg:var(--paper)]',
};

/**
 * An Apple card: 12 px radius, 16 px padding, no border, a header with the title (headline), an optional description
 * (subheadline in secondaryLabel) and an actions slot.
 *
 * The card is as tall as its content (`h-fit`), whatever the row it sits in. Collapsed with its disclosure triangle,
 * the whole card, background included, shrinks to the header row: the body's height animates to nothing (see
 * <Collapse>) and the header carries all the card's padding, so nothing is left over.
 */
export function Panel({
  title,
  description,
  actions,
  variant = 'default',
  fill = false,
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
  const plain = variant === 'plain';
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

  const body = <div className={cn(!plain && 'px-4 pb-4', fill && open && 'flex min-h-0 flex-1 flex-col', bodyClassName)}>{showBody ? children : null}</div>;
  return (
    <section
      aria-labelledby={id}
      data-panel={variant}
      data-open={collapsible ? open : undefined}
      className={cn('group/panel isolate min-w-0', fill && open ? 'flex h-full flex-col' : 'h-fit', variantClass[variant], className)}
    >
      <header className={cn('flex flex-wrap items-start justify-between gap-x-3 gap-y-2', plain ? 'py-4' : 'p-4')}>
        <div className="min-w-0">
          <h2 id={id} className={cn('tracking-[-0.01em]', primary ? 'text-title-3 font-semibold' : 'text-headline font-semibold')}>
            {collapsible ? (
              <button
                type="button"
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={toggle}
                className="interactive -mx-1.5 -my-1.5 inline-flex min-h-9 items-center gap-1 rounded-control px-1.5 text-left hover:bg-fill-3 focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
              >
                <ChevronRight className={cn('turn size-4 shrink-0 text-ink-2', open && 'rotate-90')} aria-hidden />
                {title}
              </button>
            ) : (
              title
            )}
          </h2>
          {description ? <p className="mt-0.5 max-w-[90ch] text-subheadline text-ink-2">{description}</p> : null}
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </header>
      {collapsible ? (
        <Collapse open={open} id={bodyId} className={fill && open ? 'min-h-0 flex-1' : undefined}>
          {body}
        </Collapse>
      ) : (
        body
      )}
    </section>
  );
}
