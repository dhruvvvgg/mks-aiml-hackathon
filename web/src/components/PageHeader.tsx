interface PageHeaderProps {
  title: string;
  /** Usually an <Insight />: the computed description, with its sources behind a small disclosure. */
  children?: React.ReactNode;
}

/** Page title (24 px, Barlow Semi Condensed 600) and the one-line description under it. */
export function PageHeader({ title, children }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-1">
      <h1 className="text-title font-semibold">{title}</h1>
      {children}
    </header>
  );
}
