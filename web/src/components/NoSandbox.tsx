import Link from "next/link";
import { api } from "@/lib/api";
import type { Stage } from "@/lib/useSandbox";
import { Button } from "./Button";
import { Wordmark } from "./Logo";
import { Pair } from "./Pair";

/** What a sandbox screen shows when there is no sandbox to show: none yet, or
 *  one that has ended. Either way the one thing to do is start a new one. */
export function NoSandbox({ stage, expired, problem, onStart }: { stage: Stage; expired: boolean; problem: string | null; onStart: () => void }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-landing flex-col px-4 sm:px-6 lg:px-8">
      <header className="flex h-14 items-center">
        <Link href="/" className="flex h-11 items-center rounded-control">
          <Wordmark />
        </Link>
      </header>
      <main className="mx-auto flex max-w-[44ch] flex-1 flex-col items-center justify-center gap-6 pb-32 text-center text-lg">
        {stage === "checking" ? (
          <p className="text-muted">Looking for your sandbox…</p>
        ) : (
          <>
            <Pair state={stage === "starting" ? "looking" : "open"} className="w-48 lg:w-72" />
            <h1 className="title text-4xl lg:text-5xl">{expired ? "This sandbox has ended" : "You have no sandbox yet"}</h1>
            <p className="text-muted">
              A sandbox is a made-up agency of your own, with invented caregivers, families and shifts. It
              lasts two hours, and an hour passes in a minute.
            </p>
            <div>
              <Button
                kind="primary"
                size="large"
                onClick={expired ? () => api.startSandbox().finally(() => window.location.reload()) : onStart}
                busy={stage === "starting" && "Starting…"}
              >
                Start a new sandbox
              </Button>
            </div>
            {problem ? (
              <p role="alert" className="text-base text-danger">
                {problem}
              </p>
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
