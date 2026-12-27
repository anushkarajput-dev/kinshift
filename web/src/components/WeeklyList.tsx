"use client";

import type { ReactNode } from "react";
import type { Weekly } from "@/lib/api";
import { howOf } from "@/lib/care";
import { useSettled } from "@/lib/useSettled";
import { Group, Panel, Rows } from "./Panel";
import { CaseLink } from "./ReportView";
import { Wrote } from "./Wrote";

type Props = { weeks: Weekly[] | null; problem: string | null; empty?: ReactNode };

/** The question each client's family is asked once a week, newest first: how
 *  it stands in the API's words, and what the family wrote, whole. */
export function WeeklyList({ weeks, problem, empty }: Props) {
  const live = useSettled(weeks !== null, 900);
  return (
    <Panel title="Asked once a week">
      {!weeks && !problem ? <Rows count={2} /> : null}
      {!weeks && problem ? <p className="px-1 text-muted">This list was not loaded.</p> : null}
      {weeks?.length === 0 ? <div className="px-1 text-muted">{empty}</div> : null}
      {weeks?.length ? (
        <Group>
          <ul data-live={live} className="arrivals divide-y divide-border">
            {weeks.map((week) => (
              <li key={week.id}>
                <div className="flex flex-col gap-2 px-4 py-3">
                  <p>
                    <span className="block text-base font-semibold">{week.client.name}</span>
                    <span className="block text-muted">{howOf(week)}</span>
                  </p>
                  {week.said.length ? <Wrote onPage={false} by={`${week.family?.name ?? "The family"} wrote`} messages={week.said} /> : null}
                  {week.case_id ? <CaseLink id={week.case_id} /> : null}
                </div>
              </li>
            ))}
          </ul>
        </Group>
      ) : null}
    </Panel>
  );
}
