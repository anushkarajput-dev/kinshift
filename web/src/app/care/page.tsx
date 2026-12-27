"use client";

import { useRef, useState } from "react";
import { Button } from "@/components/Button";
import { NoSandbox } from "@/components/NoSandbox";
import { NoDetail, OwnerScreen } from "@/components/OwnerScreen";
import { ReportList } from "@/components/ReportList";
import { ReportView } from "@/components/ReportView";
import { WeeklyList } from "@/components/WeeklyList";
import { ApiError, api, type Report, type ReportInFull, type Weekly } from "@/lib/api";
import { useAgencyClock } from "@/lib/useClock";
import { useSandbox } from "@/lib/useSandbox";
import { useReloadOn, useTimeline } from "@/lib/useTimeline";

/** The care coordinator's record (specs 010 and 011): what each caregiver said
 *  after a visit, what the family was told, and the question each family is
 *  asked once a week. It is the record behind the console's cases and not a
 *  second inbox: nothing is settled here, and a problem links to its case. */
export default function Care() {
  const { stage, live, me, problem: startProblem, start } = useSandbox();
  const { events, expired } = useTimeline(live);
  const now = useAgencyClock(me);

  const [reports, setReports] = useState<Report[] | null>(null);
  const [weeks, setWeeks] = useState<Weekly[] | null>(null);
  const [listProblem, setListProblem] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [found, setFound] = useState<ReportInFull | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<"problem" | "weekly" | null>(null);
  /** The caregiver whose visit was added and has not been reported on yet. */
  const [ending, setEnding] = useState<string | null>(null);
  const [refused, setRefused] = useState<{ what: "problem" | "weekly"; why: string } | null>(null);
  const [nudge, setNudge] = useState(0);
  const showing = useRef<string | null>(null);
  const awaited = useRef<string | null>(null);

  const signal = events.filter((event) => /^(report|care|case|owner|demo)\./.test(event.type)).length;

  function pick(next: Report) {
    if (showing.current !== next.id) setFound(null); // the one already open stays open
    showing.current = next.id;
    setPicked(next.id);
    setProblem(null);
  }

  const loadLists = () =>
    Promise.all([api.reports(), api.weeklyQuestions()]).then(
      ([all, asked]) => {
        setReports(all);
        setWeeks(asked);
        setListProblem(null);
        // The visit the visitor asked for opens by itself when its report does.
        const theirs = all.find((one) => one.shift.id === awaited.current);
        if (theirs) {
          awaited.current = null;
          setEnding(null);
          pick(theirs);
        } else if (showing.current === null && all.length) pick(all[0]);
      },
      (error: ApiError) => setListProblem(error.message),
    );
  useReloadOn(`${signal}:${nudge}`, loadLists, live);

  const loadOne = () => {
    const id = picked;
    if (!id) return;
    api.oneReport(id).then(
      (full) => {
        if (showing.current === id) setFound(full); // an answer for one since left is dropped
      },
      (error: ApiError) => {
        if (showing.current === id) setProblem(error.message);
      },
    );
  };
  useReloadOn(`${picked}:${signal}:${nudge}`, loadOne, live && picked !== null);

  async function demo(what: "problem" | "weekly") {
    setBusy(what);
    setRefused(null);
    try {
      if (what === "weekly") await api.demoWeeklyQuestion();
      else {
        const visit = await api.demoCareProblem();
        awaited.current = visit.shift_id;
        setEnding(visit.caregiver);
      }
    } catch (error) {
      setRefused({ what, why: (error as ApiError).message });
    } finally {
      setBusy(null);
      setNudge((n) => n + 1);
    }
  }

  if (!live || expired) return <NoSandbox stage={stage} expired={expired} problem={startProblem} onStart={start} />;

  const under = (what: "problem" | "weekly") =>
    refused?.what === what ? (
      <p role="alert" className="text-danger">
        {refused.why}
      </p>
    ) : null;

  return (
    <OwnerScreen
      on="care"
      me={me}
      now={now}
      name={`Care: ${me?.agency ?? ""}`}
      waiting={
        <>
          <ReportList
            reports={reports}
            selected={picked}
            onPick={pick}
            problem={listProblem}
            onRetry={() => setNudge((n) => n + 1)}
            empty={
              <p className="text-base text-muted">
                No visit has been reported on yet. When a visit ends, Kinshift asks its caregiver how it went, and the
                answers appear here.
              </p>
            }
          />
          {reports ? (
            <div className="flex flex-col items-start gap-2">
              <Button kind={found ? "secondary" : "primary"} onClick={() => demo("problem")} busy={busy === "problem" && "Adding…"} disabled={busy !== null}>
                A caregiver reports a problem
              </Button>
              {ending ? (
                <p role="status" className="text-muted">
                  {ending}’s visit is about to end. Their report opens here when it does.
                </p>
              ) : null}
              {under("problem")}
            </div>
          ) : null}
        </>
      }
      over={
        <p className="mt-auto px-1 text-xs text-muted">
          Everyone here is invented. In a sandbox you are the owner, so there is no <span className="whitespace-nowrap">sign-in</span>.
        </p>
      }
      detailName="Visit"
      detail={
        picked !== null && found ? (
          <ReportView key={found.id} found={found} />
        ) : (
          <NoDetail picked={picked !== null} problem={problem}>
            Pick a visit from the list to see what its caregiver said and what the family was told.
          </NoDetail>
        )
      }
      chat={
        <div className="relative flex min-h-0 flex-col gap-6 px-4 py-6 sm:px-6 lg:overflow-y-auto lg:overscroll-contain lg:pt-8 lg:pb-4">
          <WeeklyList
            weeks={weeks}
            problem={listProblem}
            empty={<p>No family has been asked yet. Once a week, each client’s family is asked how the care has been.</p>}
          />
          {weeks ? (
            <div className="flex flex-col items-start gap-2">
              <Button onClick={() => demo("weekly")} busy={busy === "weekly" && "Asking…"} disabled={busy !== null}>
                Ask a family now
              </Button>
              {under("weekly")}
            </div>
          ) : null}
        </div>
      }
    />
  );
}
