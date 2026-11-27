'use client';

import { useId, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Collapse } from '@/components/ui/collapse';
import { cn } from '@/lib/utils';

interface DisclosureProps {
  /** The button text; stays visible when closed. */
  summary: React.ReactNode;
  /** Open on first render. */
  defaultOpen?: boolean;
  /** Controlled use: pass both. */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  className?: string;
  /** Classes for the button. */
  buttonClassName?: string;
  /** Classes for the body wrapper. */
  bodyClassName?: string;
  children: React.ReactNode;
}

/** An Apple disclosure triangle and a block it opens: the triangle turns from right to down and the block grows to its height. Use instead of <details> for anything the reader opens and closes. */
export function Disclosure({ summary, defaultOpen = false, open: controlled, onOpenChange, className, buttonClassName, bodyClassName, children }: DisclosureProps) {
  const [inner, setInner] = useState(defaultOpen);
  const open = controlled ?? inner;
  const id = useId();
  const toggle = () => {
    onOpenChange?.(!open);
    if (controlled === undefined) setInner(!open);
  };
  return (
    <div className={className}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={toggle}
        className={cn(
          'interactive relative inline-flex min-h-8 items-center gap-1 rounded-control px-1.5 text-callout text-ink-2 hover:bg-fill-3 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus max-lg:min-h-11',
          buttonClassName,
        )}
      >
        <ChevronRight className={cn('turn size-4 shrink-0', open && 'rotate-90')} aria-hidden />
        {summary}
      </button>
      <Collapse open={open} id={id}>
        <div className={bodyClassName}>{children}</div>
      </Collapse>
    </div>
  );
}
