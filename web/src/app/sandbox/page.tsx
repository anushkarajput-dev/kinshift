"use client";

import { useState } from "react";
import { Board } from "@/components/Board";
import { Button } from "@/components/Button";
import { Chat } from "@/components/Chat";
import { NoSandbox } from "@/components/NoSandbox";
import { HowItIsRead } from "@/components/ReadingNote";
import { SandboxFrame } from "@/components/SandboxFrame";
import { StoryView } from "@/components/StoryView";
import { Timeline } from "@/components/Timeline";
import { ApiError, api, type Shift } from "@/lib/api";
import { named, storyOf } from "@/lib/story";
import { useAgencyClock } from "@/lib/useClock";
import { useSandbox } from "@/lib/useSandbox";
import { useReloadOn, useTimeline } from "@/lib/useTimeline";

export default function Sandbox() {
  const { stage, live, me, people, reloadPeople, problem: startProblem, start } = useSandbox();
  const [shifts, setShifts] = useState<Shift[] | null>(null);
  const [boardProblem, setBoardProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<"cancel" | "noShow" | null>(null);
  const [demoProblem, setDemoProblem] = useState<string | null>(null);
  const [writeAs, setWriteAs] = useState("");
  const { events, expired } = useTimeline(live);
  const now = useAgencyClock(me);

  const boardSignal = events.filter((e) => /^(shift|offer|demo)\./.test(e.type)).length;
  useReloadOn(
    boardSignal,
    () =>
      api.shifts().then(
        (found) => {
          setShifts(found);
          setBoardProblem(null);
        },
        (error: ApiError) => setBoardProblem(`${error.message} The board will try again at the next step.`),
      ),
    live,
  );
  const chatSignal = events.filter((e) => e.type.startsWith("message.")).length;
  // A simulated family, started from the enquiries screen, is new to the list.
  useReloadOn(events.filter((e) => e.type === "demo.family_writes").length, reloadPeople, live);

  async function demo(which: "cancel" | "noShow") {
    setBusy(which);
    setDemoProblem(null);
    try {
      await api[which]();
    } catch (error) {
      setDemoProblem((error as ApiError).message);
    } finally {
      setBusy(null);
    }
  }

  if (!live || expired) return <NoSandbox stage={stage} expired={expired} problem={startProblem} onStart={start} />;

  const story = storyOf(events, shifts, people);

  return (
    <SandboxFrame
      me={me}
      now={now}
      shifts={shifts}
      story={story}
      middle={
        <StoryView story={story} agency={me?.agency ?? null} shifts={shifts?.length ?? null}>
          <Button kind="primary" onClick={() => demo("cancel")} busy={busy === "cancel" && "Cancelling…"} disabled={busy !== null}>
            A caregiver cancels
          </Button>
          <Button onClick={() => demo("noShow")} busy={busy === "noShow" && "Waiting…"} disabled={busy !== null}>
            A caregiver does not turn up
          </Button>
          {demoProblem ? (
            <p role="alert" className="w-full text-danger">
              {demoProblem}
            </p>
          ) : null}
        </StoryView>
      }
      steps={<Timeline events={named(events, people)} className="order-3 px-4 pt-8 sm:px-6 lg:px-0" />}
      chat={
        <Chat
          people={people}
          personId={writeAs}
          onPick={setWriteAs}
          signal={chatSignal}
          onAdded={reloadPeople}
          notice={me?.applicant_notice}
          reader={me?.reader}
        />
      }
      board={
        <>
          <Board shifts={shifts} problem={boardProblem} showing={story?.shift.id ?? null} className="lg:flex-1" />
          <p className="px-1 py-4 text-xs text-muted">
            Everyone here is invented, and so are the prices.
            <HowItIsRead reader={me?.reader} />
          </p>
        </>
      }
    />
  );
}
