"use client";

import { ViewTransition, type ReactNode } from "react";
import { useGlide } from "@/lib/useGlide";

type Props = {
  /** Names the row across lists, so one that changes list travels there. */
  id: string;
  on: boolean;
  onPick: () => void;
  children: ReactNode;
};

/** One row of a list that opens something: a button the full width of the
 *  list. The selected one is filled, and the fill glides from row to row. */
export function SelectRow({ id, on, onPick, children }: Props) {
  return (
    <ViewTransition name={`row-${id}`} share="travel" enter="none" exit="none" update="none" default="none">
      <li className="relative">
        {on ? <Fill /> : null}
        <button
          type="button"
          aria-current={on ? "true" : undefined}
          onClick={onPick}
          className={`ring-inside grid min-h-16 w-full grid-cols-[minmax(0,1fr)_auto] content-center gap-x-4 px-4 py-3 text-left transition-colors duration-240 ${
            on ? "text-accent-foreground" : "hover:bg-bubble"
          }`}
        >
          {children}
        </button>
      </li>
    </ViewTransition>
  );
}

function Fill() {
  const fill = useGlide<HTMLSpanElement>();
  return <span ref={fill} aria-hidden="true" className="bg-accent absolute inset-0 -z-1 origin-top" />;
}
