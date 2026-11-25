import { config } from '@/config';
import { cn } from '@/lib/utils';

/** A resting placeholder bar. No shimmer: the page is a static export and nothing should look live. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn('rounded-control bg-accent', className)} />;
}

/** Axis frame of a chart: three faint gridlines and a baseline, at the chart's own height so nothing jumps when it draws. */
export function ChartSkeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden data-skeleton="chart" className={cn('flex h-full w-full flex-col justify-between py-3', className)}>
      <div className="border-t border-dashed border-rule" />
      <div className="border-t border-dashed border-rule" />
      <div className="border-t border-dashed border-rule" />
      <div className="border-t border-rule" />
    </div>
  );
}

/** KPI tile shape: label bar, figure bar, detail bar. */
export function KpiSkeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden data-skeleton="kpi" className={cn('flex flex-col gap-2 rounded-panel border border-rule bg-surface px-4 py-3', className)}>
      <Skeleton className="h-3 w-24" />
      <Skeleton className="h-7 w-32" />
      <Skeleton className="h-3 w-40 max-w-full" />
    </div>
  );
}

/** Table shape: a header bar and rows of bars. */
export function TableSkeleton({ rows = config.skeleton.rows, className }: { rows?: number; className?: string }) {
  return (
    <div aria-hidden data-skeleton="table" className={cn('flex flex-col gap-3', className)}>
      <Skeleton className="h-3 w-full" />
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-3 w-full opacity-60" />
      ))}
    </div>
  );
}
