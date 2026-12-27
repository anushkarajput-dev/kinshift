"use client";

import { useSettled } from "@/lib/useSettled";

/** A time whose digits roll as they change. A screen reader gets the plain
 *  words; the rolling ones are hidden from it. */
export function Clock({ text, className = "" }: { text: string; className?: string }) {
  const live = useSettled(true, 300);
  return (
    <span className={`tabular-nums ${className}`} data-live={live}>
      <span className="sr-only">{text}</span>
      <span aria-hidden="true" className="whitespace-pre">
        {Array.from(text, (letter, at) => (
          <span key={`${at}:${letter}`} className="roll">
            {letter}
          </span>
        ))}
      </span>
    </span>
  );
}
