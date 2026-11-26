'use client';

import { useId, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { Collapse } from '@/components/ui/collapse';
import { cardSurface, cn } from '@/lib/utils';

type PanelVariant = 'primary' | 'default' | 'plain';

interface PanelProps {
  title: string;
  /** One plain line under the title, e.g. what the chart shows or which part of the app it belongs to. */
  description?: string;
  /** Right side of the header: a toggle, a download button, a Hint. */
  actions?: React.ReactNode;
  /**
   * primary: the one chart or table the page exists for: a tinted header band and a stronger title.
   * default: a card (hairline border, soft shadow).
   * plain: no box, only a hairline above the title; for long reference tables and logs, which sit on the page.
   */
  variant?: PanelVariant;
  /**
   * The panel is as tall as its content, whatever the row it sits in. Pass `fill` to stretch it to the height of the
   * grid area or flex row it is in (the body then takes the spare height), for two panels side by side that should
   * share a bottom edge. A collapsed panel never fills.
   */
  fill?: boolean;
  /** The title becomes a button with a chevron that hides the body; the panel shrinks to its header. */
  collapsible?: boolean;
  /** With `collapsible`: open on first render (default true). */
  defaultOpen?: boolean;
  onOpenChange?: (open: boolean) => void;
  className?: string;
  /** Classes for the body wrapper, for example `flex flex-col gap-3`. */
  bodyClassName?: string;
  children: React.ReactNode;
}

const variantClass: Record<PanelVariant, string> = {
  primary: cardSurface,
  default: cardSurface,
  plain: 'border-t border-rule/70 [--panel-bg:var(--paper)]',
};

/**
 * Titled section. Content height by default (`h-fit`), so a collapsed panel really shrinks and a tall neighbour does not
 * stretch it; 10 px radius, 16 px padding, header with title, optional description and an actions slot.
 */
export function Panel({
  title,
  description,
  actions,
  variant = 'default',
  fill = false,
  collapsible = false,
  defaultOpen = true,
  onOpenChange,
  className,
  bodyClassName,
  children,
}: PanelProps) {
  const id = useId();
  const bodyId = useId();
  const [openState, setOpenState] = useState(defaultOpen);
  const open = !collapsible || openState;
  const plain = variant === 'plain';
  const primary = variant === 'primary';
  const toggle = () => {
    onOpenChange?.(!openState);
    setOpenState(!openState);
  };
  const body = <div className={cn(!plain && 'px-4 pb-4', primary && 'pt-4', fill && open && 'flex min-h-0 flex-1 flex-col', bodyClassName)}>{children}</div>;
  return (
    <section
      aria-labelledby={id}
      data-panel={variant}
      className={cn('group/panel isolate min-w-0', fill && open ? 'flex h-full flex-col' : 'h-fit', variantClass[variant], className)}
    >
      <header
        className={cn(
          'flex flex-wrap items-start justify-between gap-x-3 gap-y-2 pb-3',
          plain ? 'pt-4' : 'px-4 pt-4',
          primary && 'rounded-t-panel bg-history/[0.05] pt-3',
          primary && !open && 'rounded-b-panel',
          primary && open && 'shadow-[inset_0_-1px_0_color-mix(in_srgb,var(--color-rule)_70%,transparent)]',
        )}
      >
        <div className="min-w-0">
          <h2 id={id} className={cn('text-section tracking-[-0.01em]', primary ? 'font-semibold' : 'font-medium')}>
            {collapsible ? (
              <button
                type="button"
                aria-expanded={open}
                aria-controls={bodyId}
                onClick={toggle}
                className="interactive -mx-1.5 -my-2 inline-flex min-h-10 items-center gap-1.5 rounded-control px-1.5 text-left hover:bg-accent focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11"
              >
                {title}
                <ChevronDown className={cn('turn size-4 shrink-0 text-ink-2', open && 'rotate-180')} aria-hidden />
              </button>
            ) : (
              title
            )}
          </h2>
          {description ? <p className="mt-0.5 max-w-[90ch] text-label text-ink-2">{description}</p> : null}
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
