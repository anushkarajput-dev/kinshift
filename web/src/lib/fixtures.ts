// Made-up cases for the unit tests. Nobody here is real.
import type { ApplicationInFull, Case, Enquiry, Quote, ReportInFull, Weekly } from "./api";

export const SHIFT = {
  id: "s1", client: "Mr. Rao", area: "Indiranagar", starts_at: "2026-01-05T14:30:00+00:00",
  ends_at: "2026-01-05T18:30:00+00:00", status: "escalated", ended: false, caregiver: null,
};
export const SUNITA = { id: "p1", name: "Sunita G.", role: "caregiver" };

export function aCase(kind: string, extra: Partial<Case> = {}): Case {
  const person = kind === "uncovered_shift" ? null : SUNITA;
  return {
    id: "c1", kind, status: "open", reason: "Everyone who was asked has declined", outcome: null,
    opened_at: "2026-01-05T09:00:00+00:00", closed_at: null,
    shift: kind === "chat" ? null : SHIFT, person, words: [], notes: [],
    chat: person && { person_id: person.id, name: person.name, held: false, can_take_over: true, can_write: false },
    actions: [], ...extra,
  };
}

/** A made-up enquiry at a stage, with what the front desk would know by then. */
export function anEnquiry(stage: string, extra: Partial<Enquiry> = {}): Enquiry {
  const all = { hours: "night", area: "Sector 21", start: "2026-01-06", who: "father", preference: "any" };
  const details: Record<string, string> = stage === "collecting" ? { hours: "night" } : all;
  const closed = stage === "closed";
  return {
    id: "e1", person: { id: "p9", name: "New family 1" }, stage, details,
    missing: ["hours", "area", "start", "who"].filter((detail) => !(detail in details)),
    price: { hours: "night", amount: 1000, line: "Night, 12 hours: ₹1,000 a day" },
    offered: stage === "choosing" ? ["2026-01-05T12:30:00+00:00", "2026-01-05T13:00:00+00:00"] : [],
    callback_at: stage === "booked" ? "2026-01-05T12:30:00+00:00" : null,
    handed_over_because: stage === "handed_over" ? "Asked for a different price" : null,
    outcome: closed ? "won" : null,
    opened_at: "2026-01-05T09:00:00+00:00", closed_at: closed ? "2026-01-05T09:20:00+00:00" : null,
    chat: { person_id: "p9", name: "New family 1", held: false, can_take_over: true, can_write: false },
    actions: closed ? [] : ["won", "lost"], ...extra,
  };
}

const FACTS: [string, string, string][] = [
  ["experience", "Experience", "5 years"],
  ["skills", "Skills", "Caring for someone who is bedridden"],
  ["areas", "Areas", "Sector 45"],
  ["shifts", "Shift types", "Day, Night"],
  ["pay", "Expected pay", "₹15,000 a month"],
];
const WROTE = { id: 31, body: "Pehle dekhungi chot lagi hai kya, phir family ko call karungi", at: "2026-01-05T09:10:00+00:00" };

/** A made-up application at a stage. While it is interviewing, two of the
 *  seven questions have been answered and the third is open. */
