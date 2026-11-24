import { useId } from 'react';
import { cn } from '@/lib/utils';

interface PanelProps {
  title: string;
  /** One plain line under the title, e.g. what the chart shows or which part of the app it belongs to. */
  description?: string;
  /** Right side of the header: a toggle, a download button, a Hint. */
  actions?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

/** Titled section: 1 px rule border, 6 px radius, 12 px padding, no shadow. */
export function Panel({ title, description, actions, className, children }: PanelProps) {
  const id = useId();
  return (
    <section aria-labelledby={id} className={cn('isolate min-w-0 rounded-panel border border-rule bg-surface p-3', className)}>
      <header className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 id={id} className="text-section font-semibold">
            {title}
          </h2>
          {description ? <p className="text-label text-ink-2">{description}</p> : null}
        </div>
        {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
      </header>
      {children}
    </section>
  );
}
