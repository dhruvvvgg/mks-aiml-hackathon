import { ChartSkeleton, KpiSkeleton, Skeleton, TableSkeleton } from '@/components/ui/skeleton';
import { config } from '@/config';
import { cardSurface, cn } from '@/lib/utils';

interface LoadingStateProps {
  /** What is loading, for a screen reader: "Loading the forecast". */
  what: string;
  /** page: a row of figures, a chart and a table; kpis, chart, table or cards (two card-shaped lists side by side): just that shape. */
  shape?: 'page' | 'kpis' | 'chart' | 'table' | 'cards';
  className?: string;
}

/** A calm placeholder in the shape of the finished layout, drawn in the systemFill tint. No motion of its own; wrap it in <Reveal> to cross-fade into the content. Announces itself once as "Loading ...". */
export function LoadingState({ what, shape = 'page', className }: LoadingStateProps) {
  return (
    <div role="status" aria-busy="true" className={cn('flex min-w-0 flex-col gap-4', className)}>
      <span className="sr-only">Loading {what}</span>
      {shape === 'page' || shape === 'kpis' ? (
        <div aria-hidden className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          {Array.from({ length: config.skeleton.tiles }, (_, i) => (
            <KpiSkeleton key={i} />
          ))}
        </div>
      ) : null}
      {shape === 'page' || shape === 'chart' ? (
        <div aria-hidden className={cn(shape === 'page' ? 'h-60' : 'min-h-0 flex-1', shape === 'page' && cardSurface, shape === 'page' && 'p-4')}>
          <ChartSkeleton />
        </div>
      ) : null}
      {shape === 'cards' ? (
        <div aria-hidden className="grid gap-4 md:grid-cols-2 md:items-stretch">
          {[0, 1].map((i) => (
            <div key={i} className={cn('flex flex-col gap-3 p-4', cardSurface)}>
              <Skeleton className="h-4 w-40" />
              <TableSkeleton />
            </div>
          ))}
        </div>
      ) : null}
      {shape === 'page' || shape === 'table' ? (
        <div aria-hidden className={cn(shape === 'page' && cardSurface, shape === 'page' && 'p-4')}>
          <TableSkeleton />
        </div>
      ) : null}
    </div>
  );
}
