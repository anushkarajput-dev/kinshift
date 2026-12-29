"use client";

import type { RuleBook } from "@/lib/api";
import { groupsOf, markOf, type Drafts } from "@/lib/rules";
import { Button } from "./Button";
import { Group, Panel, Rows } from "./Panel";
import { SelectRow } from "./SelectRow";

type Props = {
  /** null while the first answer is on its way. */
  book: RuleBook | null;
  drafts: Drafts;
  /** The rule in the middle column. On a phone none is: it is in a sheet. */
  open: string | null;
  onPick: (name: string) => void;
  problem: string | null;
  onRetry: () => void;
};

/** Every rule and how it reads now, in the API's words. */
export function RuleList({ book, drafts, open, onPick, problem, onRetry }: Props) {
  return (
    <Panel size="large" title="Rules">
      {problem ? (
        <Group className={`flex flex-col items-start gap-3 p-4 ${book ? "mb-3" : ""}`}>
          <p role="alert" className="text-danger">
            {problem}
          </p>
          <Button onClick={onRetry}>Try again</Button>
        </Group>
      ) : null}
      {!book && !problem ? <Rows count={9} /> : null}
      {book ? (
        <div className="flex flex-col gap-6">
          {groupsOf(book.rules).map(([title, rules]) => (
            <section key={title} className="flex flex-col gap-2">
              <h3 className="px-1 text-muted">{title}</h3>
              <ul data-glide="" className="relative isolate divide-y divide-border overflow-hidden rounded-panel bg-surface">
                {rules.map((rule) => {
                  const on = rule.name === open;
                  const soft = on ? "" : "text-muted";
                  const mark = markOf(rule, drafts[rule.name]);
                  return (
                    <SelectRow key={rule.name} id={rule.name} on={on} onPick={() => onPick(rule.name)}>
                      <span className="min-w-0 truncate text-base font-semibold">{rule.title}</span>
                      {mark ? <span className={`self-center ${soft}`}>{mark}</span> : null}
                      <span className={`col-span-2 min-w-0 truncate tabular-nums ${soft}`}>{rule.shown}</span>
                    </SelectRow>
                  );
                })}
              </ul>
            </section>
          ))}
        </div>
      ) : null}
    </Panel>
  );
}
