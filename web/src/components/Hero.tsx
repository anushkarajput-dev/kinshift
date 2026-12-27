"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api, type Me, type Message, type Person, type Reading, type Shift } from "@/lib/api";
import { aboutShift, named, ringsOf } from "@/lib/story";
import { dayOf, timeOf } from "@/lib/timeline";
import { useAgencyClock, useRealClock } from "@/lib/useClock";
import { useNewestInView } from "@/lib/useNewestInView";
import { useTimeline } from "@/lib/useTimeline";
import { Button } from "./Button";
import { Composer } from "./ChatParts";
import { Device, type Island } from "./Device";
import { Logo } from "./Logo";
import { Caution, HowItIsRead } from "./ReadingNote";
import { Thread } from "./Thread";
import { Steps } from "./Timeline";

type Stage =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "live"; shiftId: string }
  | { kind: "error"; message: string };

type Who = { person_id: string; name: string; replies: string[] };

/** The landing page's demo. The visitor cancels the next shift and then
 *  answers, as a caregiver, the offer the system really sends. The phone plays
 *  what the events say: it asks, a message lands, it opens. */
export function Hero() {
  const [stage, setStage] = useState<Stage>({ kind: "idle" });
  const shiftId = stage.kind === "live" ? stage.shiftId : null;
  const { events, expired } = useTimeline(stage.kind === "live");
  const [messages, setMessages] = useState<Message[]>([]);
  const [shift, setShift] = useState<Shift | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [people, setPeople] = useState<Person[] | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // The offer lands on the lock screen; then the phone opens to the chat.
  const [opened, setOpened] = useState(false);
  // The last message the visitor sent, while an answer to it is awaited.
  const [awaiting, setAwaiting] = useState(false);
  // The island opens once when the shift is settled, then closes again.
  const [told, setTold] = useState(false);
  // How a typed message is read. The server says; this page shows its sentence.
  const [reading, setReading] = useState<Reading | null>(null);
  useEffect(() => {
    api.reading().then(setReading).catch(() => {});
  }, []);

  const live = stage.kind === "live" && !expired;
  useEffect(() => {
    if (!live) return;
    const ask = () => api.me().then(setMe).catch(() => {});
    ask();
    api.people("caregiver").then(setPeople).catch(() => {});
    const timer = window.setInterval(ask, 5000);
    return () => window.clearInterval(timer);
  }, [live]);
  const agencyNow = useAgencyClock(live ? me : null);
  const realNow = useRealClock();

  const cast = useMemo(
    () => events.find((e) => e.type === "demo.visitor_plays" && e.data.shift_id === shiftId) ?? null,
    [events, shiftId],
  );
  const who = (cast?.data as Who | undefined) ?? null;

  const personId = who?.person_id ?? null;
  // Any new message event means the thread may have changed.
  const messageEvents = events.filter((e) => e.type.startsWith("message.")).length;
  useEffect(() => {
    if (personId) api.messages(personId).then(setMessages).catch(() => {});
  }, [personId, messageEvents]);

  // The shift's fate is whatever the board says; the page does not work it out.
  const settled = events.filter(
    (e) => e.subject_id === shiftId && (e.type === "shift.confirmed" || e.type === "shift.escalated"),
  ).length;
  useEffect(() => {
    if (shiftId && settled) {
      api.shifts().then((all) => setShift(all.find((s) => s.id === shiftId) ?? null)).catch(() => {});
    }
  }, [shiftId, settled]);

  const confirmedAt = events.find((e) => e.type === "shift.confirmed" && e.subject_id === shiftId)?.id;
  const toFamily = confirmedAt
    ? events.find((e) => e.id > confirmedAt && e.type === "message.queued" && /family/i.test(e.reason ?? ""))
    : null;
  const mine = Boolean(shift && who && shift.status === "confirmed" && shift.caregiver === who.name);

  // Long enough to read the notification, short enough not to wait for.
  const offered = live && who !== null && messages.length > 0;
  useEffect(() => {
    if (!offered) return;
    const timer = window.setTimeout(() => setOpened(true), 2600);
    return () => window.clearTimeout(timer);
  }, [offered]);

  // Dots while an answer is due. If none comes, they stop: nothing is claimed.
  const last = messages[messages.length - 1];
  const waitingFor = opened && last?.direction === "in" ? last.id : null;
  useEffect(() => {
    if (waitingFor === null) return;
    const on = window.setTimeout(() => setAwaiting(true), 700);
    const off = window.setTimeout(() => setAwaiting(false), 14_000);
    return () => {
      window.clearTimeout(on);
      window.clearTimeout(off);
      setAwaiting(false);
    };
  }, [waitingFor]);

  const fate = shift && settled ? shift.status : null;
  useEffect(() => {
    if (!fate) return;
    const on = window.setTimeout(() => setTold(true), 300);
    const off = window.setTimeout(() => setTold(false), 5600);
    return () => {
      window.clearTimeout(on);
      window.clearTimeout(off);
    };
  }, [fate]);

  // What happens next happens on the phone: bring it into view, once the words
  // above it have changed. On a wide window it usually is already.
  const phone = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!shiftId) return;
    phone.current?.scrollIntoView({ behavior: "smooth", block: window.innerWidth < 1024 ? "center" : "nearest" });
  }, [shiftId]);

  async function start() {
    setStage({ kind: "starting" });
    try {
      await api.startSandbox();
      const played = await api.play();
      setMessages([]);
      setShift(null);
      setOpened(false);
      setTold(false);
      setStage({ kind: "live", shiftId: played.shift_id });
    } catch (error) {
      setStage({ kind: "error", message: (error as ApiError).message });
    }
  }

  async function say(text: string) {
    if (!who || !text.trim()) return;
    setSending(true);
    setProblem(null);
    try {
      await api.say(who.person_id, text.trim());
      setDraft("");
      setMessages(await api.messages(who.person_id));
    } catch (error) {
      setProblem((error as ApiError).message); // what they typed stays in the field
    } finally {
      setSending(false);
    }
  }

  // Played a second time, the same person may have an older chat with Kinshift:
  // only what was said since this shift was offered counts.
  const answered = messages.some((m) => m.direction === "in" && cast !== null && m.at >= cast.at);
  const offer = messages.findLast((m) => m.direction === "out")?.body ?? null;
  const quick = opened && who && !answered && !settled ? who.replies : null;
  const screen = useNewestInView<HTMLDivElement>(`${messages.length}:${opened}:${awaiting}:${quick === null}`);
  // The decisions only. The messages are on the phone, and every step is in the sandbox.
  const steps = named(aboutShift(events, shiftId).filter((e) => /^(shift|offer)\./.test(e.type)), people);

  const rings = !live ? "linked" : shift && settled ? ringsOf(shift) : "looking";
  const which = shift ? `${shift.client}, ${dayOf(shift.starts_at)} ${timeOf(shift.starts_at)}` : "";
  const island: Island = !live
    ? { size: "none", title: "", detail: "" }
    : !settled || !shift
      ? { size: "small", title: "Asking", detail: "" }
      : {
          size: told ? "open" : "none",
          title: mine ? "Shift confirmed" : shift.status === "confirmed" ? "Shift filled" : "With the owner",
          detail: which,
        };

  return (
    // On a phone, in reading order. On a wide window, three columns: what the
    // visitor does, the phone, and what the agency does. The headline lies
    // across all three, with the phone standing in the middle of it.
    <section className="flex flex-col gap-8 pt-8 lg:grid lg:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] lg:grid-rows-[auto_minmax(0,1fr)] lg:gap-x-12 lg:gap-y-8 lg:pt-6">
      <h1 className="headline lg:col-span-3 lg:col-start-1 lg:row-start-1 lg:pt-8">
        <span className="bubble tail left fill-other">
          <span>Cancelled</span> <span>shifts,</span>
        </span>{" "}
        <span className="bubble tail right fill-own">
          <span>refilled</span> <span>over chat.</span>
        </span>
      </h1>

      <div className="flex flex-col items-center gap-6 text-center lg:col-start-1 lg:row-start-2 lg:-mt-12 lg:items-start lg:text-left">
        {live ? (
          <div className="flex max-w-[34ch] flex-col gap-3" aria-live="polite">
            <h2 className="text-2xl text-balance lg:text-3xl">
              {who ? (
                <>
                  You are <span className="whitespace-nowrap">{who.name},</span>{" "}
                  <span className="whitespace-nowrap">a caregiver.</span>{" "}
                  <span className="whitespace-nowrap">This is your phone.</span>
                </>
              ) : (
                "Asking the caregivers who are free…"
              )}
            </h2>
            <p className="text-lg text-pretty text-muted">
              {who
                ? "Kinshift has just asked you to cover a shift. Answer in Hindi, English or a mix."
                : "An hour passes in a minute here. Watch the clock."}
            </p>
          </div>
        ) : (
          <p className="max-w-[36ch] text-lg text-pretty text-muted lg:text-2xl lg:leading-snug">
            Kinshift messages the caregivers who are free and suitable, confirms exactly one, and tells the family who
            is coming.
          </p>
        )}
        <div className="flex flex-col items-center gap-4 lg:items-start">
          {/* While the visitor has an offer to answer, the thing to press is on the phone. */}
          <Button
            kind={live && !fate ? "secondary" : "primary"}
            size="large"
            onClick={start}
            busy={stage.kind === "starting" && "Cancelling…"}
          >
            {live ? "Cancel another shift" : "Cancel the next shift"}
          </Button>
          {stage.kind === "error" ? (
            <p role="alert" className="text-base text-danger">
              {stage.message}
            </p>
          ) : (
            <p className="text-sm text-muted">
              {expired
                ? "This sandbox has ended. They last two hours. Start a new one to carry on."
                : "Try it on a made-up agency. You answer as a caregiver."}
            </p>
          )}
        </div>
      </div>

      <div className="flex w-full flex-col items-center gap-4 lg:relative lg:z-1 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:w-auto">
        <div className="device-stage flex w-full justify-center">
          <Device
            phone={phone}
            now={agencyNow ?? realNow}
            resting={!live}
            rings={rings}
            island={island}
            notice={offered && !opened ? offer : null}
            open={live && opened}
            onOpen={() => setOpened(true)}
          >
            <div className="flex flex-col items-center gap-1 border-b border-border pb-2">
              <span className="overflow-hidden rounded-pill">
                <Logo size={44} />
              </span>
              <span className="text-xs font-medium">Kinshift</span>
            </div>
            <div ref={screen} className="relative min-h-0 flex-1 overflow-y-auto px-4 py-3">
              {live && opened ? <Thread messages={messages} awaiting={awaiting} fresh /> : null}
            </div>
            <div className="flex flex-col gap-2 px-3 pt-2 pb-1">
              <Composer
                label={who ? `Reply as ${who.name}` : "Reply"}
                value={draft}
                onChange={setDraft}
                onSend={() => say(draft)}
                sending={sending}
                disabled={!live || !who}
                placeholder={who ? `Reply as ${who.name}` : undefined}
              />
              {problem ? (
                <p role="alert" className="px-3 text-sm text-danger">
                  {problem}
                </p>
              ) : null}
            </div>
            {quick ? (
              <div className="quick grid grid-flow-col divide-x divide-border bg-bubble">
                {quick.map((reply) => (
                  <button
                    key={reply}
                    type="button"
                    onClick={() => say(reply)}
                    disabled={sending}
                    className="ring-inside h-12 px-2 text-base font-medium active:bg-border disabled:opacity-60"
                  >
                    {reply}
                  </button>
                ))}
              </div>
            ) : null}
          </Device>
        </div>
        <div className="max-w-[44ch] text-center text-sm">
          <Caution reader={reading?.reader} />
        </div>
      </div>

      <div className="flex w-full flex-col gap-6 lg:col-start-3 lg:row-start-2">
        {fate && shift ? (
          <div className="flex max-w-[44ch] flex-col items-start gap-3 text-base">
            <h2 className="text-2xl lg:text-3xl">
              {mine ? "The shift is yours." : null}
              {!mine && fate === "confirmed" ? `${shift.caregiver} answered first and has the shift.` : null}
              {fate === "escalated" ? "Nobody took it in time, so the owner was told." : null}
            </h2>
            {mine && toFamily ? (
              <p className="text-muted">
                The family was told: <span className="text-foreground">“{String(toFamily.data.body)}”</span>
              </p>
            ) : null}
            {fate === "escalated" ? <p className="text-muted">{shift.escalation_reason}</p> : null}
            <Link href="/sandbox" className="flex min-h-11 items-center font-semibold text-accent-text hover:underline">
              See every step
            </Link>
          </div>
        ) : null}
        {live && steps.length ? (
          <div className="flex max-w-[44ch] flex-col gap-2">
            <h3 className="text-base">Meanwhile, at the agency</h3>
            <Steps events={steps.slice(fate ? -3 : -5)} live plain />
          </div>
        ) : (
          <div className="mx-auto flex max-w-[36ch] flex-col gap-3 text-center text-base text-muted lg:mx-0 lg:text-left">
            <h2 className="text-2xl text-foreground">A caregiver’s phone</h2>
            <p className="text-pretty">
              A caregiver is booked for the next shift. Cancel for them, then answer as the person Kinshift asks to step
              in.
            </p>
            <p className="text-pretty">
              Everyone here is invented. An hour passes in a minute.
              <HowItIsRead reader={reading?.reader} />
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
