"use client";

import { useState } from "react";
import type { ApplicationInFull, ApplicationQuestion } from "@/lib/api";
import {
  applicationActionsOf, applicationFactsOf, applicationHintOf, askingOf, cut, situationsOf, type Decision,
} from "@/lib/applications";
import { stop } from "@/lib/cases";
import { useSettled } from "@/lib/useSettled";
import { Button } from "./Button";
import { ConfirmDialog } from "./Dialog";
import { Facts } from "./Facts";
import { Group } from "./Panel";
import { ToneLabel } from "./StatusLabel";
import { Wrote } from "./Wrote";

type Props = {
  found: ApplicationInFull;
  /** The action that is on its way, if any. */
  busy: string | null;
  /** Why the last action was refused, in the API's words. */
  problem: string | null;
  onAct: (action: string) => void;
};

/** One applicant: what they said, in their own words, and the agency's
 *  checklist beside the words it was held against.
 *
 *  The checklist is often wrong (it looks for words), so nothing here gives a
 *  mark any weight: no count, no colour, "Found" and "No words found" set in
 *  the same type, and how the marks were made said above them. Neither
 *  decision is the filled button: the page recommends neither. */
export function ApplicationView({ found, busy, problem, onAct }: Props) {
  const [asking, setAsking] = useState<Decision | null>(null);
  const live = useSettled();
  const offered = applicationActionsOf(found);
  const hint = applicationHintOf(found);
  const situations = situationsOf(found);
  const how = stop(found.checked.label) + (found.checked.caution ? ` ${found.checked.caution}` : "");
  const press = (decision: Decision) => (decision.question ? setAsking(decision) : onAct(decision.action));

  return (
    <article className="flex flex-col gap-8" data-live={live}>
      <div className="flex flex-col gap-4">
        <header className="flex flex-col gap-2">
          <span className="overflow-hidden">
            <span key={found.stage} className="roll">
              <ToneLabel label={found.stage_label} tone="neutral" />
            </span>
          </span>
          <h3 className="title text-3xl leading-tight">{found.person.name}</h3>
        </header>

        {problem ? (
          <p role="alert" className="text-danger">
            {problem}
          </p>
        ) : null}

        {offered.length ? (
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap gap-2">
              {offered.map((decision) => (
                <Button
                  key={decision.action}
                  data-action={decision.action}
                  busy={busy === decision.action && decision.doing}
                  disabled={busy !== null}
                  onClick={() => press(decision)}
                >
                  {decision.label}
                </Button>
              ))}
            </div>
            {hint ? <p className="max-w-[60ch] text-muted">{hint}</p> : null}
          </div>
        ) : null}
      </div>

      <Facts facts={applicationFactsOf(found)} />

      {situations.map((one) => (
        <Situation key={one.question} one={one} name={found.person.name} interviewing={found.stage === "interviewing"} how={how} />
      ))}

      {situations.some(marked) ? null : <p className="px-1 text-muted">{found.checked.label}</p>}

      <ConfirmDialog
        open={asking !== null}
        onOpenChange={(open) => !open && setAsking(null)}
        title={asking?.question?.title ?? ""}
        description={asking?.question?.description ?? ""}
        confirm={asking?.question?.confirm ?? ""}
        cancel={asking?.question?.cancel ?? ""}
        onConfirm={() => asking && onAct(asking.action)}
      />
    </article>
  );
}

/** Whether there are marks to show for words that were written. */
const marked = (one: ApplicationQuestion) => one.messages.length > 0 && one.checklist.some((item) => item.mark !== null);

type SituationProps = { one: ApplicationQuestion; name: string; interviewing: boolean; how: string };

/** One "what would you do if": the question, the answer whole, and under it
 *  each item of the checklist. Pressing a quote lights it in the message it
 *  came from, because a quote out of its message can mean the opposite. */
function Situation({ one, name, interviewing, how }: SituationProps) {
  const [lit, setLit] = useState<string | null>(null);
  const quote = one.checklist.find((item) => item.item === lit)?.quote ?? null;
  const none = askingOf(one, interviewing);
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-col gap-1 px-1">
        <h4 className="title text-xl">{one.label}</h4>
        <p className="max-w-[60ch] text-base text-pretty">{one.asked}</p>
      </div>
      {none && one.state === "not_answered" ? (
        <p className="px-1 text-base">
          <strong className="font-semibold">{one.said}</strong>
          {none.slice(one.said?.length)}
        </p>
      ) : none ? (
        <p className="px-1 text-base text-muted">{none}</p>
      ) : null}
      {one.messages.length ? (
        <Wrote
          by={`${name} wrote`}
          messages={one.messages.map(({ id, body }) => {
            if (quote?.message_id !== id) return body;
            const [before, words, after] = cut(body, quote.start, quote.end);
            return (
              <span key={id}>
                {before}
                <mark className="bg-flash text-foreground">{words}</mark>
                {after}
              </span>
            );
          })}
        />
      ) : null}
      {marked(one) ? (
        <div className="flex flex-col gap-2 pt-1">
          <h5 className="px-1 text-base font-semibold">The agency’s checklist</h5>
          <p className="max-w-[60ch] px-1 pb-1">{how}</p>
          <Group>
            <ul className="divide-y divide-border">
              {one.checklist.map((item) => {
                const row = (
                  <>
                    <span>{item.says}</span>
                    <span className="text-right text-muted">{item.mark_label}</span>
                    {item.quote ? <span className="col-span-2 text-muted wrap-anywhere">“{item.quote.text}”</span> : null}
                  </>
                );
                const shape = "grid min-h-11 w-full grid-cols-[minmax(0,1fr)_auto] content-center gap-x-4 gap-y-1 px-4 py-3 text-left";
                return (
                  <li key={item.item}>
                    {item.quote ? (
                      <button
                        type="button"
                        aria-pressed={lit === item.item}
                        onClick={() => setLit(lit === item.item ? null : item.item)}
                        className={`ring-inside ${shape} hover:bg-bubble`}
                      >
                        {row}
                      </button>
                    ) : (
                      <div className={shape}>{row}</div>
                    )}
                  </li>
                );
              })}
            </ul>
          </Group>
        </div>
      ) : null}
    </section>
  );
}
