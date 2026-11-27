interface PageHeaderProps {
  title: string;
  /** Usually an <Insight />: the computed description, with its sources behind a small disclosure. */
  children?: React.ReactNode;
}

/** Page title (large title, bold) and the one-line description under it. The title moves into the toolbar once it scrolls away. */
export function PageHeader({ title, children }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-1.5">
      <h1 className="text-large-title font-bold tracking-[-0.02em]">{title}</h1>
      {children}
    </header>
  );
}
