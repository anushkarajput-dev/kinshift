"use client";

import type { ReactNode } from "react";
import type { Story } from "@/lib/story";
import { dayOf, timeOf, type Tone } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Avatar } from "./Avatar";
import { Pair } from "./Pair";

type Props = {
  story: Story | null;
  agency: string | null;
  /** How many shifts are on the board, once it has loaded. */
  shifts: number | null;
  /** The demo buttons: what the visitor can make happen to it. */
  children: ReactNode;
};

const SAID: Record<Tone, string> = {
  neutral: "text-muted",
  success: "text-success font-semibold",
  warning: "text-warning font-semibold",
  danger: "text-danger font-semibold",
};

/** A sentence whose name is not split over two lines. The text is unchanged. */
function inOnePiece(text: string, name: string): ReactNode {
  const at = text.indexOf(name);
  if (at < 0) return text;
  const end = at + name.length;
  return (
    <>
      {text.slice(0, at)}
      <span className="whitespace-nowrap">{name}</span>
      {text.slice(end)}
    </>
  );
}

/** The middle of the sandbox: the one shift something has just happened to,
 *  how it stands, and who has been asked. Before that, what to press. */
export function StoryView({ story, agency, shifts, children }: Props) {
  const live = useSettled(shifts !== null, 900);
  const { shift, asked, until } = story ?? { shift: null, asked: [], until: null };
  return (
    <section aria-label="The shift" className="flex shrink-0 flex-col gap-4" data-live={live}>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:gap-8">
        <Pair
          state={story?.rings ?? "linked"}
          family={shift?.client}
          caregiver={shift?.caregiver}
          className="w-36 shrink-0 sm:w-44"
        />
        <div className="min-w-0" aria-live="polite">
          <h1 className="overflow-hidden pb-1 text-3xl leading-tight">
            <span key={story?.title ?? "none"} className="title roll text-pretty">
              {story ? inOnePiece(story.title, story.shift.client) : (agency ?? "Sandbox")}
            </span>
          </h1>
          <p className="mt-1 text-base text-muted tabular-nums">
            {shift ? `${dayOf(shift.starts_at)} ${timeOf(shift.starts_at)}` : null}
            {until ? `. Asking until ${timeOf(until)}` : null}
            {!shift && shifts !== null ? `${shifts} shifts under way or coming up. Cancel one and watch it get refilled.` : null}
          </p>
        </div>
      </div>
      {/* Above the list, so they stay put while it grows. */}
      <div className="flex flex-wrap gap-2">{children}</div>
      {asked.length ? (
        <ul className="arrivals divide-y divide-border overflow-hidden rounded-panel bg-surface" data-live={live} aria-label="Who was asked">
          {asked.map((person) => (
            <li key={person.id}>
              <div className="relative isolate flex min-h-12 items-center gap-3 px-4 py-2">
                {person.said.startsWith("Said") ? <span className="flash" /> : null}
                <Avatar name={person.name} size="small" />
                <span className="min-w-0 flex-1 truncate text-base">{person.name}</span>
                <span key={`${person.said}:said`} className={`roll text-right ${SAID[person.tone]}`}>
                  {person.said}
                </span>
              </div>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
