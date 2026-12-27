"use client";

import { useState } from "react";
import type { CaseInFull } from "@/lib/api";
import { actionsOf, ago, hintOf, kindOf, titleOf, whoOf, type Offered } from "@/lib/cases";
import { dayOf, statusOf, timeOf } from "@/lib/timeline";
import { ringsOf } from "@/lib/story";
import { useSettled } from "@/lib/useSettled";
import { Avatar } from "./Avatar";
import { Button } from "./Button";
import { ChoiceDialog, ConfirmDialog } from "./Dialog";
import { Facts, type Fact } from "./Facts";
import { Group } from "./Panel";
import { Pair } from "./Pair";
import { ToneLabel } from "./StatusLabel";
import { ShortSteps } from "./Timeline";

type Props = {
  found: CaseInFull;
  /** The agency's clock, for "how long ago". */
  now: string;
  /** The action that is on its way, if any. */
  busy: string | null;
  /** Why the last action was refused, in the API's words. */
  problem: string | null;
  onAct: (action: string, body?: { caregiver_id: string }) => void;
};

/** The facts of a case, what may be done about it now, and how it got here.
 *  The buttons are the API's list and nothing else (spec 004, rule 14). */
export function CaseView({ found, now, busy, problem, onAct }: Props) {
  const [asking, setAsking] = useState<"who" | "sure" | null>(null);
  const [choice, setChoice] = useState("");
  const offered = actionsOf(found);
  const hint = hintOf(found);
  const chosen = found.caregivers.find((caregiver) => caregiver.id === choice);
  const press = (action: Offered) => (action.asks ? setAsking(action.asks) : onAct(action.action));
  const rounds = new Set(found.asked.map((offer) => offer.search)).size;
  const settled = found.status === "closed";
  const live = useSettled();
  const { shift } = found;
  const facts: (Fact | null)[] = [
    settled ? { label: "Was", value: `${kindOf(found).label}: ${whoOf(found)}` } : null,
    shift
      ? {
          label: "Shift",
          value: `${dayOf(shift.starts_at)} ${timeOf(shift.starts_at)} to ${timeOf(shift.ends_at)}, ${shift.client}${shift.area ? `, ${shift.area}` : ""}`,
        }
      : null,
    shift
      ? {
          label: "Status",
          watch: `${shift.status}:${shift.caregiver}`,
          value: (
            <>
              <ToneLabel {...statusOf({ status: shift.status, reminded: false })} />
              {shift.caregiver ? `, ${shift.caregiver}` : ""}
            </>
          ),
        }
      : null,
    { label: "Reason", value: found.reason },
    { label: "Opened", value: ago(found.opened_at, now) },
    settled && found.closed_at ? { label: "Settled", value: ago(found.closed_at, now) } : null,
  ];

  return (
    <article className="flex flex-col gap-6" data-live={live}>
      <header className="flex flex-col gap-3">
        {shift ? <Pair state={ringsOf(shift)} family={shift.client} caregiver={shift.caregiver} className="w-36" /> : null}
        {!shift && found.person ? <Avatar name={found.person.name} size="large" /> : null}
        {settled ? <ToneLabel label="Settled" tone="neutral" /> : <ToneLabel {...kindOf(found)} />}
        <h3 className="title text-3xl leading-tight">{titleOf(found)}</h3>
      </header>

      {problem ? (
        <p role="alert" className="text-danger">
          {problem}
        </p>
      ) : null}

      {found.words.length ? (
        <figure className="flex flex-col items-start gap-1">
          <figcaption className="px-3 text-xs text-muted">{found.person?.name ?? "They"} wrote</figcaption>
          {found.words.map((words, index) => (
            <blockquote
              key={index}
              className={`bubble on-page left fill-other max-w-[80%] rounded-bubble px-4 py-2 text-base leading-snug wrap-anywhere ${
                index === found.words.length - 1 ? "tail" : ""
              }`}
            >
              {words}
            </blockquote>
          ))}
        </figure>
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
                onClick={() => press(action)}
              >
                {action.label}
              </Button>
            ))}
          </div>
          {hint ? <p className="max-w-[60ch] text-muted">{hint}</p> : null}
        </div>
      ) : null}

      <Facts facts={facts.filter((fact) => fact !== null)} />

      {found.asked.length ? (
        <section className="flex flex-col gap-2">
          <h4 className="px-1 text-base">Who was asked</h4>
          <Group>
            <ul className="divide-y divide-border">
              {found.asked.map((offer) => (
                <li key={`${offer.id}:${offer.search}`} className="flex min-h-12 items-center gap-3 px-4 py-2">
                  <Avatar name={offer.name} size="small" />
                  <span className="min-w-0 flex-1 leading-tight">
                    <span className="block truncate text-base leading-tight">{offer.name}</span>{" "}
                    <span className="block text-xs text-muted tabular-nums">
                      {rounds > 1 ? `search ${offer.search}, wave ${offer.wave}` : `wave ${offer.wave}`}
                    </span>
                  </span>
                  <span className="text-right">{offer.said}</span>
                </li>
              ))}
            </ul>
          </Group>
        </section>
      ) : null}

      {found.trail.length ? (
        <section className="flex flex-col gap-2">
          <h4 className="px-1 text-base">What happened, newest first</h4>
          <ShortSteps key={found.id} events={found.trail} />
        </section>
      ) : null}

      <ChoiceDialog
        open={asking === "who"}
        onOpenChange={(open) => !open && setAsking(null)}
        title="Assign a caregiver to this shift"
        description="They are booked at once and told by message; the family is told who is coming."
      >
        {/* Not a fieldset: a fieldset will not shrink and scroll inside the dialog. */}
        <div role="radiogroup" aria-label="Caregivers, the most suitable first" className="relative -mx-6 min-h-0 flex-1 overflow-y-auto border-y border-border px-6">
          {found.caregivers.map((caregiver, index) => (
            <div key={caregiver.id}>
              {/* The API sends the list grouped; a heading marks where each group starts. */}
              {caregiver.standing !== found.caregivers[index - 1]?.standing ? (
                <p className="pt-4 pb-1 font-semibold">{caregiver.standing}</p>
              ) : null}
              <label className="flex min-h-11 items-center gap-3 border-b border-border py-2">
                <input
                  type="radio"
                  name="caregiver"
                  className="size-5 shrink-0"
                  value={caregiver.id}
                  checked={choice === caregiver.id}
                  disabled={!caregiver.can_assign}
                  onChange={() => setChoice(caregiver.id)}
                />
                <span className="min-w-0">
                  <span className={`block ${caregiver.can_assign ? "" : "text-muted"}`}>{caregiver.name}</span>
                  <span className="block text-muted">{caregiver.line}</span>
                </span>
              </label>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            kind="primary"
            disabled={!chosen}
            onClick={() => {
              setAsking(null);
              onAct("assign", { caregiver_id: choice });
            }}
          >
            {chosen ? `Assign ${chosen.name}` : "Assign"}
          </Button>
          <Button onClick={() => setAsking(null)}>Cancel</Button>
        </div>
      </ChoiceDialog>

      <ConfirmDialog
        open={asking === "sure"}
        onOpenChange={(open) => !open && setAsking(null)}
        title="Close this shift without a caregiver?"
        description="The family is told that nobody could be arranged. This cannot be taken back here."
        confirm="Close without a caregiver"
        cancel="Keep it open"
        onConfirm={() => onAct("close-unfilled")}
      />
    </article>
  );
}
