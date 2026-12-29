"use client";

import Link from "next/link";
import { ViewTransition } from "react";
import type { Me } from "@/lib/api";
import { dayOf, timeOf } from "@/lib/timeline";
import { Clock } from "./Clock";
import { Wordmark } from "./Logo";

export type Screen = "sandbox" | "console" | "enquiries" | "applicants" | "care";
/** Where the visitor is: one of the screens, or the agency's rules. */
export type Place = Screen | "rules";

const SCREENS: [Screen, string][] = [
  ["sandbox", "Sandbox"],
  ["console", "Console"],
  ["enquiries", "Enquiries"],
  ["applicants", "Applicants"],
  ["care", "Care"],
];

/** The screens of a sandbox, as one segmented control. The raised tab is
 *  the screen you are on, and it glides there from the last one. Only going
 *  from screen to screen moves it (`share`), never a list changing below. */
export function Screens({ on }: { on: Place }) {
  const shape = "relative flex h-11 items-center justify-center rounded-pill text-sm whitespace-nowrap sm:px-3 lg:h-8 lg:px-5";
  return (
    <nav aria-label="Screens" className="grid grid-flow-col rounded-pill bg-bubble p-1">
      {SCREENS.map(([to, label]) => {
        // Named, like the tab under it, so that it is drawn above the tab
        // while the tab is on its way.
        const words = (
          <ViewTransition name={`screen-${to}`} share="auto" default="none">
            <span className="relative">{label}</span>
          </ViewTransition>
        );
        return on === to ? (
          <span key={to} aria-current="page" className={`${shape} font-semibold`}>
            <Here />
            {words}
          </span>
        ) : (
          <Link key={to} href={`/${to}`} className={`${shape} text-muted hover:text-foreground`}>
            {words}
          </Link>
        );
      })}
    </nav>
  );
}

/** The raised shape under where you are. */
function Here() {
  return (
    <ViewTransition name="screen-here" share="auto" default="none">
      <span aria-hidden="true" className="absolute inset-0 rounded-pill bg-thumb shadow-thumb" />
    </ViewTransition>
  );
}

/** The rules belong to the agency and not to the day's work, so they are
 *  reached from beside its name. Open, it is raised like a tab. */
function RulesLink({ on }: { on: boolean }) {
  const shape = "relative flex h-11 shrink-0 items-center rounded-pill px-3 text-sm lg:h-8 lg:px-4";
  return on ? (
    <span aria-current="page" className={`${shape} font-semibold`}>
      <Here />
      <span className="relative">Rules</span>
    </span>
  ) : (
    <Link href="/rules" className={`${shape} text-muted hover:text-foreground`}>
      Rules
    </Link>
  );
}

/** The bar over the working screens: the name, the screens, and the
 *  agency with its clock running at the sandbox's own speed. */
export function AppBar({ on, me, now }: { on: Place; me: Me | null; now: string | null }) {
  return (
    <header className="sticky top-0 z-10 grid shrink-0 grid-cols-[auto_minmax(0,1fr)] items-center gap-x-4 gap-y-2 border-b border-border bg-background px-4 py-2 sm:px-6 lg:grid-cols-[1fr_auto_1fr]">
      <Link href="/" className="flex h-11 items-center justify-self-start rounded-control">
        <Wordmark />
      </Link>
      <div className="col-span-2 row-start-2 lg:col-span-1 lg:col-start-2 lg:row-start-1">
        <Screens on={on} />
      </div>
      <div className="flex min-w-0 items-center justify-end gap-1 lg:col-start-3 lg:row-start-1 lg:gap-2">
        <p className="flex min-w-0 flex-col items-end text-xs text-muted lg:flex-row lg:gap-2 lg:text-sm">
          <span className="max-w-full truncate font-semibold text-foreground">{me?.agency}</span>
          {now ? <Clock text={`${dayOf(now)} ${timeOf(now)}`} /> : null}
        </p>
        <RulesLink on={on === "rules"} />
      </div>
    </header>
  );
}
