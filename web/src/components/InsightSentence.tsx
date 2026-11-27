'use client';

import { Disclosure } from '@/components/ui/disclosure';

interface InsightSentenceProps {
  /** Computed at export time; this component only displays it. */
  text: string | null | undefined;
  /** false hides the sentence (selection below the reliability threshold). */
  reliable?: boolean | null;
}

/** The page's lede: one computed sentence in the subheadline style and the secondary label colour. Hidden when the selection is thin. */
export function InsightSentence({ text, reliable = true }: InsightSentenceProps) {
  if (reliable === false || !text) return null;
  return <p className="max-w-[80ch] text-subheadline text-ink-2">{text}</p>;
}

/** Where the figures come from: one small plain "Sources" disclosure under the lede, closed. Listed once per page, never repeated per card. */
export function InsightSources({ sources }: { sources: string[] }) {
  const unique = [...new Set(sources.filter(Boolean))];
  if (unique.length === 0) return null;
  return (
    <Disclosure className="max-w-[80ch] text-caption-1 text-ink-2" buttonClassName="-ml-1.5 min-h-8 text-caption-1 hover:bg-transparent hover:text-ink" summary="Sources">
      <ul className="mt-0.5 flex flex-col gap-0.5 pl-5 break-words [overflow-wrap:anywhere]">
        {unique.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ul>
    </Disclosure>
  );
}
