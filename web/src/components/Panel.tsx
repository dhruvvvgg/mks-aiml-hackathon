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
 * An Apple card: 12 px radius, 16 px padding, a hairline ring (light theme), a header with the title (headline), an optional
 * description (subheadline in secondaryLabel) and an actions slot.
 *
 * Two rows: the header, then the body. Inside a <CardGrid> the card is a subgrid of the row it sits in, so it is as tall as
 * its row, the headers of the row share one height, and the body (`data-panel-body`) centres its content vertically: spare
 * height splits equally above and below. Alone on a page the card is as tall as its content.
 *
 * Collapsible: the whole header row is the button (a stretched hit area; the actions stay clickable above it). Hover and
 * keyboard focus tint the full row, with the card's radius, and the chevron sits left of the title. Closed, the whole card,
 * background included, shrinks to the header row: the body's height animates to nothing (see <Collapse>) and the header carries
 * all the card's padding, so nothing is left over. Collapsible cards sit outside a <CardGrid>, in a row of their own.
 */
export function Panel({
  title,
  description,
  actions,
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

  const body = (
    <div data-panel-body="" className={cn('flex min-w-0 flex-col justify-center', !plain && 'px-4 pb-4', bodyClassName)}>
      {showBody ? children : null}
    </div>
  );
  return (
    <section
      aria-labelledby={id}
      data-panel={variant}
      data-open={collapsible ? open : undefined}
      className={cn('group/panel isolate min-w-0', variantClass[variant], className)}
    >
      <header
        className={cn(
          'relative flex flex-wrap items-start justify-between gap-x-3 gap-y-2',
          plain ? 'py-4' : 'p-4',
          collapsible && 'interactive rounded-panel hover:bg-fill-3 has-[[data-panel-toggle]:focus-visible]:outline-2 has-[[data-panel-toggle]:focus-visible]:-outline-offset-2 has-[[data-panel-toggle]:focus-visible]:outline-focus',
        )}
      >
        <div className="min-w-0">
          <h2 id={id} className={cn('tracking-[-0.01em]', primary ? 'text-title-3 font-semibold' : 'text-headline font-semibold')}>
            {collapsible ? (
              <button
                type="button"
                data-panel-toggle=""
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={toggle}
                className="flex min-h-5 items-center gap-1 text-left outline-none after:absolute after:inset-0 after:rounded-panel after:content-['']"
              >
                <ChevronRight className={cn('turn size-4 shrink-0 text-ink-2', open && 'rotate-90')} aria-hidden />
                {title}
              </button>
            ) : (
              title
            )}
          </h2>
          {description ? <p className={cn('mt-0.5 max-w-[90ch] text-subheadline text-ink-2', collapsible && 'pl-5')}>{description}</p> : null}
        </div>
        {actions ? <div className="relative z-10 flex flex-wrap items-center gap-2">{actions}</div> : null}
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
