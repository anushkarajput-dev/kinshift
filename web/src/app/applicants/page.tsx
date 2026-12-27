"use client";

import { startTransition, useEffect, useRef, useState } from "react";
import { ApplicationList } from "@/components/ApplicationList";
import { ApplicationView } from "@/components/ApplicationView";
import { Button } from "@/components/Button";
import { Chat } from "@/components/Chat";
import { NoSandbox } from "@/components/NoSandbox";
import { OwnerChat } from "@/components/OwnerChat";
import { NoDetail, OwnerScreen } from "@/components/OwnerScreen";
import { ApiError, api, type Application, type ApplicationInFull } from "@/lib/api";
import { linedUp } from "@/lib/applications";
import { useAgencyClock } from "@/lib/useClock";
import { useSandbox } from "@/lib/useSandbox";
import { useReloadOn, useTimeline } from "@/lib/useTimeline";

/** The recruiter's applicants (specs 008 and 009): who wants to work here,
 *  what they said, and what the owner decided. The page decides nothing and
 *  weighs nothing: lists are grouped by stage and keep the API's order.
 *
 *  In a sandbox the visitor is the owner, and may also write as an applicant.
 *  Then the right column is that applicant's own chat, so the middle fills in
 *  while they are being interviewed. */
export default function Applicants() {
  const { stage, live, me, people, reloadPeople, problem: startProblem, start } = useSandbox();
  const { events, expired } = useTimeline(live);
  const now = useAgencyClock(me);

  const [all, setAll] = useState<Application[] | null>(null);
  const [listProblem, setListProblem] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [found, setFound] = useState<ApplicationInFull | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [chatWith, setChatWith] = useState("");
  /** The visitor writes as the applicant in the chat, and not as the owner. */
  const [writing, setWriting] = useState(false);
  const [adding, setAdding] = useState(false);
  const [notAdded, setNotAdded] = useState<string | null>(null);
  // Bumped after each thing the owner does, so the lists do not wait for the
  // timeline to say so.
  const [nudge, setNudge] = useState(0);
  const composer = useRef<HTMLInputElement>(null);
  const showing = useRef<string | null>(null);
  const stages = useRef(new Map<string, string>());
  /** Somebody just added, whose application opens with their first message. */
  const awaited = useRef<string | null>(null);

  const signal = events.filter((event) => /^(application|owner)\./.test(event.type)).length;
  const chatSignal = events.filter((event) => /^(message|owner)\./.test(event.type)).length;
  useReloadOn(events.filter((event) => event.type === "application.opened").length, reloadPeople, live);

  function open(next: Application) {
    if (showing.current !== next.id) setFound(null); // the one already open stays open
    showing.current = next.id;
    setPicked(next.id);
    setProblem(null);
    setChatWith(next.person.id);
  }

  function pick(next: Application) {
    awaited.current = null;
    setWriting(false); // picked from the list: read as the owner again
    open(next);
  }

  const loadList = () =>
    api.applications().then(
      (list) => {
        // One that changes stage travels to its new list, which takes a
        // transition. Anything else is shown at once.
        const moved = list.some((one) => stages.current.has(one.id) && stages.current.get(one.id) !== one.stage);
        if (moved) startTransition(() => setAll(list));
        else setAll(list);
        stages.current = new Map(list.map((one) => [one.id, one.stage]));
        setListProblem(null);
        const arrived = list.find((one) => one.person.id === awaited.current);
        if (arrived) {
          awaited.current = null;
          open(arrived);
        } else if (showing.current === null && awaited.current === null && list.length) {
          open(list.find((one) => one.stage === "ready") ?? list[0]);
        }
      },
      (error: ApiError) => setListProblem(error.message),
    );
  useReloadOn(`${signal}:${nudge}`, loadList, live);

  const loadOne = () => {
    const id = picked;
    if (!id) return;
    api.oneApplication(id).then(
      (full) => {
        if (showing.current === id) setFound(full); // an answer for one since left is dropped
      },
      (error: ApiError) => {
        if (showing.current === id) setProblem(error.message);
      },
    );
  };
  useReloadOn(`${picked}:${signal}:${nudge}`, loadOne, live && picked !== null);

  // The visitor pressed a button to write: the cursor is in the field, and on
  // a phone, where the chat is further down, the field is in view.
  useEffect(() => {
    if (writing) composer.current?.focus();
  }, [writing, chatWith]);

  async function act(action: string) {
    if (!found) return;
    setBusy(action);
    setProblem(null);
    try {
      await api.decide(found.id, action);
    } catch (error) {
      const refused = error as ApiError;
      setProblem(refused.status === 409 ? `${refused.message} The application has been reloaded.` : refused.message);
    } finally {
      setBusy(null);
      setNudge((n) => n + 1);
    }
  }

  async function newApplicant() {
    setAdding(true);
    setNotAdded(null);
    try {
      const { id } = await api.newApplicant();
      await reloadPeople();
      awaited.current = id;
      showing.current = null;
      setPicked(null);
      setFound(null);
      setProblem(null);
      setChatWith(id);
      setWriting(true);
    } catch (error) {
      setNotAdded((error as ApiError).message);
    } finally {
      setAdding(false);
    }
  }

  if (!live || expired) return <NoSandbox stage={stage} expired={expired} problem={startProblem} onStart={start} />;

  const applicants = people?.filter((person) => person.role === "applicant") ?? null;
  const applicant = applicants?.find((person) => person.id === chatWith) ?? null;
  const { waiting, over } = linedUp(all ?? []);
  const ready = waiting.find((group) => group.stage === "ready");
  // The filled button starts something. Shortlisting and closing never are:
  // the page recommends neither (DESIGN.md).
  const addButton = (
    <div className="flex flex-col items-start gap-2">
      <Button kind={found || writing ? "secondary" : "primary"} onClick={newApplicant} busy={adding && "Adding…"}>
        Write as a new applicant
      </Button>
      {notAdded ? (
        <p role="alert" className="text-danger">
          {notAdded}
        </p>
      ) : null}
    </div>
  );
  const list = { selected: picked, onPick: pick };

  return (
    <OwnerScreen
      on="applicants"
      me={me}
      now={now}
      name={`Applicants: ${me?.agency ?? ""}`}
      waiting={
        <>
          <ApplicationList
            {...list}
            title={ready?.title ?? "Ready for you"}
            size="large"
            applications={all && (ready?.applications ?? [])}
            problem={listProblem}
            onRetry={() => setNudge((n) => n + 1)}
            empty={
              <p className="text-base text-muted">
                {all?.length
                  ? "Nobody is waiting for you. An applicant moves here when their interview is finished."
                  : "No applicants yet. Write as one, and Kinshift interviews you: five questions about the work, then two about what you would do."}
              </p>
            }
          />
          {all ? addButton : null}
          {/* Every list is above the person it opens, on a phone too. */}
          {[...waiting, ...over].filter((group) => group !== ready).map((group) => (
            <ApplicationList key={group.stage} {...list} title={group.title} applications={group.applications} />
          ))}
        </>
      }
      over={
        <p className="mt-auto px-1 text-xs text-muted">
          Everyone here is invented, and so are the questions and the checklist. In a sandbox you are the owner, so there is
          no <span className="whitespace-nowrap">sign-in</span>.
        </p>
      }
      detailName="Applicant"
      detail={
        picked !== null && found ? (
          <ApplicationView key={found.id} found={found} busy={busy} problem={problem} onAct={act} />
        ) : (
          <NoDetail picked={picked !== null} problem={problem}>
            {writing && applicant
              ? `${applicant.name} has not written yet. Write as them in the chat, and their answers appear here one by one.`
              : "Pick an applicant from the list to see what they said."}
          </NoDetail>
        )
      }
      chat={
        writing ? (
          <Chat
            people={applicants}
            personId={chatWith}
            onPick={(id) => {
              const theirs = all?.find((one) => one.person.id === id);
              if (theirs) open(theirs);
              else setChatWith(id);
            }}
            signal={chatSignal}
            notice={me?.applicant_notice}
            reader={me?.reader}
            field={composer}
          >
            <Button onClick={() => setWriting(false)}>Read as the owner</Button>
          </Chat>
        ) : (
          <OwnerChat
            people={people}
            personId={chatWith}
            onPick={setChatWith}
            signal={`${chatSignal}:${nudge}`}
            onChanged={() => setNudge((n) => n + 1)}
            composer={composer}
          >
            {applicant ? <Button onClick={() => setWriting(true)}>Write as {applicant.name}</Button> : null}
          </OwnerChat>
        )
      }
    />
  );
}
