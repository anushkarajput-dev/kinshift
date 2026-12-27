import { Fragment, type ReactNode } from "react";
import { Group } from "./Panel";

export type Fact = {
  label: string;
  value: ReactNode;
  /** Said more quietly: something not known yet. */
  missing?: boolean;
  /** What to watch for a change. A fact that has just been learned is lit
   *  once. Left out for one that always changes, such as "3 min ago". */
  watch?: string | null;
};

/** What is known about one thing, as the rows of a phone's settings: the name
 *  of the fact on the left, the fact on the right. */
export function Facts({ facts }: { facts: Fact[] }) {
  return (
    <Group>
      <dl className="divide-y divide-border">
        {facts.map(({ label, value, missing, watch }) => (
          <div key={label} className="relative isolate grid min-h-11 grid-cols-[6rem_minmax(0,1fr)] items-center gap-x-4 px-4 py-2">
            <dt className="text-muted">{label}</dt>
            <dd className={`text-right text-pretty wrap-anywhere tabular-nums ${missing ? "text-muted" : ""}`}>
              {watch !== undefined ? <Fragment key={watch}><span className="flash" /></Fragment> : null}
              {value}
            </dd>
          </div>
        ))}
      </dl>
    </Group>
  );
}
