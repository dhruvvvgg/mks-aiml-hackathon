import { Filter } from 'lucide-react';
import { config } from '@/config';

/** Says which filters do not narrow this view: one caption line in the page header, 12 px secondary label with a small filter symbol. Keep the text to one line; the full wording stays in its title. */
export function FilterNote({ children }: { children: string }) {
  return (
    <p data-filter-caption="" title={children} className="flex min-w-0 items-center gap-1.5 text-footnote text-ink-2">
      <Filter className="size-3.5 shrink-0" strokeWidth={config.icon.stroke} aria-hidden />
      <span className="truncate">{children}</span>
    </p>
  );
}
