interface InsightSentenceProps {
  /** Computed at export time; this component only displays it. */
  text: string | null | undefined;
  /** false hides the sentence (selection below the reliability threshold). */
  reliable?: boolean | null;
  /** The first sentence is the description; later ones are quieter. */
  lead?: boolean;
}

/** One computed sentence. Its source is shown once, under all the sentences (see <Insight />). Hidden when the selection is thin. */
export function InsightSentence({ text, reliable = true, lead = true }: InsightSentenceProps) {
  if (reliable === false || !text) return null;
  return <p className={lead ? 'max-w-[72ch] text-section text-ink' : 'max-w-[72ch] text-body text-ink-2'}>{text}</p>;
}

/** Source note: one small muted line for one file, a native disclosure for several. */
export function InsightSources({ sources }: { sources: string[] }) {
  const unique = [...new Set(sources.filter(Boolean))];
  if (unique.length === 0) return null;
  if (unique.length === 1) {
    return <p className="max-w-[72ch] break-words text-caption text-ink-2 [overflow-wrap:anywhere]">Source: {unique[0]}</p>;
  }
  return (
    <details className="group max-w-[72ch] text-caption text-ink-2">
      <summary className="w-fit cursor-pointer rounded-control py-0.5 hover:text-ink focus-visible:outline-2 focus-visible:outline-focus">
        Sources ({unique.length})
      </summary>
      <ul data-disclosure-body className="mt-1 flex flex-col gap-0.5 break-words [overflow-wrap:anywhere]">
        {unique.map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ul>
    </details>
  );
}
