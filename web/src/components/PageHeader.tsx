interface PageHeaderProps {
  title: string;
  /** Usually an <InsightSentence />. */
  children?: React.ReactNode;
}

export function PageHeader({ title, children }: PageHeaderProps) {
  return (
    <header className="flex flex-col gap-1">
      <h1 className="text-title font-semibold">{title}</h1>
      {children}
    </header>
  );
}
