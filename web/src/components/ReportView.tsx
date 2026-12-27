"use client";

import Link from "next/link";
import type { ReportInFull } from "@/lib/api";
import { answerOf, caseLineOf, caseLink, noteOfVisit, reportStateOf, saidIn, toldLineOf } from "@/lib/care";
import { dateOf, timeOf } from "@/lib/timeline";
import { Group } from "./Panel";
import { ToneLabel } from "./StatusLabel";
import { Wrote } from "./Wrote";

/** One visit's report: what the caregiver wrote, whole and first; the three
 *  questions; the case, if there is one; and what the family was told.
 *
 *  It is the record behind a case on the console, so nothing can be done to
 *  it here. What somebody wrote gets no summary, no category and no colour. */
export function ReportView({ found }: { found: ReportInFull }) {
  const { shift, caregiver } = found;
  const said = saidIn(found);
  const note = noteOfVisit(found);
  const told = toldLineOf(found);
  return (
    <article className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <ToneLabel label={reportStateOf(found)} tone="neutral" />
        <h3 className="title text-3xl leading-tight">
          {caregiver.name} with {shift.client}
        </h3>
        <p className="text-base tabular-nums">
          {dateOf(shift.starts_at)}, {timeOf(shift.starts_at)} to {timeOf(shift.ends_at)}
          {shift.area ? `, ${shift.area}` : ""}
        </p>
      </header>

      <section className="flex flex-col gap-3">
        <h4 className="title px-1 text-xl">What {caregiver.name} said</h4>
        {said.length ? <Wrote by={`${caregiver.name} wrote`} messages={said} /> : <p className="px-1 text-base text-muted">Nothing yet.</p>}
        <Group className="mt-1">
          <dl className="divide-y divide-border">
            {found.questions.map((one) => {
              const answer = answerOf(found, one);
              return (
                <div key={one.key} className="grid min-h-11 grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-4 px-4 py-3">
                  <dt className="max-w-[60ch] text-muted">{one.question}</dt>
                  <dd className={`text-right text-base leading-tight ${answer.given ? "font-semibold" : "text-muted"}`}>{answer.words}</dd>
                </div>
              );
            })}
          </dl>
        </Group>
      </section>

      {found.case ? (
        <section className="flex flex-col gap-3">
          <h4 className="title px-1 text-xl">The case</h4>
          <Group className="flex min-h-11 items-center justify-between gap-4 px-4 py-1">
            <p>{caseLineOf(found.case)}</p>
            <CaseLink id={found.case.id} />
          </Group>
        </section>
      ) : null}

      <section className="flex flex-col gap-3">
        <h4 className="title px-1 text-xl">What the family was told</h4>
        {"said" in note ? <Wrote side="right" by={note.from} messages={[note.said]} /> : null}
        {"line" in note || told ? (
          <Group>
            <div className="divide-y divide-border">
              {told ? <p className="px-4 py-3">{told}</p> : null}
              {"line" in note ? <p className="px-4 py-3">{note.line}</p> : null}
            </div>
          </Group>
        ) : null}
      </section>
    </article>
  );
}

export function CaseLink({ id }: { id: string }) {
  return (
    <Link href={caseLink(id)} className="flex min-h-11 shrink-0 items-center rounded-control font-semibold text-accent-text underline-offset-4 hover:underline">
      Open the case
    </Link>
  );
}
