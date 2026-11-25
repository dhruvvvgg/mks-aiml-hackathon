import { ChartSkeleton, KpiSkeleton, TableSkeleton } from '@/components/ui/skeleton';
import { config } from '@/config';
import { cn } from '@/lib/utils';

interface LoadingStateProps {
  /** What is loading, for a screen reader: "Loading the forecast". */
  what: string;
  /** page: a row of figures, a chart and a table; chart or table: just that shape. */
  shape?: 'page' | 'chart' | 'table';
  className?: string;
}

/** A calm placeholder in the shape of the finished layout. No motion. Announces itself once as "Loading ...". */
export function LoadingState({ what, shape = 'page', className }: LoadingStateProps) {
  return (
    <div role="status" aria-busy="true" className={cn('flex min-w-0 flex-col gap-4', className)}>
      <span className="sr-only">Loading {what}</span>
      {shape === 'page' ? (
        <div aria-hidden className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {Array.from({ length: config.skeleton.tiles }, (_, i) => (
            <KpiSkeleton key={i} />
          ))}
        </div>
      ) : null}
      {shape !== 'table' ? (
        <div aria-hidden className={cn('h-72', shape === 'page' && 'rounded-panel border border-rule bg-surface p-4')}>
          <ChartSkeleton />
        </div>
      ) : null}
      {shape !== 'chart' ? (
        <div aria-hidden className={cn(shape === 'page' && 'rounded-panel border border-rule bg-surface p-4')}>
          <TableSkeleton />
        </div>
      ) : null}
    </div>
  );
}
