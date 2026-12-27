"use client";

import Link from "next/link";
import { startTransition, useState, type PointerEvent } from "react";
import type { Message } from "@/lib/api";
import { stop } from "@/lib/cases";
import * as shown from "@/lib/showcase";
import { named, storyOf } from "@/lib/story";
import type { Screen } from "./AppBar";
import { Board } from "./Board";
import { Button } from "./Button";
import { CaseList } from "./CaseList";
import { CaseView } from "./CaseView";
import { ChatHead, Composer } from "./ChatParts";
import { EnquiryList } from "./EnquiryList";
import { EnquiryView } from "./EnquiryView";
import { OwnerScreen } from "./OwnerScreen";
import { SandboxFrame } from "./SandboxFrame";
import { StoryView } from "./StoryView";
import { Thread } from "./Thread";
import { Timeline } from "./Timeline";

const SCREENS: { on: Screen; name: string; what: string }[] = [
  { on: "sandbox", name: "Sandbox", what: "What just happened to each shift, and why." },
  { on: "console", name: "Owner’s console", what: "What is waiting for the owner, settled in one press." },
  { on: "enquiries", name: "Enquiries", what: "Where each new family stands, and what the front desk has learned." },
];

/** The end of the landing page: the three working screens by name, and a
 *  tablet with the one being pointed at on it. The tablet runs the screens'
 *  own components on an invented evening, so it is them, not a picture of how
 *  they once looked. It cannot be used here: a press on it opens the screen. */
export function Showcase() {
  const [on, setOn] = useState<Screen>("sandbox");
  // A transition, so the tab on the tablet glides as it does in the app.
  const show = (next: Screen) => next !== on && startTransition(() => setOn(next));
  return (
    <section className="on-deep overflow-hidden bg-deep text-deep-foreground">
      <div className="mx-auto grid max-w-landing gap-12 px-4 py-16 sm:px-6 lg:grid-cols-[20rem_auto] lg:justify-start lg:gap-16 lg:px-8">
        <div>
          <h2 className="title text-4xl lg:text-5xl">Now see the agency’s side.</h2>
          <ul className="mt-8 divide-y divide-deep-line">
            {SCREENS.map((screen) => (
              <li key={screen.on}>
                <Link
                  href={`/${screen.on}`}
                  onPointerMove={(event) => pointed(event) && show(screen.on)}
                  onFocus={() => show(screen.on)}
                  className="group flex flex-col gap-1 rounded-control py-5"
                >
                  <span className={`text-2xl font-semibold underline-offset-4 transition-colors duration-240 group-hover:underline ${on === screen.on ? "" : "lg:text-deep-muted"}`}>
                    {screen.name}
                  </span>
                  <span className="text-base text-deep-muted">{screen.what}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <div className="tablet">
          <div className="tablet-screen bg-background text-foreground" aria-hidden="true" inert>
            <div className="tablet-page">
              {on === "sandbox" ? <SandboxPicture /> : null}
              {on === "console" ? <ConsolePicture /> : null}
              {on === "enquiries" ? <EnquiriesPicture /> : null}
            </div>
          </div>
          <Link href={`/${on}`} tabIndex={-1} aria-hidden="true" className="absolute inset-0" />
        </div>
      </div>
    </section>
  );
}

/** A mouse that moved. When the page scrolls under a still one the browser says
 *  it entered whatever is now below it, and that took the tablet away from
 *  somebody using the keyboard. */
const pointed = (event: PointerEvent) => event.pointerType === "mouse" && (event.movementX !== 0 || event.movementY !== 0);

const nothing = () => {};

function ChatPicture({ label, who, messages, owner = false }: { label: string; who: string; messages: Message[]; owner?: boolean }) {
  const name = shown.PEOPLE.find((person) => person.id === who)?.name;
  return (
    <section className="flex h-full min-h-0 flex-col bg-surface">
      <ChatHead label={label} people={shown.PEOPLE} chosen={who} onPick={nothing}>
        {owner ? <p className="text-xs text-muted">{stop(`Kinshift is answering ${name}`)}</p> : null}
      </ChatHead>
      <div className="relative min-h-0 flex-1 overflow-y-auto px-4 py-3">
        <Thread messages={messages} as={owner ? "owner" : "person"} name={name} />
      </div>
      <div className="p-4">
        {owner ? (
          <div className="flex justify-center">
            <Button>Take over the chat</Button>
          </div>
        ) : (
          <Composer label="Message" value="" onChange={nothing} onSend={nothing} sending={false} />
        )}
      </div>
    </section>
  );
}

function SandboxPicture() {
  const story = storyOf(shown.EVENTS, shown.SHIFTS, shown.PEOPLE);
  return (
    <SandboxFrame
      pictured
      me={shown.ME}
      now={shown.NOW}
      shifts={shown.SHIFTS}
      story={story}
      middle={
        <StoryView story={story} agency={shown.ME.agency} shifts={shown.SHIFTS.length}>
          <Button kind="primary">A caregiver cancels</Button>
          <Button>A caregiver does not turn up</Button>
        </StoryView>
      }
      steps={<Timeline events={named(shown.EVENTS, shown.PEOPLE)} className="order-3 px-4 pt-8 sm:px-6 lg:px-0" />}
      chat={<ChatPicture label="Write as" who="umesh" messages={shown.UMESH_CHAT} />}
      board={<Board shifts={shown.SHIFTS} problem={null} showing={null} className="lg:flex-1" />}
    />
  );
}

function ConsolePicture() {
  const list = { now: shown.NOW, onPick: nothing, empty: null };
  return (
    <OwnerScreen
      pictured
      on="console"
      me={shown.ME}
      now={shown.NOW}
      name="Owner’s console"
      waiting={
        <>
          <CaseList {...list} title="Waiting for you" size="large" cases={shown.WAITING} selected={shown.CASE.id} />
          <div>
            <Button>Cancel a hard-to-fill shift</Button>
          </div>
        </>
      }
      over={<CaseList {...list} title="Settled" cases={shown.SETTLED} selected={null} />}
      detailName="Case"
      detail={<CaseView found={shown.CASE} now={shown.NOW} busy={null} problem={null} onAct={nothing} />}
      chat={<ChatPicture owner label="Chat with" who="sangeeta" messages={shown.CONDITION_CHAT} />}
    />
  );
}

function EnquiriesPicture() {
  const list = { now: shown.NOW, onPick: nothing, empty: null };
  return (
    <OwnerScreen
      pictured
      on="enquiries"
      me={shown.ME}
      now={shown.NOW}
      name="Enquiries"
      waiting={
        <>
          <EnquiryList {...list} title="Open" size="large" enquiries={shown.OPEN} selected={shown.ENQUIRY.id} />
          <div>
            <Button>A new family writes in</Button>
          </div>
        </>
      }
      over={<EnquiryList {...list} title="Closed" enquiries={shown.CLOSED} selected={null} />}
      detailName="Enquiry"
      detail={<EnquiryView found={shown.ENQUIRY} now={shown.NOW} busy={null} problem={null} onAct={nothing} />}
      chat={<ChatPicture owner label="Chat with" who="new1" messages={shown.ENQUIRY_CHAT} />}
    />
  );
}
