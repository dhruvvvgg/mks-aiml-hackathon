'use client';

interface InsightSentenceProps {
  /** Computed at export time; this component only displays it. */
  text: string | null | undefined;
  /** false hides the sentence (selection below the reliability threshold). */
  reliable?: boolean | null;
}

/** The page's lede: one computed sentence in the subheadline style and the secondary label colour. Hidden when the selection is thin. */
export function InsightSentence({ text, reliable = true }: InsightSentenceProps) {
  if (reliable === false || !text) return null;
  return <p className="max-w-[120ch] text-callout text-ink-2">{text}</p>;
}
