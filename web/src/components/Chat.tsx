"use client";

import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { ApiError, api, type DeskFacts, type Message, type Person, type Reading } from "@/lib/api";
import { useNewestInView } from "@/lib/useNewestInView";
import { useReloadOn } from "@/lib/useTimeline";
import { Button } from "./Button";
import { ChatHead, Composer } from "./ChatParts";
import { Caution } from "./ReadingNote";
import { Thread } from "./Thread";

type Props = {
  people: Person[] | null;
  /** Who the visitor writes as; "" for the first person of the list. */
  personId: string;
  onPick: (personId: string) => void;
  signal: number;
  /** Loads the people again, after a new family was added. Without it this
   *  chat adds no families. */
  onAdded?: () => Promise<unknown>;
  /** What a visitor is told before writing as an applicant, in the API's
   *  words: what their answers are compared with, and by what. */
  notice?: string;
  /** Who reads what is typed here, as the server reports it. */
  reader: Reading["reader"] | undefined;
  /** The message field, so the page can put the cursor in it. */
  field?: RefObject<HTMLInputElement | null>;
  /** More to do at the top of the chat. */
  children?: ReactNode;
};

/** Write as anyone in the sandbox and read what Kinshift says back. A visitor
 *  can also add a new family: someone the agency has never heard from, who is
 *  answered by the front desk (spec 005). */
export function Chat({ people, personId, onPick, signal, onAdded, notice, reader, field, children }: Props) {
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [adding, setAdding] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // Why a new family could not be added. Shown under that button, not under
  // the message field: on a phone the two are a screen apart.
  const [notAdded, setNotAdded] = useState<string | null>(null);
  const [facts, setFacts] = useState<DeskFacts | null>(null);

  const chosen = personId || people?.[0]?.id || "";
  const person = people?.find((p) => p.id === chosen);
  const stranger = person?.role === "enquirer";
  const applicant = person?.role === "applicant";

  const load = () => {
    if (chosen) api.messages(chosen).then(setMessages).catch(() => {});
  };
  useReloadOn(`${chosen}:${signal}`, load, Boolean(chosen));
  const thread = useNewestInView<HTMLDivElement>(`${chosen}:${messages?.length}`);

  // What the front desk may say comes from the agency's facts. They are shown
  // beside a new family's chat, so a price it tells can be checked.
  useEffect(() => {
    if (stranger && !facts) api.deskFacts().then(setFacts).catch(() => {});
  }, [stranger, facts]);

  async function send() {
    if (!chosen || !draft.trim()) return;
    setSending(true);
    setProblem(null);
    try {
      await api.say(chosen, draft.trim());
      setDraft("");
      load();
    } catch (error) {
      setProblem((error as ApiError).message); // what they typed stays in the field
    } finally {
      setSending(false);
    }
  }

  async function addFamily() {
    setAdding(true);
    setNotAdded(null);
    try {
      const family = await api.newFamily();
      await onAdded?.();
      setMessages(null);
      onPick(family.id);
    } catch (error) {
      setNotAdded((error as ApiError).message);
    } finally {
      setAdding(false);
    }
  }

  return (
    <section className="flex h-160 min-h-0 flex-col bg-surface lg:h-auto">
      <h2 className="sr-only">Chat</h2>
      <ChatHead
        label="Write as"
        people={people}
        chosen={chosen}
        onPick={(next) => {
          onPick(next);
          setMessages(null);
          setProblem(null);
        }}
      >
        {onAdded ? (
          <Button onClick={addFamily} busy={adding && "Adding…"} disabled={!people}>
            Write as a new family
          </Button>
        ) : null}
        {children}
        {notAdded ? (
          <p role="alert" className="text-danger">
            {notAdded}
          </p>
        ) : null}
        {stranger ? (
          <p className="text-left text-xs text-muted">
            New families are answered by the front desk.
            {facts
              ? ` Its prices are invented: ${facts.rate_card.join("; ")}. Callbacks are booked in office hours, ${facts.office_hours}.`
              : " Its prices are invented."}
          </p>
        ) : null}
      </ChatHead>

      <div ref={thread} className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3">
        {messages?.length ? <Thread key={chosen} messages={messages} /> : null}
        {messages?.length === 0 ? (
          <p className="px-4 pt-8 text-center text-muted">
            No messages with {person?.name} yet. Write as them below, for example{" "}
            {stranger
              ? "“Papa ke liye raat ki care chahiye, Sector 45 mein”"
              : applicant
                ? "“Namaste, mujhe caregiver ka kaam chahiye”"
                : "“Kal nahi aa paungi”"}
            .
          </p>
        ) : null}
      </div>

      <div className="flex flex-col gap-2 px-4 pt-2 pb-4">
        <Composer
          label={`Message${person ? ` from ${person.name}` : ""}`}
          value={draft}
          onChange={setDraft}
          onSend={send}
          sending={sending}
          disabled={!chosen}
          field={field}
        />
        {problem ? (
          <p role="alert" className="text-danger">
            {problem}
          </p>
        ) : null}
        {/* An applicant's notice says who reads their words too, so it takes
            the place of the other caution. */}
        <div className="text-xs">{applicant ? <p>{notice}</p> : <Caution reader={reader} />}</div>
      </div>
    </section>
  );
}
