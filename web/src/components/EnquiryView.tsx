"use client";

import { useState } from "react";
import type { EnquiryInFull } from "@/lib/api";
import { ago, type Offered } from "@/lib/cases";
import {
  callbackOf, closingQuestionOf, enquiryActionsOf, enquiryHintOf, enquiryTitleOf, factsOf, stageOf,
} from "@/lib/enquiries";
import { useSettled } from "@/lib/useSettled";
import { Avatar } from "./Avatar";
import { Button } from "./Button";
import { ConfirmDialog } from "./Dialog";
import { Facts, type Fact } from "./Facts";
import { ToneLabel } from "./StatusLabel";
import { ShortSteps } from "./Timeline";

type Props = {
  found: EnquiryInFull;
  /** The agency's clock, for "how long ago". */
  now: string;
  /** The action that is on its way, if any. */
  busy: string | null;
  /** Why the last action was refused, in the API's words. */
  problem: string | null;
  onAct: (action: string) => void;
};

/** What the front desk knows about one enquiry, what may be done about it
 *  now, and how it got here. The buttons are the API's list and nothing else
 *  (spec 005, check 96). The price is the API's own line: nothing here formats
 *  an amount. */
export function EnquiryView({ found, now, busy, problem, onAct }: Props) {
  const [asking, setAsking] = useState<Offered | null>(null);
  const offered = enquiryActionsOf(found);
  const hint = enquiryHintOf(found);
  const callback = callbackOf(found);
  const closed = found.stage === "closed";
  // "Yet" is a promise that more is coming. A closed enquiry makes none.
  const yet = closed ? "" : " yet";
  const live = useSettled();
  const facts: (Fact | null)[] = [
    closed ? { label: "Was", value: `${found.person.name}’s enquiry` } : null,
    found.handed_over_because ? { label: "Reason", value: found.handed_over_because } : null,
    ...factsOf(found).map(({ label, value }) => ({
      label, watch: value, value: value ?? `Not known${yet}`, missing: !value,
    })),
    {
      label: "Price told",
      watch: found.price?.line ?? null,
      value: found.price ? `${found.price.line}, from the rate card` : `Not told${yet}`,
      missing: !found.price,
    },
    { label: "Callback", watch: callback, value: callback ?? `Not booked${yet}`, missing: !callback },
    { label: "Opened", value: ago(found.opened_at, now) },
    closed && found.closed_at ? { label: "Closed", value: ago(found.closed_at, now) } : null,
  ];
  const question = closingQuestionOf(found, asking?.action ?? "won");

  return (
    <article className="flex flex-col gap-6" data-live={live}>
      <header className="flex flex-col gap-3">
        <Avatar name={found.person.name} size="large" />
        <span className="overflow-hidden">
          <span key={found.stage} className="roll">
            <ToneLabel {...stageOf(found)} />
          </span>
        </span>
        <h3 className="title text-3xl leading-tight">{enquiryTitleOf(found)}</h3>
      </header>

      {problem ? (
        <p role="alert" className="text-danger">
          {problem}
        </p>
      ) : null}

      {offered.length ? (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap gap-2">
            {offered.map((action) => (
              <Button
                key={action.action}
                data-action={action.action}
                kind={action.first ? "primary" : "secondary"}
                busy={busy === action.action && action.doing}
                disabled={busy !== null}
                onClick={() => setAsking(action)}
              >
                {action.label}
              </Button>
            ))}
          </div>
          {hint ? <p className="max-w-[60ch] text-muted">{hint}</p> : null}
        </div>
      ) : null}

      <Facts facts={facts.filter((fact) => fact !== null)} />

      {found.trail.length ? (
        <section className="flex flex-col gap-2">
          <h4 className="px-1 text-base">What happened, newest first</h4>
          <ShortSteps key={found.id} events={found.trail} />
        </section>
      ) : null}

      <ConfirmDialog
        open={asking !== null}
        onOpenChange={(open) => !open && setAsking(null)}
        title={question.title}
        description={question.description}
        confirm={asking?.label ?? "Close"}
        cancel="Keep it open"
        onConfirm={() => asking && onAct(asking.action)}
      />
    </article>
  );
}
