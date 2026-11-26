import { cn } from '@/lib/utils';

interface CollapseProps {
  open: boolean;
  /** Put this on the button's aria-controls. */
  id?: string;
  className?: string;
  children: React.ReactNode;
}

/**
 * The one way to hide and show a block of content. The height animates between 0 and the content's own height
 * (a grid row going 0fr to 1fr, see .collapse in globals.css), so the card it sits in grows and shrinks and the
 * blocks below reflow with it. Closed content is `visibility: hidden` once the row has shrunk, so it cannot take focus or be read out.
 * `collapse-lg` in className keeps it open from the lg breakpoint up, for blocks that only fold away on small screens.
 * Pair it with a button that sets aria-expanded and aria-controls={id}.
 */
export function Collapse({ open, id, className, children }: CollapseProps) {
  return (
    <div id={id} data-open={open} className={cn('collapse', className)}>
      <div className="collapse-inner">{children}</div>
    </div>
  );
}
