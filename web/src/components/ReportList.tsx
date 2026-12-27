"use client";

import type { ReactNode } from "react";
import type { Report } from "@/lib/api";
import { reportStateOf } from "@/lib/care";
import { dateOf, timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { Group, Panel, Rows } from "./Panel";
import { SelectRow } from "./SelectRow";
import { ToneLabel } from "./StatusLabel";

type Props = {
  /** null while the first answer is on its way. */
  reports: Report[] | null;
  selected: string | null;
  onPick: (found: Report) => void;
  problem: string | null;
  onRetry?: () => void;
  empty: ReactNode;
};

/** The visits that were reported on, newest first. One passed to the owner
 *  looks like any other: what waits for the owner is the console's to say. */
export function ReportList({ reports, selected, onPick, problem, onRetry, empty }: Props) {
  const live = useSettled(reports !== null, 900);
  return (
    <Panel size="large" title="Visits" aside={reports && reports.length > 1 ? `${reports.length}, newest first` : null}>
      {problem ? (
        <Group className={`flex flex-col items-start gap-3 p-4 ${reports?.length ? "mb-3" : ""}`}>
          <p role="alert" className="text-danger">
            {problem}
          </p>
          {onRetry ? <Button onClick={onRetry}>Try again</Button> : null}
        </Group>
      ) : null}
      {!reports && !problem ? <Rows count={3} /> : null}
      {reports?.length === 0 ? <div className="flex flex-col items-start gap-4 px-1">{empty}</div> : null}
      {reports?.length ? (
        <ul data-glide="" data-live={live} className="arrivals relative isolate divide-y divide-border overflow-hidden rounded-panel bg-surface">
          {reports.map((found) => {
            const on = found.id === selected;
            const soft = on ? "" : "text-muted";
            const { shift } = found;
            return (
              <SelectRow key={found.id} id={found.id} on={on} onPick={() => onPick(found)}>
                <ToneLabel label={reportStateOf(found)} tone="neutral" plain={on} />
                <span className={`text-right tabular-nums ${soft}`}>{dateOf(shift.starts_at)}</span>
                <span className="col-span-2 min-w-0 truncate text-base font-semibold">{shift.client}</span>
                <span className={`col-span-2 tabular-nums wrap-anywhere ${soft}`}>
                  with {found.caregiver.name}, {timeOf(shift.starts_at)} to {timeOf(shift.ends_at)}
                </span>
              </SelectRow>
            );
          })}
        </ul>
      ) : null}
    </Panel>
  );
}
