"use client";

import { startTransition, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { CaseList } from "@/components/CaseList";
import { CaseView } from "@/components/CaseView";
import { NoSandbox } from "@/components/NoSandbox";
import { OwnerChat } from "@/components/OwnerChat";
import { NoDetail, OwnerScreen } from "@/components/OwnerScreen";
import { ApiError, api, type Case, type CaseInFull } from "@/lib/api";
import { actionsOf } from "@/lib/cases";
import { useAgencyClock } from "@/lib/useClock";
import { useSandbox } from "@/lib/useSandbox";
import { useReloadOn, useTimeline } from "@/lib/useTimeline";

/** The owner's console (spec 004, 3.8). In a sandbox the visitor is the owner.
 *  The page decides nothing: it shows what the API returns, offers the actions
 *  the API lists for a case, and sends what the owner pressed. */
export default function Console() {
  const { stage, live, me, people, reloadPeople, problem: startProblem, start } = useSandbox();
  const { events, expired } = useTimeline(live);
  const now = useAgencyClock(me);

  const [open, setOpen] = useState<Case[] | null>(null);
  const [settled, setSettled] = useState<Case[] | null>(null);
  const [listProblem, setListProblem] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [found, setFound] = useState<CaseInFull | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [chatWith, setChatWith] = useState("");
  const [demo, setDemo] = useState<"idle" | "busy" | "started">("idle");
  const [demoProblem, setDemoProblem] = useState<string | null>(null);
  // Bumped after each thing the owner does, so the lists do not wait for the
  // timeline to say so.
  const [nudge, setNudge] = useState(0);
  const composer = useRef<HTMLInputElement>(null);
  const showing = useRef<string | null>(null);
  const wasOpen = useRef(new Set<string>());

  const caseSignal = events.filter((event) => /^(case|owner|shift|offer)\./.test(event.type)).length;
  const chatSignal = events.filter((event) => /^(message|owner)\./.test(event.type)).length;
  // A new family can have a case too, and the chat's list must be able to name them.
  useReloadOn(events.filter((event) => event.type === "enquiry.opened").length, reloadPeople, live);

  function pick(next: Case) {
    if (showing.current !== next.id) setFound(null); // the one already open stays open
    showing.current = next.id;
    setPicked(next.id);
    setProblem(null);
    if (next.person) setChatWith(next.person.id);
  }

  const loadLists = () =>
    Promise.all([api.cases("open"), api.cases("closed")]).then(
      ([all, done]) => {
        // The two lists are asked for separately, so a case settled in between
        // is in both. It is settled.
        const waiting = all.filter((one) => !done.some((other) => other.id === one.id));
        const show = () => {
          setOpen(waiting);
          setSettled(done);
        };
        // One that changes list travels there, which takes a transition.
        // Anything else is shown at once.
        if (done.some((one) => wasOpen.current.has(one.id))) startTransition(show);
        else show();
        wasOpen.current = new Set(waiting.map((one) => one.id));
        setListProblem(null);
        if (waiting.length) setDemo((now) => (now === "started" ? "idle" : now)); // it has arrived
        // Nothing chosen yet: open the case a link asked for (the care screen
        // makes such links), or else the newest, so the first thing to settle
        // is already on screen.
        if (showing.current === null) {
          const asked = new URLSearchParams(window.location.hash.slice(1)).get("case");
          const first = [...waiting, ...done].find((one) => one.id === asked) ?? waiting[0];
          if (first) pick(first);
        }
      },
      (error: ApiError) => setListProblem(error.message),
    );
  useReloadOn(`${caseSignal}:${nudge}`, loadLists, live);

  const loadCase = () => {
    const id = picked;
    if (!id) return;
    api.oneCase(id).then(
      (full) => {
        if (showing.current === id) setFound(full); // an answer for a case since left is dropped
      },
      (error: ApiError) => {
        if (showing.current === id) setProblem(error.message);
      },
    );
  };
  useReloadOn(`${picked}:${caseSignal}:${nudge}`, loadCase, live && picked !== null);

  async function act(action: string, body?: { caregiver_id: string }) {
    if (!found) return;
    if (action === "write") {
      // Writing happens in the chat. Open theirs and put the cursor in the box.
      if (found.chat) setChatWith(found.chat.person_id);
      window.setTimeout(() => composer.current?.focus(), 200);
      return;
    }
    setBusy(action);
    setProblem(null);
    try {
      if (action === "take-over" && found.chat) await api.takeOver(found.chat.person_id);
      else await api.act(found.id, action, body);
    } catch (error) {
      const refused = error as ApiError;
      // 409: the case changed since this screen was drawn. Say so in the
      // API's words, and show the case as it is now.
      setProblem(refused.status === 409 ? `${refused.message} The case has been reloaded.` : refused.message);
    } finally {
      setBusy(null);
      setNudge((n) => n + 1);
    }
  }

  async function hardCase() {
    setDemo("busy");
    setDemoProblem(null);
    try {
      await api.hardCase();
      setDemo("started");
    } catch (error) {
      setDemoProblem((error as ApiError).message);
      setDemo("idle");
    }
  }

  if (!live || expired) return <NoSandbox stage={stage} expired={expired} problem={startProblem} onStart={start} />;

  // One filled button per screen: the first action of the selected case. With
  // none on screen, it is the demo button.
  const caseHasAction = found !== null && actionsOf(found).length > 0;
  const demoButton = (
    <div className="flex flex-col items-start gap-2">
      <Button kind={caseHasAction ? "secondary" : "primary"} onClick={hardCase} busy={demo === "busy" && "Cancelling…"}>
        Cancel a hard-to-fill shift
      </Button>
      {demoProblem ? (
        <p role="alert" className="text-danger">
          {demoProblem}
        </p>
      ) : null}
    </div>
  );

  return (
    <OwnerScreen
      on="console"
      me={me}
      now={now}
      name={`Console: ${me?.agency ?? ""}`}
      waiting={
        <>
          <CaseList
            title="Waiting for you"
            size="large"
            cases={open}
            now={now}
            selected={picked}
            onPick={pick}
            problem={listProblem}
            onRetry={() => setNudge((n) => n + 1)}
            empty={
              <>
                <p className="text-base text-muted">
                  {demo === "started"
                    ? "A shift was cancelled and caregivers are being asked. The first case arrives in a few seconds."
                    : "Nothing is waiting. A case arrives when a shift cannot be filled, when a caregiver says yes with a condition, or when a message cannot be understood."}
                </p>
                {demo === "started" ? null : (
                  <>
                    {demoButton}
                    <p className="text-muted">
                      The first caregiver asked will say yes with a condition and the rest will say no, so both kinds of
                      case arrive here.
                    </p>
                  </>
                )}
              </>
            }
          />
          {open?.length ? demoButton : null}
        </>
      }
      over={
        <>
          <CaseList
            title="Settled"
            // Both lists load together. When that failed, the panel above says
            // so; this one must not look as if it were still loading.
            cases={settled ?? (listProblem ? [] : null)}
            now={now}
            selected={picked}
            onPick={pick}
            empty={
              <p className="text-muted">
                {settled
                  ? "Nothing settled yet. A case moves here when you act on it or it is no longer needed."
                  : "This list was not loaded."}
              </p>
            }
          />
          <p className="mt-auto px-1 text-xs text-muted">
            Everyone here is invented. In a sandbox you are the owner, so there is no sign-in.
          </p>
        </>
      }
      detailName="Case"
      detail={
        picked !== null && found ? (
          <CaseView key={found.id} found={found} now={now ?? found.opened_at} busy={busy} problem={problem} onAct={act} />
        ) : (
          <NoDetail picked={picked !== null} problem={problem}>
            Pick a case from the list to see what happened and what you can do.
          </NoDetail>
        )
      }
      chat={
        <OwnerChat
          people={people}
          personId={chatWith}
          onPick={setChatWith}
          signal={`${chatSignal}:${nudge}`}
          onChanged={() => setNudge((n) => n + 1)}
          composer={composer}
        />
      }
    />
  );
}
