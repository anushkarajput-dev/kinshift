import type { ButtonHTMLAttributes } from "react";

type Props = ButtonHTMLAttributes<HTMLButtonElement> & {
  /** One primary button per screen (DESIGN.md). */
  kind?: "primary" | "secondary" | "quiet";
  /** What the button says while it is working. It keeps its width. */
  busy?: string | false;
  size?: "regular" | "large";
};

const KIND = {
  primary: "bg-accent text-accent-foreground hover:brightness-110",
  secondary: "bg-bubble text-foreground hover:brightness-95",
  quiet: "text-accent-text hover:underline underline-offset-4",
};

export function Button({ kind = "secondary", busy = false, size = "regular", children, className = "", ...rest }: Props) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || Boolean(busy)}
      aria-busy={Boolean(busy)}
      className={`inline-grid place-items-center rounded-pill font-semibold whitespace-nowrap transition-transform duration-120 active:scale-95 disabled:cursor-not-allowed disabled:opacity-50 ${
        kind === "quiet" ? "min-h-11 text-sm" : size === "large" ? "h-13 px-8 text-lg" : "h-11 px-5 text-sm lg:h-9 lg:px-4"
      } ${KIND[kind]} ${className}`}
    >
      {/* Both labels sit in one grid cell, so the width never changes. */}
      <span className={`col-start-1 row-start-1 ${busy ? "invisible" : ""}`}>{children}</span>
      {busy ? <span className="col-start-1 row-start-1">{busy}</span> : null}
    </button>
  );
}
