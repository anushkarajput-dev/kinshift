// Turning an application into words. Pure functions, so they are tested
// without a browser. The page decides nothing: the stage, the facts, the marks
// and which actions exist come from the API.
//
// Nothing here counts, compares or sorts by a mark (spec 009, rules 47 and
// 49). A list is grouped by stage and otherwise keeps the API's order.

import type { Application, ApplicationInFull, ApplicationQuestion } from "./api";
import { stop } from "./cases";
import { dateOf } from "./timeline";

export type Group = { stage: string; title: string; applications: Application[] };

const WAITING = ["ready", "interviewing"];
const OVER = ["shortlisted", "closed"];

/** The list, by stage: what may need the owner, then what is over. A stage
 *  this page has never heard of is still listed, under the API's own words. */
export function linedUp(all: Application[]): { waiting: Group[]; over: Group[] } {
  const unknown = [...new Set(all.map((one) => one.stage))].filter((stage) => ![...WAITING, ...OVER].includes(stage));
  const groups = (stages: string[]) =>
    stages
      .map((stage) => all.filter((one) => one.stage === stage))
      .filter((applications) => applications.length > 0)
      .map((applications) => ({ stage: applications[0].stage, title: applications[0].stage_label, applications }));
  return { waiting: groups([...WAITING, ...unknown]), over: groups(OVER) };
}

/** What is known, in one line, for a row in a list. */
export function lineOf(found: Application): string {
  const said = found.facts.filter((fact) => fact.state === "answered").map((fact) => fact.said);
  return said.slice(0, 3).join(", ") || "Nothing known yet";
}

/** How far the interview is, or once it is finished, the day it was. */
export const whenListed = (found: Application): string =>
  found.finished_at ? dateOf(found.finished_at) : `${found.answered} of ${found.of} answered`;

const going = (found: Application) => found.stage === "interviewing";

/** The five facts as rows. "Yet" is a promise, so it is only said while the
 *  interview is still going. */
export const applicationFactsOf = (found: Application) =>
  found.facts.map(({ label, said, state }) => ({
    label,
    watch: said,
    value: said ?? (going(found) ? (state === "asked" ? "Being asked now" : "Not asked yet") : "Not asked"),
    missing: state !== "answered",
  }));

/** The questions answered in the applicant's own words: all but the facts. */
export const situationsOf = (found: ApplicationInFull): ApplicationQuestion[] =>
  found.questions.filter((one) => !found.facts.some((fact) => fact.question === one.question));

/** Why a situation has no words under it; null when it has some. */
export function askingOf(one: ApplicationQuestion, interviewing: boolean): string | null {
  if (one.messages.length) return null;
  if (one.state === "not_answered") return stop(`${one.said}${one.times_asked === 2 ? ", after being asked twice" : ""}`);
  if (!interviewing) return "Not asked";
  return one.state === "asked" ? "Being asked now" : "Not asked yet";
}

/** A message in three parts: before a quote, the quote, after it. The API
 *  counts characters as Python does, where an emoji is one; a browser counts
 *  it as two, so the message is cut by whole characters. */
export function cut(body: string, start: number, end: number): [string, string, string] {
  const letters = Array.from(body);
  return [letters.slice(0, start).join(""), letters.slice(start, end).join(""), letters.slice(end).join("")];
}

type Question = { title: string; description: string; confirm: string; cancel: string };
export type Decision = { action: string; label: string; doing: string; question: Question | null };

const ACTIONS: Record<string, { label: string; doing: string; asks: (found: Application) => Question | null }> = {
  shortlist: {
    label: "Shortlist",
    doing: "Shortlisting…",
    // From "ready" it acts on one press. While Kinshift is still asking, it
    // also stops the interview, which cannot be taken back.
    asks: (found) =>
      going(found)
        ? {
            title: "Shortlist before the interview is finished?",
            description: `Kinshift asks ${found.person.name} nothing more, so the open questions stay unanswered. This cannot be taken back here.`,
            confirm: "Shortlist",
            cancel: "Let the interview finish",
          }
        : null,
  },
  close: {
    label: "Close",
    doing: "Closing…",
    asks: (found) => ({
      title: "Close this application?",
      description: `It moves to Closed. ${found.person.name} is not told. This cannot be taken back here.`,
      confirm: "Close the application",
      cancel: "Keep it open",
    }),
  },
  check_again: { label: "Check the answers again", doing: "Asking…", asks: () => null },
};

export const knownApplicationActions = Object.keys(ACTIONS);

/** The buttons for an application: the API's list, in the API's order. An
 *  action this page has no words for is left out, and a unit test fails as
 *  soon as the API can list one. */
export const applicationActionsOf = (found: Application): Decision[] =>
  found.actions
    .filter((action) => action in ACTIONS)
    .map((action) => ({ action, label: ACTIONS[action].label, doing: ACTIONS[action].doing, question: ACTIONS[action].asks(found) }));

/** Under the buttons: what they do not do. */
export function applicationHintOf(found: Application): string | null {
  if (!found.actions.includes("close")) return null;
  const { name } = found.person;
  const tell = "You tell them yourself, in the chat or by calling.";
  if (!found.actions.includes("shortlist")) return `Closing does not send ${name} anything. ${tell}`;
  const ends = going(found) ? "Either one ends the interview: nothing more is asked. " : "";
  return `${ends}Neither sends ${name} anything. ${tell}`;
}
