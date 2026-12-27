import type { ReactNode } from "react";

type Props = {
  title: string;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
  /** "large" is the one big title of a column; "small" a list under it. */
  size?: "large" | "small";
};

/** A titled region of a working screen: a large title on the page, and what
 *  belongs to it under it. Its body scrolls beside other columns; the title
 *  stays. No box: the lists inside are the only white shapes. */
export function Panel({ title, aside, children, className = "", size = "small" }: Props) {
  return (
    <section className={`flex min-h-0 min-w-0 flex-col ${className}`}>
      <header className="flex shrink-0 items-baseline justify-between gap-2 px-1 pb-3">
        <h2 className={size === "large" ? "title text-3xl" : "title text-xl"}>{title}</h2>
        {aside ? <span className="shrink-0 text-sm text-muted tabular-nums">{aside}</span> : null}
      </header>
      <div className="relative min-h-0 flex-1 lg:overflow-y-auto lg:overscroll-contain">{children}</div>
    </section>
  );
}

/** A white block of rows or words, as in a phone's settings. */
export function Group({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`overflow-hidden rounded-panel bg-surface ${className}`}>{children}</div>;
}

/** Grey rows of the real height, so nothing jumps when the list arrives. */
export function Rows({ count }: { count: number }) {
  return (
    <ul aria-hidden="true" className="divide-y divide-border overflow-hidden rounded-panel bg-surface">
      {Array.from({ length: count }, (_, row) => (
        <li key={row} className="flex h-16 flex-col justify-center gap-2 px-4">
          <span className="h-3 w-1/3 rounded-pill bg-bubble" />
          <span className="h-3 w-2/3 rounded-pill bg-bubble" />
        </li>
      ))}
    </ul>
  );
}
