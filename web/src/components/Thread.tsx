"use client";

import type { Message } from "@/lib/api";
import { noteOf } from "@/lib/thread";
import { dayOf, timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";

type Writer = "person" | "agent" | "owner";
const writerOf = (message: Message): Writer =>
  message.direction === "in" ? "person" : message.by_owner ? "owner" : "agent";

type Props = {
  messages: Message[];
  as?: "person" | "owner";
  name?: string;
  held?: boolean;
  /** An answer is on its way: three dots, on the side it will come from. */
  awaiting?: boolean;
  /** The first message is new too (the phone), not something already there. */
  fresh?: boolean;
};

/** A chat laid out like a phone's messaging app. Every bubble is a message the
 *  system really received or sent.
 *
 *  Seen as the person (the landing page and the sandbox, where the visitor
 *  writes as a caregiver): their own messages are on the right in the accent
 *  colour and the agency's on the left in grey.
 *
 *  Seen as the owner (the console): the person is on the left and the agency
 *  on the right, Kinshift's messages in grey and the owner's own in the accent
 *  colour. Three people write here, so each run is headed by who wrote it.
 *  `held` is whether the owner holds the chat now. */
export function Thread({ messages, as = "person", name, held = false, awaiting = false, fresh = false }: Props) {
  const settled = useSettled(true, 500);
  const owner = as === "owner";
  const heading: Record<Writer, string> = { person: name ?? "Them", agent: "Kinshift", owner: "You" };
  const spoken: Record<Writer, string> = owner
    ? { person: `${name ?? "They"}: `, agent: "Kinshift: ", owner: "You: " }
    : { person: "You: ", agent: "Kinshift: ", owner: "The owner: " };
  const lastMine = messages.findLastIndex((message) => writerOf(message) === "person");
  return (
    <ol className="thread" aria-live="polite" data-live={fresh ? "" : settled}>
      {messages.map((message, index) => {
        const writer = writerOf(message);
        const right = owner ? writer !== "person" : writer === "person";
        const mine = owner ? writer === "owner" : writer === "person";
        const previous = messages[index - 1];
        const following = messages[index + 1];
        const newRun = !previous || writerOf(previous) !== writer;
        const endsRun = !following || writerOf(following) !== writer;
        // Said in words, because colour and side alone do not say who wrote it.
        // The visitor's last message says it arrived: the API has saved it.
        const note = noteOf(messages, index, as, held) ?? (!owner && index === lastMine ? "Delivered" : null);
        return (
          <li key={message.id} className={right ? "sent" : undefined}>
            <div className={`flex flex-col ${right ? "items-end" : "items-start"} ${newRun && previous ? "pt-3" : "pt-1"}`}>
              {index === 0 ? (
                <span className="mb-3 self-center text-xs text-muted tabular-nums">
                  <span className="font-semibold">{dayOf(message.at)}</span> {timeOf(message.at)}
                </span>
              ) : null}
              {owner && newRun ? <span className="px-3 pb-1 text-xs text-muted">{heading[writer]}</span> : null}
              <p
                className={`bubble max-w-[80%] rounded-bubble px-4 py-2 text-base leading-snug wrap-anywhere ${endsRun ? "tail" : ""} ${
                  right ? "right" : "left"
                } ${mine ? "fill-own" : "fill-other"}`}
              >
                <span className="sr-only">{spoken[writer]}</span>
                {message.body}
              </p>
              {note ? <span className={`px-3 pt-1 text-xs ${note === "Waiting for you" ? "font-semibold text-warning" : "text-muted"}`}>{note}</span> : null}
            </div>
          </li>
        );
      })}
      {awaiting ? (
        <li key="awaiting">
          <div className="flex pt-3">
            <span className="typing bubble tail left fill-other flex h-10 items-center gap-1 rounded-bubble px-4">
              <span className="sr-only">Kinshift is answering</span>
              <i />
              <i />
              <i />
            </span>
          </div>
        </li>
      ) : null}
    </ol>
  );
}
