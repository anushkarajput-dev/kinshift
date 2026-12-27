"use client";

import { useState } from "react";
import type { TimelineEvent } from "@/lib/api";
import { describe, isDelivery, timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { Group, Panel } from "./Panel";

const FIRST = 8;

/** Every step the system took, newest first, each with its reason. */
export function Timeline({ events, className = "" }: { events: TimelineEvent[]; className?: string }) {
  const [all, setAll] = useState(false);
  const delivery = events.filter(isDelivery).length;
  const shown = all ? events : events.filter((event) => !isDelivery(event));
  return (
    <Panel
      className={className}
      title="Every step"
      aside={
        delivery ? (
          <label className="flex min-h-6 items-center gap-2">
            <input type="checkbox" checked={all} onChange={(event) => setAll(event.target.checked)} />
            Show {delivery} delivery {delivery === 1 ? "step" : "steps"}
          </label>
        ) : (
          "Newest first"
        )
      }
    >
      {events.length === 0 ? (
        <Group>
          <p className="p-4 text-muted">
            Nothing has happened yet. Press “A caregiver cancels” and each step appears here with its reason.
          </p>
        </Group>
      ) : (
        <ShortSteps events={shown} live />
      )}
    </Panel>
  );
}

type StepsProps = {
  events: TimelineEvent[];
  /** Announce new ones to a screen reader. */
  live?: boolean;
  /** On the page itself, not in a white block. */
  plain?: boolean;
};

/** Steps that take turns with other things on the page. On a phone the page
 *  itself scrolls, so the list starts short there and opens on request. */
export function ShortSteps(props: StepsProps) {
  const [whole, setWhole] = useState(false);
  return (
    <div className={whole ? "" : "steps-short"}>
      <Steps {...props} />
      {!whole && props.events.length > FIRST ? (
        <Button className="mt-3 lg:hidden" onClick={() => setWhole(true)}>
          Show all {props.events.length} steps
        </Button>
      ) : null}
    </div>
  );
}

/** Steps, newest first: when, what, who it is about, why, and what was said. */
export function Steps({ events, live = false, plain = false }: StepsProps) {
  const settled = useSettled(events.length > 0, 900);
  return (
    <ol
      aria-live={live ? "polite" : undefined}
      data-live={plain ? "" : settled}
      className={`arrivals divide-y divide-border text-sm ${plain ? "" : "overflow-hidden rounded-panel bg-surface"}`}
    >
      {[...events].reverse().map((event) => {
        const line = describe(event);
        return (
          <li key={event.id}>
            <div className={`relative isolate grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-3 py-3 ${plain ? "" : "px-4"}`}>
              {plain ? null : <span className="flash" />}
              <span className="text-muted tabular-nums">{timeOf(event.at)}</span>
              <div className="min-w-0">
                <p>
                  <span className="font-semibold">{line.title}</span>{" "}
                  {line.who ? <span className="inline-block text-muted">{line.who}</span> : null}
                </p>
                {line.reason ? <p className="text-muted">{line.reason}</p> : null}
                {line.quote ? <p className="wrap-anywhere">“{line.quote}”</p> : null}
                {line.unsent ? (
                  <p className="mt-1 wrap-anywhere text-muted">
                    <span className="font-semibold">Not sent:</span> “{line.unsent}”
                  </p>
                ) : null}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
