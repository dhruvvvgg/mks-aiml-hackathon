interface InsightSentenceProps {
  /** Computed at export time; this component only displays it. */
  text: string | null | undefined;
  /** File the numbers in the sentence come from. */
  source: string | null | undefined;
  /** false hides the sentence (selection below the reliability threshold). */
  reliable?: boolean | null;
}

/** One computed sentence with a small source note. Hidden when the selection is thin. */
export function InsightSentence({ text, source, reliable = true }: InsightSentenceProps) {
  if (reliable === false || !text) return null;
  return (
    <p className="max-w-[72ch] text-body text-ink">
      {text}
      {source ? <span className="ml-2 whitespace-nowrap text-caption text-ink-2">Source: {source}</span> : null}
    </p>
  );
}
