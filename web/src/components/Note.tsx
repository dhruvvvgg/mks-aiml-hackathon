import { CircleAlert, Info, TriangleAlert } from 'lucide-react';
import { Hint } from '@/components/Hint';
import { cn } from '@/lib/utils';

type NoteTone = 'amber' | 'red' | 'neutral';

interface NoteProps {
  /**
   * amber: a limitation that changes how a number should be read (systemOrange).
   * red: an error or something that did not work (systemRed).
   * neutral: context that does not change a reading.
   */
  tone?: NoteTone;
  /** Short bold first sentence; the body follows it on the same line. */
  title?: string;
  /** The rest of the explanation, in the note's one info button. With it the note is one line (title and a short sentence, ending in an ellipsis; the full text is in its title attribute). */
  hint?: React.ReactNode;
  className?: string;
  children?: React.ReactNode;
}

// tinted fills are solid colours mixed from the tone and the card it sits on, so the note has no transparency of its own
const toneStyle: Record<NoteTone, { box: string; icon: string; Icon: typeof Info; role: 'note' | 'alert' }> = {
  amber: { box: 'bg-[color-mix(in_srgb,var(--scenario)_var(--note-mix),var(--surface))]', icon: 'text-scenario', Icon: TriangleAlert, role: 'note' },
  red: { box: 'bg-[color-mix(in_srgb,var(--risk)_var(--note-mix),var(--surface))]', icon: 'text-risk', Icon: CircleAlert, role: 'alert' },
  neutral: { box: 'bg-[color-mix(in_srgb,var(--ink)_var(--note-mix),var(--surface))]', icon: 'text-ink-2', Icon: Info, role: 'note' },
};

/** The one inline banner of the app: a tinted fill, a symbol, text in the label colour. No border, no side stripe. */
export function Note({ tone = 'amber', title, hint, className, children }: NoteProps) {
  const t = toneStyle[tone];
  return (
    <div role={t.role} data-note={tone} className={cn('flex items-start gap-2 rounded-group px-3 py-2 text-callout text-ink', hint && 'items-center', t.box, className)}>
      <t.Icon className={cn('mt-0.5 size-4 shrink-0', t.icon)} aria-hidden />
      <div className={cn('min-w-0', hint && 'flex-1 truncate')}>
        {title ? <span className="font-semibold">{title} </span> : null}
        {children}
      </div>
      {hint ? (
        <span className="-my-1 -mr-2 shrink-0">
          <Hint label={title ?? 'this note'}>{hint}</Hint>
        </span>
      ) : null}
    </div>
  );
}
