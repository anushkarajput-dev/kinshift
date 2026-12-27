import type { ReactNode } from "react";

type Props = {
  /** Who wrote it, or who it went to: the words above the first bubble. */
  by: string;
  /** Each message whole, in the order they were written. */
  messages: ReactNode[];
  /** "right" is the agency's side, as in a chat read by the owner. */
  side?: "left" | "right";
  /** On the page itself, and not on a white block: the tail is cut from it. */
  onPage?: boolean;
};

/** Messages taken out of a chat and quoted where they matter. Always whole,
 *  and always under the name of who wrote them. */
export function Wrote({ by, messages, side = "left", onPage = true }: Props) {
  return (
    <figure className={`flex flex-col gap-1 ${side === "right" ? "items-end" : "items-start"}`}>
      <figcaption className="px-3 text-xs text-muted">{by}</figcaption>
      {messages.map((message, index) => (
        <blockquote
          key={index}
          className={`bubble ${onPage ? "on-page" : ""} ${side} fill-other max-w-[80%] rounded-bubble px-4 py-2 text-base leading-snug whitespace-pre-line wrap-anywhere ${
            index === messages.length - 1 ? "tail" : ""
          }`}
        >
          {message}
        </blockquote>
      ))}
    </figure>
  );
}
