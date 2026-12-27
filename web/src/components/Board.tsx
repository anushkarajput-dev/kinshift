"use client";

import { useEffect, useRef } from "react";
import type { Shift } from "@/lib/api";
import { dayOf, timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Group, Panel, Rows } from "./Panel";
import { StatusLabel } from "./StatusLabel";

type Props = {
  shifts: Shift[] | null;
  problem: string | null;
  /** The shift in the middle of the screen: kept in view here as well. */
  showing: string | null;
  className?: string;
};

/** The agency's shifts, in groups by when they start: most of them start
 *  together, so the time is said once and not on every row. */
export function Board({ shifts, problem, showing, className = "" }: Props) {
  const live = useSettled(shifts !== null, 900);
  const starts = [...new Set(shifts?.map((shift) => shift.starts_at))];
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = showing ? list.current?.querySelector<HTMLElement>(`[data-shift="${showing}"]`) : null;
    // The panel's own box only, never the page (CLAUDE.md, "Web app").
    const box = list.current?.parentElement;
    if (!row || !box || box.scrollHeight <= box.clientHeight) return;
    const top = row.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop;
    box.scrollTo({ top: top - box.clientHeight / 2, behavior: "smooth" });
  }, [showing]);

  return (
    <Panel className={className} size="large" title="Shifts" aside={shifts ? `${shifts.length} under way or coming up` : null}>
      {problem ? <p className="px-1 pb-4 text-danger">{problem}</p> : null}
      {!shifts && !problem ? <Rows count={8} /> : null}
      {shifts?.length === 0 ? (
        <Group>
          <p className="p-4 text-muted">No shifts in the next day. A new sandbox always starts with some.</p>
        </Group>
      ) : null}
      <div ref={list} className="flex flex-col gap-6" data-live={live}>
        {starts.map((at) => (
          <div key={at}>
            <h3 className="px-1 pb-2 text-sm text-muted tabular-nums">
              {dayOf(at)} {timeOf(at)}
            </h3>
            {/* Rows follow the list's own width, not the window's: on a laptop, beside
                two other columns, the board is narrower than it is on a tablet. */}
            <ul className="@container divide-y divide-border overflow-hidden rounded-panel bg-surface">
              {shifts?.filter((shift) => shift.starts_at === at).map((shift) => (
                <li
                  key={shift.id}
                  data-shift={shift.id}
                  className="relative isolate grid min-h-14 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 px-4 py-2"
                >
                  <span key={`${shift.status}:${shift.caregiver}:${shift.open_offers}`} className="flash" />
                  <span className="min-w-0">
                    <span className="block truncate text-base font-semibold">{shift.client}</span>
                    <span className="block truncate text-muted">{shift.caregiver ?? "Nobody yet"}</span>
                  </span>
                  <span className="flex flex-col items-end overflow-hidden text-right">
                    <StatusLabel shift={shift} />
                    {shift.open_offers > 0 ? <span className="text-muted">{shift.open_offers} asked</span> : null}
                  </span>
                  {shift.escalation_reason ? <span className="col-span-2 text-muted">{shift.escalation_reason}</span> : null}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Panel>
  );
}
