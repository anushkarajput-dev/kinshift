"use client";

import type { Rule, RuleChange } from "@/lib/api";
import { dayOf, timeOf } from "@/lib/timeline";
import { useSettled } from "@/lib/useSettled";
import { Group, Panel, Rows } from "./Panel";

type Props = { changes: RuleChange[] | null; rules: Rule[]; problem: string | null };

/** Every change of the rules, newest first: what each one was and what it
 *  became, in the API's words. */
export function ChangeList({ changes, rules, problem }: Props) {
  const live = useSettled(changes !== null, 900);
  const titleOf = (name: string) => rules.find((rule) => rule.name === name)?.title ?? name;
  // Rules changed together are told about in the order they are listed in.
  const place = (name: string) => rules.findIndex((rule) => rule.name === name);
  const inOrder = ({ changes }: RuleChange) => Object.entries(changes).sort(([one], [other]) => place(one) - place(other));
  return (
    <Panel title="Changes">
      {!changes && !problem ? <Rows count={2} /> : null}
      {!changes && problem ? <p className="px-1 text-muted">This list was not loaded.</p> : null}
      {changes?.length === 0 ? (
        <p className="px-1 text-muted">No rule has been changed yet. Each change is kept here with what it was before.</p>
      ) : null}
      {changes?.length ? (
        <Group>
          <ul data-live={live} className="arrivals divide-y divide-border">
            {changes.map((change) => (
              <li key={change.version}>
                <div className="relative isolate flex flex-col gap-1 px-4 py-3">
                  <span className="flash" />
                  <p className="text-muted tabular-nums">
                    {dayOf(change.at)} {timeOf(change.at)}
                  </p>
                  <dl className="flex flex-col gap-3">
                    {inOrder(change).map(([name, { was, now }]) => (
                      <div key={name}>
                        <dt className="text-base font-semibold">{titleOf(name)}</dt>
                        <dd className="text-muted">{`Was: ${was}`}</dd>
                        <dd>{`Now: ${now}`}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              </li>
            ))}
          </ul>
        </Group>
      ) : null}
    </Panel>
  );
}
