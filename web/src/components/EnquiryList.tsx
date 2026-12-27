"use client";

import type { ReactNode } from "react";
import type { Enquiry } from "@/lib/api";
import { ago } from "@/lib/cases";
import { endedOf, knownOf, stageOf } from "@/lib/enquiries";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { Group, Panel, Rows } from "./Panel";
import { SelectRow } from "./SelectRow";
import { ToneLabel } from "./StatusLabel";

type Props = {
  title: string;
  size?: "large" | "small";
  /** null while the first answer is on its way. */
  enquiries: Enquiry[] | null;
  /** The agency's clock, for "how long ago". */
  now: string | null;
  selected: string | null;
  onPick: (found: Enquiry) => void;
  /** Why the list could not be loaded, in the API's words. */
  problem?: string | null;
  /** Loads the list again. With a problem, this is the "what to do". */
  onRetry?: () => void;
  /** Shown when the list is empty: why, and what fills it. */
  empty: ReactNode;
  className?: string;
};

/** Enquiries, newest first. Each row is one button: the stage (or, once
 *  closed, how it ended), how long ago, the family, and what is known. */
export function EnquiryList({ title, size, enquiries, now, selected, onPick, problem = null, onRetry, empty, className = "" }: Props) {
  const live = useSettled(enquiries !== null, 900);
  return (
    <Panel className={className} size={size} title={title} aside={enquiries?.length ? `${enquiries.length}, newest first` : null}>
      {problem ? (
        <Group className={`flex flex-col items-start gap-3 p-4 ${enquiries?.length ? "mb-3" : ""}`}>
          <p role="alert" className="text-danger">
            {problem}
          </p>
          {onRetry ? <Button onClick={onRetry}>Try again</Button> : null}
        </Group>
      ) : null}
      {!enquiries && !problem ? <Rows count={3} /> : null}
      {enquiries?.length === 0 ? <div className="flex flex-col items-start gap-4 px-1">{empty}</div> : null}
      {enquiries?.length ? (
        <ul data-glide="" data-live={live} className="arrivals relative isolate divide-y divide-border overflow-hidden rounded-panel bg-surface">
          {enquiries.map((found) => {
            const on = found.id === selected;
            const soft = on ? "" : "text-muted";
            const closed = found.stage === "closed";
            return (
              <SelectRow key={found.id} id={found.id} on={on} onPick={() => onPick(found)}>
                {/* Once closed, the ending is a fact about the past, not an alarm. */}
                {closed ? <ToneLabel label={endedOf(found)} tone="neutral" plain={on} /> : <ToneLabel {...stageOf(found)} plain={on} />}
                <span className={`text-right tabular-nums ${soft}`}>
                  {now ? ago(closed && found.closed_at ? found.closed_at : found.opened_at, now) : ""}
                </span>
                <span className="col-span-2 min-w-0 truncate text-base font-semibold">{found.person.name}</span>
                <span className={`col-span-2 wrap-anywhere ${soft}`}>{knownOf(found)}</span>
              </SelectRow>
            );
          })}
        </ul>
      ) : null}
    </Panel>
  );
}
