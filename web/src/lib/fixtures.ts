// Made-up cases for the unit tests. Nobody here is real.
import type { ApplicationInFull, Case, Enquiry, Quote, ReportInFull, Rule, RuleBook, RuleChange, Weekly } from "./api";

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

const HOURS_FROM = [["7 pm", 19], ["8 pm", 20], ["9 pm", 21], ["10 pm", 22], ["11 pm", 23]] as const;
const HOURS_UNTIL = [["4 am", 4], ["5 am", 5], ["6 am", 6], ["7 am", 7]] as const;
const hours = (list: readonly (readonly [string, number])[]) => list.map(([words, value]) => ({ value, words }));

const RULES: Rule[] = [
  { name: "wave_sizes", title: "Wave sizes", value: [4, 6, 10], unchanged: [3, 5, 10], shown: "4, then 6, then 10", may_be: "one to five waves, each of 1 to 20 caregivers", does: "How many caregivers are asked in the first wave of a search, the second, and so on.", takes_effect: "From the next wave sent. A wave already sent stands." },
  { name: "wave_wait", title: "Wait between waves", value: 10, unchanged: 10, shown: "10 minutes", may_be: "a whole number of minutes from 2 to 60", does: "How long a wave is given to answer before the next one is asked.", takes_effect: "From the next wave sent. A wait already running keeps its time." },
  { name: "search_time", title: "Search time", value: 45, unchanged: 45, shown: "45 minutes", may_be: "a whole number of minutes from 10 to 240", does: "How long a search runs before the shift goes to the owner.", takes_effect: "From the next search started. A search under way keeps its deadline." },
  { name: "no_show_search_time", title: "Search time after a no-show", value: 30, unchanged: 30, shown: "30 minutes", may_be: "a whole number of minutes from 10 to 120", does: "How long a search runs when the caregiver did not arrive.", takes_effect: "From the next search started after a no-show. A search under way keeps its deadline." },
  { name: "quiet_hours", title: "Quiet hours", value: { from: 21, until: 6 }, unchanged: { from: 22, until: 6 }, shown: "9 pm to 6 am", may_be: "from 7 pm to 11 pm, until 4 am to 9 am, on the hour", does: "When a family is not written to, and a caregiver is asked only if they agreed to night-time offers.", takes_effect: "From the next decision. A note or a family's line already moved to the morning keeps its time.", choices: { from: hours(HOURS_FROM), until: hours(HOURS_UNTIL) } },
  { name: "offer_limit", title: "Offers to one caregiver", value: null, unchanged: null, shown: "No limit", may_be: "no limit, or 1 to 20 offers in any 24 hours", does: "The most offers one caregiver is sent in any 24 hours.", takes_effect: "From the next wave chosen. Offers already sent stand, and count." },
  { name: "rate_card", title: "Rate card", value: { day: 900, night: 1100, full: null }, unchanged: { day: 900, night: 1000, full: 1700 }, shown: "Day, 12 hours: ₹900 a day; Night, 12 hours: ₹1,100 a day", may_be: "for day, night and 24-hour care, no line or a whole number of rupees from 100 to 20,000 a day", does: "What the front desk tells a family that care costs.", takes_effect: "From the next price told. A family already told a price keeps it." },
  { name: "office_hours", title: "Office hours", value: { opens: 9, closes: 19 }, unchanged: { opens: 9, closes: 19 }, shown: "9 am to 7 pm", may_be: "opens from 6 am to 12 pm, closes from 1 pm to 10 pm, on the hour", does: "When the front desk offers a callback.", takes_effect: "From the next callback times offered. A callback already booked stands." },
  { name: "areas", title: "Areas served", value: { "Sector 14": true, "DLF Phase 2": false }, unchanged: { "Sector 14": true, "DLF Phase 2": true }, shown: "Sector 14", may_be: "each of the agency's own areas on or off, with at least one on", does: "Which of the agency's areas the front desk says yes to.", takes_effect: "From the next enquiry read." },
  { name: "family_approval", title: "A family approves a replacement", value: null, unchanged: null, shown: "Off", may_be: "off, or the family is given 5 to 60 minutes to answer", does: "Whether a client's family is asked before a replacement the agent found is confirmed, and how long the family is given to answer.", takes_effect: "From the next caregiver who says yes. A family already asked keeps its time." },
];

/** An agency's made-up rules at version 3, in the API's own shape and words. */
export const aBook = (version = 3): RuleBook => ({ version, rules: RULES });
export const aRule = (name: string, extra: Partial<Rule> = {}): Rule => ({ ...RULES.find((rule) => rule.name === name)!, ...extra });

export const aRuleChange = (extra: Partial<RuleChange> = {}): RuleChange => ({
  version: 3, at: "2026-01-07T14:42:00+00:00", reason: "The owner changed quiet hours",
  changes: { quiet_hours: { old: { from: 22, until: 6 }, new: { from: 21, until: 6 }, was: "10 pm to 6 am", now: "9 pm to 6 am" } }, ...extra,
});
