"use client";

import type { ReactNode } from "react";
import type { Me } from "@/lib/api";
import { AppBar, type Place } from "./AppBar";
import { Rows } from "./Panel";

type Props = {
  on: Place;
  me: Me | null;
  now: string | null;
  /** The page's own name, for a screen reader. */
  name: string;
  /** What is waiting, and what the visitor can start. */
  waiting: ReactNode;
  /** What is over. On a phone it comes last: it is the least urgent. */
  over: ReactNode;
  /** The name of the middle column, for a screen reader: "Case". */
  detailName: string;
  /** null on a phone where the thing itself opens in a sheet instead. */
  detail: ReactNode;
  /** The right column: the chat, or on the care screen the weekly questions. */
  chat: ReactNode;
  /** Fills the box it is in, and not the window: a picture of the screen. */
  pictured?: boolean;
};

/** The frame of the owner's screens, like a mail app on a tablet: what is
 *  waiting on the left, the one that is open in the middle, the chat on the
 *  right. Each column scrolls by itself. On a phone they stack. */
export function OwnerScreen({ on, me, now, name, waiting, over, detailName, detail, chat, pictured = false }: Props) {
  const Main = pictured ? "div" : "main";
  return (
    <div className={`flex flex-col text-sm ${pictured ? "lg:h-full" : "lg:h-dvh"}`}>
      <AppBar on={on} me={me} now={now} />
      <Main className="flex min-h-0 flex-1 flex-col lg:grid lg:grid-cols-[minmax(0,4fr)_minmax(0,6fr)_minmax(0,4fr)]">
        {pictured ? null : <h1 className="sr-only">{name}</h1>}
        <div className="relative contents min-h-0 lg:flex lg:flex-col lg:gap-8 lg:overflow-y-auto lg:overscroll-contain lg:border-r lg:border-border lg:px-6 lg:pt-8 lg:pb-4">
          <div className="order-1 flex flex-col gap-6 px-4 py-6 sm:px-6 lg:p-0">{waiting}</div>
          <div className="order-4 flex flex-col gap-8 border-t border-border px-4 py-6 sm:px-6 lg:grow lg:border-t-0 lg:p-0">{over}</div>
        </div>
        <div data-empty={detail === null ? "" : undefined} className="relative order-2 min-h-0 min-w-0 max-lg:data-empty:hidden border-t border-border px-4 py-6 sm:px-6 lg:overflow-y-auto lg:overscroll-contain lg:border-t-0 lg:px-8 lg:py-8">
          <section>
            <h2 className="sr-only">{detailName}</h2>
            {detail}
          </section>
        </div>
        <div className="order-3 min-h-0 border-t border-border lg:grid lg:border-t-0 lg:border-l">{chat}</div>
      </Main>
    </div>
  );
}

/** What the middle column shows when there is nothing to open yet, when it
 *  could not be loaded, or while it is on its way. */
export function NoDetail({ picked, problem, children }: { picked: boolean; problem: string | null; children: ReactNode }) {
  if (!picked) return <p className="text-base text-muted">{children}</p>;
  if (problem) {
    return (
      <p role="alert" className="text-danger">
        {problem}
      </p>
    );
  }
  return <Rows count={6} />;
}
