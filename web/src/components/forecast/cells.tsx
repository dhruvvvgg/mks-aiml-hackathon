import { colors, heatStyle } from '@/lib/chartTheme';
import { useActiveTheme } from '@/lib/theme';
import { formatSignedPct } from '@/lib/format';

/**
 * Bias cell on the diverging scale: risk (forecast below actual) through the surface colour to history (forecast above).
 * `limit` is the largest absolute bias on the table, so the strongest cell is fully coloured.
 */
export function BiasCell({ value, limit }: { value: number | null | undefined; limit: number }) {
  const theme = useActiveTheme();
  if (value === null || value === undefined) return <span>-</span>;
  const strength = limit > 0 ? Math.abs(value) / limit : 0;
  const heat = heatStyle(value < 0 ? colors.risk : colors.history, strength, theme);
  return (
    <span
      className="inline-block min-w-16 rounded-control px-2 py-0.5 text-right font-medium tabular-nums"
      style={heat}
    >
      {formatSignedPct(value)}
    </span>
  );
}

/** One-line key for the diverging bias scale. */
export function BiasLegend() {
  return (
    <p className="flex flex-wrap items-center gap-2 text-footnote text-ink-2">
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded-control" style={{ background: colors.risk }} aria-hidden />
        Negative bias: forecast below actual (short)
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded-control border border-rule" style={{ background: colors.surface }} aria-hidden />
        Near zero
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded-control" style={{ background: colors.history }} aria-hidden />
        Positive bias: forecast above actual (over)
      </span>
    </p>
  );
}

/** A small caption for model notes. */
export function Caption({ children }: { children: React.ReactNode }) {
  return <p className="text-callout text-ink-2">{children}</p>;
}
