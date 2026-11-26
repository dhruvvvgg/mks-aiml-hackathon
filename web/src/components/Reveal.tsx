'use client';

import { useEffect, useState } from 'react';
import { config } from '@/config';
import { cn } from '@/lib/utils';

interface RevealProps {
  /** true once the real content can be drawn. */
  ready: boolean;
  /** What to show until then, in the shape of the content (a <LoadingState />, a skeleton). */
  placeholder: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

/**
 * Placeholder to content without a jump: the content fades in, and the placeholder stays over it (out of the layout)
 * while it fades out, then goes. Until `ready` the placeholder holds the space. The content is only rendered once ready.
 */
export function Reveal({ ready, placeholder, className, children }: RevealProps) {
  const [gone, setGone] = useState(ready);
  useEffect(() => {
    if (!ready) {
      setGone(false);
      return;
    }
    const t = setTimeout(() => setGone(true), config.motion.baseMs);
    return () => clearTimeout(t);
  }, [ready]);
  return (
    <div className={cn('relative min-w-0', className)}>
      {ready ? <div className="reveal-in">{children}</div> : null}
      {!gone ? (
        <div aria-hidden={ready || undefined} className={cn(ready && 'reveal-out pointer-events-none absolute inset-x-0 top-0')}>
          {placeholder}
        </div>
      ) : null}
    </div>
  );
}
