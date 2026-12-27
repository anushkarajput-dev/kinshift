import type { ReactNode } from "react";
import type { Me, Shift } from "@/lib/api";
import type { Story } from "@/lib/story";
import { AppBar } from "./AppBar";
import { Day } from "./Day";

type Props = {
  me: Me | null;
  now: string | null;
  shifts: Shift[] | null;
  story: Story | null;
  /** The shift in the middle. */
  middle: ReactNode;
  /** Every step, under it. */
  steps: ReactNode;
  chat: ReactNode;
  board: ReactNode;
  /** Fills the box it is in, and not the window: a picture of the screen. */
  pictured?: boolean;
};

/** The frame of the sandbox: the agency's day across the top, the board on the
 *  left, the shift something happened to in the middle, a chat on the right.
 *  On a phone: the day, what happened, the chat, then the rest. */
export function SandboxFrame({ me, now, shifts, story, middle, steps, chat, board, pictured = false }: Props) {
  const Main = pictured ? "div" : "main";
  return (
    <div className={`flex flex-col text-sm ${pictured ? "lg:h-full" : "lg:h-dvh"}`}>
      <AppBar on="sandbox" me={me} now={now} />
      {now ? <Day shifts={shifts} now={now} showing={story?.shift.id ?? null} until={story?.until ?? null} /> : null}
      <Main className="flex min-h-0 flex-1 flex-col lg:grid lg:grid-cols-[minmax(0,4fr)_minmax(0,6fr)_minmax(0,4fr)]">
        <div className="relative contents min-h-0 lg:order-2 lg:block lg:overflow-y-auto lg:overscroll-contain lg:px-8 lg:py-8">
          <div className="order-1 px-4 pt-6 pb-8 sm:px-6 lg:p-0">{middle}</div>
          {steps}
        </div>
        <div className="order-2 min-h-0 border-y border-border lg:order-3 lg:grid lg:border-y-0 lg:border-l">{chat}</div>
        <div className="order-4 flex min-h-0 flex-col px-4 pt-8 sm:px-6 lg:order-1 lg:border-r lg:border-border lg:px-6">{board}</div>
      </Main>
    </div>
  );
}
