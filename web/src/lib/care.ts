// The care screen's words. Pure functions, so they are tested without a
// browser. What a caregiver or a family wrote is shown whole. Nothing here
// sums it up, names a kind or a severity for it, or says a word of its own
// about how anyone is.

import type { Case, Report, ReportInFull, ReportQuestion, Weekly } from "./api";
import { timeOf } from "./timeline";

const STATES: Record<string, string> = {
  open: "Report still open",
  finished: "Report finished",
  problem: "Passed to you",
};
export const knownReportStates = Object.keys(STATES);
export const reportStateOf = (found: Pick<Report, "state">): string => STATES[found.state] ?? "Report";

const ANSWERS: Record<string, string> = {
  yes: "Yes",
  no: "No",
  written: "In their own words",
  not_answered: "Not answered",
};
export const knownAnswers = Object.keys(ANSWERS);

/** The answer to one question, or why there is none. `given` is whether the
 *  caregiver answered it. */
export function answerOf(found: Report, one: ReportQuestion): { words: string; given: boolean } {
  if (one.answer) return { words: ANSWERS[one.answer] ?? one.answer, given: one.answer !== "not_answered" };
  if (found.state === "open") return { words: one.asked ? "Waiting" : "Not asked yet", given: false };
  return { words: one.asked ? "Not answered" : "Not asked", given: false };
}

/** Everything the caregiver wrote about the visit, each message whole. One
 *  message can answer three questions and is shown once. After a problem the
 *  report asks nothing more, and what they add is on the case. */
export function saidIn(found: ReportInFull): string[] {
  const added = (found.case?.notes ?? []).filter((note) => note.by === found.caregiver.id).flatMap((note) => note.messages);
  return [...new Set([...found.questions.flatMap((one) => one.said), ...added])];
}

/** Where the case stands: with the owner, or how it ended in the API's words. */
export const caseLineOf = (found: Pick<Case, "status" | "outcome">): string =>
  found.status === "open" ? "Waiting for you on the console" : (found.outcome ?? "Settled");

/** The note to the family: its sentence, or the API's reason there is none. */
export function noteOfVisit(found: ReportInFull): { said: string; from: string } | { line: string } {
  const { note } = found;
  if (note?.said) {
    const to = note.family ? ` to ${note.family.name}` : "";
    return { said: note.said, from: `Kinshift${to}${note.at ? `, ${timeOf(note.at)}` : ""}` };
  }
  if (note?.why) return { line: note.why };
  return { line: found.state === "open" ? "Nothing yet. The note is decided after the report." : "Nothing yet." };
}

/** The one line a family is sent about an open case, apart from the note, once
 *  it has gone. When it is due is not shown: quiet hours move it to the
 *  morning, and it is not sent at all while the owner holds the chat. */
export function toldLineOf(found: ReportInFull): string | null {
  const at = found.case?.family_line?.told_at;
  return at ? `Told at ${timeOf(at)} that the coordinator will call them.` : null;
}

/** How a week stands, in the API's words. */
export const howOf = (week: Weekly): string => `${week.how}${week.asked_twice ? ". Asked a second time" : ""}`;

/** The console, with this case open. */
export const caseLink = (caseId: string) => `/console#case=${caseId}`;