export function anApplication(stage: string, extra: Partial<ApplicationInFull> = {}): ApplicationInFull {
  const going = stage === "interviewing";
  const labels: Record<string, string> = {
    interviewing: "Interviewing", ready: "Ready for you", shortlisted: "Shortlisted", closed: "Closed",
  };
  const stateOf = (index: number) => (!going || index < 2 ? "answered" : index === 2 ? "asked" : "waiting");
  const facts = FACTS.map(([question, label, said], index) => ({
    question, label, state: stateOf(index), said: stateOf(index) === "answered" ? said : null,
  }));
  const item = (key: string, says: string, quote: Quote | null) => ({
    item: key, says, mark: going ? null : quote ? "found" : "not_found",
    mark_label: going ? null : quote ? "Found" : "No words found", quote: going ? null : quote,
  });
  const situation = (question: string, label: string, asked: string, found: Quote | null): ApplicationInFull["questions"][number] => ({
    question, label, asked, times_asked: going ? 0 : 1, state: going ? "waiting" : "answered",
    said: going ? null : "In their own words", messages: going ? [] : [WROTE],
    checklist: [item("checks", "Says they would check whether the person is hurt.", found), item("helps", "Says they would get someone to help.", null)],
    found: going ? null : "1 of 2 found",
  });
  return {
    id: "a1", person: { id: "p7", name: "Applicant 1" }, stage, stage_label: labels[stage] ?? "Somewhere new",
    asked: going ? "areas" : null, facts, answered: going ? 2 : 7, of: 7,
    opened_at: "2026-01-05T09:00:00+00:00", finished_at: going ? null : "2026-01-05T09:20:00+00:00",
    decided_at: null,
    chat: { person_id: "p7", name: "Applicant 1", held: false, can_take_over: true, can_write: false },
    checked: going
      ? { state: "not_finished", label: "The interview is not finished", by: null, caution: null }
      : { state: "checked", label: "Checked by keyword matching", by: "keywords", caution: "Keyword matching looks for words." },
    actions: stage === "closed" ? [] : stage === "shortlisted" ? ["close"] : ["shortlist", "close"],
    questions: [
      ...facts.map((fact) => ({ ...fact, asked: `${fact.label}?`, times_asked: 1, messages: [], checklist: [], found: null })),
      situation("situation_1", "First situation", "Aap kya karenge?", { text: "Pehle dekhungi chot lagi hai kya", message_id: 31, start: 0, end: 32 }),
      situation("situation_2", "Second situation", "Phir kya karenge?", null),
    ],
    ...extra,
  };
}

/** A made-up visit report. A problem is written in answer to the first
 *  question, and the other two are then never asked. */
export function aReport(state: string, extra: Partial<ReportInFull> = {}): ReportInFull {
  const words = "Dopahar ko unhe chakkar aaya tha aur khana nahi khaya";
  const question = (key: string, answer: string | null, asked: number, said: string[]) => ({
    key, question: `${key}?`, answer, asked, said,
  });
  const questions = {
    open: [question("usual", "yes", 1, ["haan"]), question("tasks", null, 1, []), question("more", null, 0, [])],
    problem: [question("usual", "written", 1, [words]), question("tasks", null, 0, []), question("more", null, 0, [])],
  }[state] ?? [question("usual", "yes", 1, ["Haan sab theek"]), question("tasks", "yes", 0, ["Haan sab theek"]), question("more", "no", 0, ["Haan sab theek"])];
  const problem = state === "problem";
  return {
    id: "r1", state, answered: questions.filter((one) => one.answer).length,
    shift: { id: "s1", client: "Mr Chopra", area: "Sector 56", starts_at: "2026-01-05T02:30:00+00:00", ends_at: "2026-01-05T14:30:00+00:00", status: "completed" },
    caregiver: { id: "p1", name: "Rekha S." }, case_id: problem ? "c1" : null, questions,
    case: problem ? { ...aCase("care", { actions: ["spoke-to-family", "nothing-wrong"] }), family_line: { due_at: "2026-01-05T17:30:00+00:00", told_at: null } } : null,
    note: state === "open" ? null : problem
      ? { state: "held", why: "The note is held: a care case about this visit is open", at: null, family: { id: "f1", name: "Arjun" }, said: null }
      : { state: "sent", why: null, at: "2026-01-05T14:40:00+00:00", family: { id: "f1", name: "Arjun" }, said: "Rekha S. was with Mr Chopra." },
    ...extra,
  };
}

export function aWeek(state: string, how: string, extra: Partial<Weekly> = {}): Weekly {
  return {
    id: "w1", state, how, asked_twice: false, client: { id: "k1", name: "Mr Bhatia" }, family: { id: "f2", name: "Karan" },
    said: [], case_id: null, ...extra,
  };
}
