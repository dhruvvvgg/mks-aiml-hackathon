import { colors } from '@/lib/chartTheme';
import { formatSignedPct } from '@/lib/format';
import { config } from '@/config';

const white = '#FFFFFF';

/** Mix of a colour into white by a 0 to 1 strength, as a CSS colour. */
export function tint(color: string, strength: number): string {
  const pct = Math.min(1, Math.max(0, strength)) * config.format.percentScale;
  return `color-mix(in srgb, ${color} ${pct}%, ${white})`;
}

/**
 * Bias cell on the diverging scale: risk (forecast below actual) through white to history (forecast above).
 * `limit` is the largest absolute bias on the table, so the strongest cell is fully coloured.
 */
export function BiasCell({ value, limit }: { value: number | null | undefined; limit: number }) {
  if (value === null || value === undefined) return <span>-</span>;
  const strength = limit > 0 ? Math.abs(value) / limit : 0;
  const bg = tint(value < 0 ? colors.risk : colors.history, strength);
  const dark = strength > 1 / 2;
  return (
    <span
      className="inline-block min-w-16 rounded-control px-2 py-0.5 text-right font-medium tabular-nums"
      style={{ background: bg, color: dark ? white : colors.ink }}
    >
      {formatSignedPct(value)}
    </span>
  );
}

/** One-line key for the diverging bias scale. */
export function BiasLegend() {
  return (
    <p className="flex flex-wrap items-center gap-2 text-caption text-ink-2">
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded-control" style={{ background: colors.risk }} aria-hidden />
        Negative bias: forecast below actual (short)
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block size-3 rounded-control border border-rule" style={{ background: white }} aria-hidden />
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
export function Note({ children }: { children: React.ReactNode }) {
  return <p className="text-label text-ink-2">{children}</p>;
}
