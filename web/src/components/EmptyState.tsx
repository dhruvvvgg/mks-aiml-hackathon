import { cn } from '@/lib/utils';

interface EmptyStateProps {
  title: string;
  /** What to broaden or do next, in plain words. */
  hint?: string;
  action?: React.ReactNode;
  className?: string;
}

/** Never a blank chart: say what is missing and what to broaden. */
export function EmptyState({ title, hint, action, className }: EmptyStateProps) {
  return (
    <div role="status" className={cn('flex flex-col items-start gap-1 rounded-control border border-dashed border-rule bg-paper p-4', className)}>
      <p className="text-section font-semibold">{title}</p>
      {hint ? <p className="max-w-prose text-body text-ink-2">{hint}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
