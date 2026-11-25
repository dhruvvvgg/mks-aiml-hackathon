import { useId } from 'react';
import { cn } from '@/lib/utils';

type PanelVariant = 'primary' | 'default' | 'plain';

interface PanelProps {
  title: string;
  /** One plain line under the title, e.g. what the chart shows or which part of the app it belongs to. */
  description?: string;
  /** Right side of the header: a toggle, a download button, a Hint. */
  actions?: React.ReactNode;
  /**
   * primary: the one chart or table the page exists for, with a 2 px rule in the history colour on top.
   * default: a hairline box.
   * plain: no box, only a hairline above the title; for long reference tables and logs, which sit on the page.
   */
  variant?: PanelVariant;
  className?: string;
  children: React.ReactNode;
}

const variantClass: Record<PanelVariant, string> = {
  primary: 'rounded-panel border border-rule border-t-2 border-t-history bg-surface p-4',
  default: 'rounded-panel border border-rule bg-surface p-4',
  plain: 'border-t border-rule pt-4 [--panel-bg:var(--paper)]',
};

/** Titled section: 1 px rule border, 6 px radius, 16 px padding, no shadow. */
export function Panel({ title, description, actions, variant = 'default', className, children }: PanelProps) {
  const id = useId();
  return (
    <section aria-labelledby={id} data-panel={variant} className={cn('isolate min-w-0', variantClass[variant], className)}>
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id={id} className="text-section font-semibold">
            {title}
          </h2>
          {description ? <p className="mt-0.5 max-w-[90ch] text-label text-ink-2">{description}</p> : null}
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </header>
      {children}
    </section>
  );
}
