import { CircleAlert, Info, TriangleAlert } from 'lucide-react';
import { cn } from '@/lib/utils';

type NoteTone = 'amber' | 'red' | 'neutral';

interface NoteProps {
  /**
   * amber: a limitation that changes how a number should be read.
   * red: an error or something that did not work.
   * neutral: context that does not change a reading.
   */
  tone?: NoteTone;
  /** Short bold first sentence; the body follows it on the same line. */
  title?: string;
  className?: string;
  children?: React.ReactNode;
}

const toneStyle: Record<NoteTone, { box: string; icon: string; Icon: typeof Info; role: 'note' | 'alert' }> = {
  amber: { box: 'bg-scenario/10', icon: 'text-scenario', Icon: TriangleAlert, role: 'note' },
  red: { box: 'bg-risk/10', icon: 'text-risk', Icon: CircleAlert, role: 'alert' },
  neutral: { box: 'bg-accent', icon: 'text-ink-2', Icon: Info, role: 'note' },
};

/** The one callout of the app: a small icon and a tinted ground. No border, no side stripe. */
export function Note({ tone = 'amber', title, className, children }: NoteProps) {
  const t = toneStyle[tone];
  return (
    <div role={t.role} data-note={tone} className={cn('flex items-start gap-2 rounded-control px-3 py-2 text-body text-ink', t.box, className)}>
      <t.Icon className={cn('mt-0.5 size-4 shrink-0', t.icon)} aria-hidden />
      <div className="min-w-0">
        {title ? <span className="font-semibold">{title} </span> : null}
        {children}
      </div>
    </div>
  );
}
