"use client";

import type { ReactNode } from "react";
import type { Application } from "@/lib/api";
import { lineOf, whenListed } from "@/lib/applications";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { Group, Panel, Rows } from "./Panel";
import { SelectRow } from "./SelectRow";

type Props = {
  title: string;
  size?: "large" | "small";
  /** null while the first answer is on its way. */
  applications: Application[] | null;
  selected: string | null;
  onPick: (found: Application) => void;
  problem?: string | null;
  onRetry?: () => void;
  /** Shown when the list is empty: why, and what fills it. */
  empty?: ReactNode;
};

/** Applicants in one stage, newest first. The heading is the stage, so a row
 *  does not repeat it. A row never says how an application was marked. */
export function ApplicationList({ title, size, applications, selected, onPick, problem = null, onRetry, empty }: Props) {
  const live = useSettled(applications !== null, 900);
  const many = (applications?.length ?? 0) > 1;
  return (
    <Panel size={size} title={title} aside={many ? `${applications?.length}, newest first` : null}>
      {problem ? (
        <Group className={`flex flex-col items-start gap-3 p-4 ${applications?.length ? "mb-3" : ""}`}>
          <p role="alert" className="text-danger">
            {problem}
          </p>
          {onRetry ? <Button onClick={onRetry}>Try again</Button> : null}
        </Group>
      ) : null}
      {!applications && !problem ? <Rows count={3} /> : null}
      {applications?.length === 0 ? <div className="flex flex-col items-start gap-4 px-1">{empty}</div> : null}
      {applications?.length ? (
        <ul data-glide="" data-live={live} className="arrivals relative isolate divide-y divide-border overflow-hidden rounded-panel bg-surface">
          {applications.map((found) => {
            const on = found.id === selected;
            const soft = on ? "" : "text-muted";
            return (
              <SelectRow key={found.id} id={found.id} on={on} onPick={() => onPick(found)}>
                <span className="min-w-0 truncate text-base font-semibold">{found.person.name}</span>
                <span className={`self-center text-right tabular-nums ${soft}`}>{whenListed(found)}</span>
                <span className={`col-span-2 min-w-0 truncate ${soft}`}>{lineOf(found)}</span>
              </SelectRow>
            );
          })}
        </ul>
      ) : null}
    </Panel>
  );
}
